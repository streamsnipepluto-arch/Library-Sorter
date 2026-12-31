"""Local soundtrack analysis and sample-aligned mixing for portrait edits."""
import hashlib
import json
from pathlib import Path
import sys

FORMATS = {'.wav':'wav','.mp3':'mp3','.flac':'flac','.m4a':'mov','.aac':'aac','.ogg':'ogg'}
RATE = 48000


def decode(path):
    import av
    import numpy as np
    path = Path(path)
    if not path.is_file() or path.suffix.lower() not in FORMATS:
        raise ValueError('Reconnect the music file or choose another local audio track.')
    limit = RATE*92
    pcm = bytearray()
    with path.open('rb') as stream,av.open(stream,format=FORMATS[path.suffix.lower()]) as source:
        if not source.streams.audio: raise ValueError('No audio stream in this file.')
        converter = av.AudioResampler(format='s16',layout='stereo',rate=RATE)
        def append(frame):
            for chunk in converter.resample(frame):
                pcm.extend(bytes(chunk.planes[0])[:chunk.samples*4])
        for frame in source.decode(audio=0):
            append(frame)
            if len(pcm)>=limit*4: break
        else: append(None)
    del pcm[limit*4:]
    if len(pcm)<RATE*4: raise ValueError('Choose at least one second of music.')
    return np.frombuffer(pcm,dtype=np.int16).reshape(-1,2)


def analyze(path):
    import numpy as np
    audio = decode(path)
    # Positive energy changes in 10 ms windows, keeping both stereo channels.
    blocks = audio[:len(audio)//480*480].reshape(-1,960)
    energy = np.sqrt(np.mean(np.square(blocks,dtype=np.float32),axis=1))
    if energy.max()<5: raise ValueError('The selected audio appears silent.')
    flux = np.maximum(0,np.diff(energy,prepend=0))
    flux[flux<max(energy.max()*.02,np.median(flux)*3)] = 0
    total = float(flux@flux)
    period = 0
    phase = 0
    if total:
        # Zero padding gives fractional periods. Prefer a strong fundamental over harmonics.
        size = 131072
        spectrum = np.abs(np.fft.rfft(flux,n=size))
        lo,hi = round(size/100),round(size/30)
        peaks = [i for i in range(lo,hi+1) if spectrum[i-1]<spectrum[i]>=spectrum[i+1]]
        if peaks and np.count_nonzero(flux>=flux.max()*.2)>=4:
            best = max(spectrum[i] for i in peaks)
            index = next(i for i in peaks if spectrum[i]>=best*.85)
            left,center,right = spectrum[index-1:index+2]
            adjustment = .5*(left-right)/(left-2*center+right)
            lag = size/(index+adjustment)
            nearest = round(lag)
            score = sum(float(flux[:-n]@flux[n:]) for n in range(nearest-1,nearest+2))/total
            if score>=.32 and spectrum[index]>=.24*flux.sum():
                period = round(lag*10,3)
                if abs(period-round(period))<.04: period = round(period)
                bins = np.bincount(np.rint(np.arange(len(flux))*10%period).astype(int),weights=flux,
                                   minlength=round(period)+1)
                bins[0] += bins[-1]
                bins = bins[:-1]
                votes = sum(np.roll(bins,i) for i in range(-14,15))
                phase = int(np.argmax(votes+bins*.1))
    return dict(path=str(path),digest=hashlib.sha256(audio).hexdigest(),length=len(audio)//48,
                period=period,phase=phase,level=-18,duck=True,auto=True,offset=0)


def plan(track,rows,cues):
    if not track: return None
    duration = rows[-1]['end']
    period = track['period']
    offset = track['offset']
    if track['auto']:
        offset = 0
        if period:
            # Favor agreement across cuts. Use the opening beat to break ties.
            cuts = [r['start'] for r in rows if r['start']<track['length']]
            def score(x):
                gaps = [abs((cut+x-track['phase']+period/2)%period-period/2) for cut in cuts]
                return sum(max(0,1-gap/80)**2 for gap in gaps),-gaps[0],-x
            offset = max(range(0,round(period),2),key=score)
    if not 0<=offset<track['length']: raise ValueError('Music start is outside the track.')
    return dict(track,offset=offset,duration=duration,cues=[(a,b) for a,b,_ in cues] if track['duck'] else [])


def mix(chunks,spec,start,overload):
    """Add music only on the edit clock. Absolute envelopes also work after seeking."""
    import numpy as np
    audio = decode(spec['path'])
    if hashlib.sha256(audio).hexdigest()!=spec['digest']:
        raise ValueError('Music changed. Select the track again before exporting.')
    offset = spec['offset']*48
    end = min(spec['duration']*48,len(audio)-offset)
    gain = 10**(spec['level']/20)
    envelope = np.ones(spec['duration']+1,dtype=np.float32)
    for a,b in spec['cues']:
        lo,hi = max(0,a-100),min(len(envelope),b+250)
        if hi<=lo: continue
        ramp = np.interp(np.arange(lo,hi),[a-100,a,b,b+250],[1,.25,.25,1])
        envelope[lo:hi] = np.minimum(envelope[lo:hi],ramp)
    pos = start*48
    peaked = False
    for block in chunks:
        frames = len(block)//4
        count = min(frames,end-pos)
        if count<=0:
            yield block
        else:
            buf = np.frombuffer(block,dtype=np.int16).reshape(-1,2).copy()
            t = np.arange(pos,pos+count)
            fade = np.minimum(1,np.minimum(t/2400,(end-1-t)/12000))
            volume = gain*fade*envelope[t//48]
            values = np.rint(buf[:count]+audio[offset+pos:offset+pos+count]*volume[:,None])
            if not peaked and (values.max()>32767 or values.min()<-32768):
                overload()
                peaked = True
            buf[:count] = values.clip(-32768,32767).astype(np.int16)
            yield buf.tobytes()
        pos += frames


if __name__=='__main__':
    try:
        result = analyze(json.loads(sys.stdin.buffer.readline())['path'])
        print(json.dumps(dict(done=True,track=result)))
    except Exception as exc:
        print(json.dumps(dict(error=str(exc) or 'Cannot decode music.')))
