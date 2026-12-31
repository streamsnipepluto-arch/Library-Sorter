"""Local footage audio. Positions use elapsed time from the first displayed video frame."""
from array import array
from collections import deque
from contextlib import ExitStack
import json
import math
from operator import mul
from pathlib import Path
import sys
import time

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

VERSION = '1.73'
RATE = 48000
STEP = 50


def pcm(reader,start,stop,rate,layout):
    """Yield packed signed 16-bit PCM, including track delays and timestamp gaps."""
    import av
    stream = reader.audio[0]
    origin = reader.origin*reader.track.time_base
    target = max(stream.start_time or 0,int((origin+start/1000-1)/stream.time_base))
    reader.container.seek(target,stream=stream,backward=True)
    converter = av.AudioResampler(format='s16',layout=layout,rate=rate)
    stride = 2*len(av.AudioLayout(layout).channels)
    cursor = round(start*rate/1000)
    limit = round(stop*rate/1000)
    def converted():
        for frame in reader.container.decode(stream):
            yield from converter.resample(frame)
        yield from converter.resample(None)
    found = False
    for frame in converted():
        if frame.pts is None: raise ValueError('Missing audio timestamps.')
        at = round((frame.pts*frame.time_base-origin)*rate)
        found = True
        while cursor<min(at,limit):
            n = min(rate//10,limit-cursor,at-cursor)
            yield bytes(n*stride)
            cursor += n
        if cursor>=limit: return
        n = min(limit-cursor,at+frame.samples-cursor)
        if n>0:
            offset = (cursor-at)*stride
            yield bytes(frame.planes[0])[offset:offset+n*stride]
            cursor += n
        if cursor>=limit: return
    if not found and start==0: raise ValueError('No decodable audio samples.')
    while cursor<limit:
        n = min(rate//10,limit-cursor)
        yield bytes(n*stride)
        cursor += n


def db(value):
    return round(20*math.log10(max(value/32768,1e-5)),1) or 0.0


def measure(chunks,rate,channels,duration,notify):
    # Accumulate exact 50 ms windows, retaining a bounded peak envelope for drawing.
    window = round(rate*STEP/1000)*channels
    data = array('h')
    stride = max(1,math.ceil(duration/(STEP*1600)))
    peaks,quiet,hot = [],[],[]
    count = energy = peak = silent_ms = high_ms = 0
    def interval(ranges,start,end):
        if ranges and ranges[-1][1]==start: ranges[-1][1] = end
        else: ranges.append([start,end])
    def consume(samples):
        nonlocal count,energy,peak,silent_ms,high_ms
        index = count//window
        start = round(count*1000/(rate*channels))
        count += len(samples)
        end = min(duration,round(count*1000/(rate*channels)))
        maximum = max(abs(min(samples)),abs(max(samples)))
        squares = sum(map(mul,samples,samples))
        energy += squares
        peak = max(peak,maximum)
        if index%stride==0: peaks.append(maximum)
        else: peaks[-1] = max(maximum,peaks[-1])
        if squares<=len(samples)*(32768*10**(-50/20))**2:
            interval(quiet,start,end)
        if maximum>=32735:
            interval(hot,start,end)
            high_ms += end-start
        if index%200==0: notify(start)
    for block in chunks:
        data.frombytes(block)
        while len(data)>=window:
            consume(data[:window])
            del data[:window]
    if data: consume(data)
    if not count: raise ValueError('Empty audio stream.')
    quiet = [(a,b) for a,b in quiet if b-a>=500]
    silent_ms = sum(b-a for a,b in quiet)
    return dict(duration=duration,step=stride*STEP,peaks=peaks,quiet=quiet[:500],hot=hot[:500],
                quiet_count=len(quiet),hot_count=len(hot),silent_ms=silent_ms,high_ms=high_ms,
                rms=db(math.sqrt(energy/count)),peak=db(peak),channels=channels,rate=rate)


def play(chunks,start,end,notify,backends=None):
    """Bounded PCM queue. Only the output callback advances the preview clock."""
    import miniaudio as ma
    queue = deque()
    consumed = completed = supplied = 0
    finished = False
    def output():
        nonlocal consumed,completed,finished
        pending = bytearray()
        frames = yield b''
        while True:
            # A callback requests the NEXT block. Never count queued bytes or
            # starvation padding as elapsed media. This is not speaker telemetry.
            completed = consumed
            if consumed>=total:
                finished = True
                return
            needed = min(frames*4,total-consumed)
            while len(pending)<needed and queue: pending.extend(queue.popleft())
            size = min(len(pending),needed)
            block = bytes(pending[:size])
            del pending[:size]
            consumed += size
            frames = yield block.ljust(frames*4,b'\0')
    chunks = iter(chunks)
    total = (end-start)*RATE*4//1000
    def fill():
        nonlocal supplied
        while len(queue)<16:
            data = next(chunks,None)
            if data is None and supplied>=total: return
            if not data or len(data)%4:
                raise ValueError('Incomplete stereo audio. Check the source and edit range.')
            supplied += len(data)
            queue.append(data)
    fill()
    generator = output()
    next(generator)
    with ma.PlaybackDevice(sample_rate=RATE,nchannels=2,buffersize_msec=30,callback_periods=3,backends=backends) as device:
        if device.backend=='Null' and backends is None: raise ValueError('No audio output device.')
        device.start(generator)
        last = -1
        progress = time.monotonic()
        while not finished:
            fill()
            pos = start+completed*1000//(RATE*4)
            if pos>=end: break
            if pos!=last:
                notify(pos)
                last = pos
                progress = time.monotonic()
            elif time.monotonic()-progress>=5:
                raise ValueError('Audio output stalled. Check the output device.')
            time.sleep(.012)
        time.sleep(.06)
    notify(end)


def main():
    from footage_worker import Reader
    def reply(**data): print(json.dumps(data,allow_nan=False),flush=True)
    req = json.loads(sys.stdin.buffer.readline())
    with ExitStack() as stack:
        reader = Reader(req['item'],stack)
        if not reader.audio:
            reply(error='No audio track')
            return
        stream = reader.audio[0]
        if 'reference' in req:
            from audio_sync import match
            reference = Reader(req['reference'],stack)
            if req.get('calibrate'):
                req['durations'] = [min(120000,round(r.duration*1000)) if r.duration>0 else 120000
                                    for r in (reference,reader)]
            reply(sync=match(reference,reader,req['durations']))
        elif 'start' in req:
            start,end = req['start'],req['end']
            checked = [0.]
            def clock(ms):
                if time.monotonic()>=checked[0]:
                    reader.verify()
                    checked[0] = time.monotonic()+.5
                reply(position=ms)
            offset = req.get('offset',0)
            def aligned():
                cursor = start+offset
                limit = end+offset
                while cursor<min(0,limit):
                    step = min(100, min(0,limit)-cursor)
                    yield bytes(step*RATE*4//1000)
                    cursor += step
                if cursor<limit:
                    yield from pcm(reader,cursor,limit,RATE,'stereo')
            play(aligned(),start,end,clock)
            reply(done=True)
        else:
            duration = req['duration']
            rate,layout = stream.rate,stream.layout
            if not rate or not layout or not 1<=len(layout.channels)<=32: raise ValueError('Unsupported audio layout.')
            def progress(ms):
                reader.verify()
                reply(progress=ms)
            start = req.get('start_ms',0)
            if start>=duration: raise ValueError('No overlap.')
            data = measure(pcm(reader,start,duration,rate,layout.name),rate,len(layout.channels),duration-start,progress)
            reader.verify()
            reply(analysis=data)


if __name__=='__main__':
    try: main()
    except Exception as exc:
        print(json.dumps(dict(error=str(exc) if type(exc)==ValueError else 'Cannot decode or play this track. Check the source and output device.')),flush=True)
