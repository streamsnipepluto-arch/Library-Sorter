"""Local compositor and bounded 48 kHz mixdown shared by preview and delivery."""
from array import array
from bisect import bisect_right
from contextlib import ExitStack
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path
import json
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import cut_playback
import cut_mix
import multitrack as mt
import short_render


def active(data,track):
    return sorted((c for c in data['clips'] if c['track']==track),key=lambda c:c['start']) if mt.enabled(data,track) else []


class Picture:
    def __init__(self,data,stack,*,accelerate=False):
        self.accelerate = accelerate
        self.tracks = []
        for t in mt.VIDEO:
            clips = active(data,t)
            self.tracks.append((clips,[c['start'] for c in clips],stack.enter_context(ExitStack())))
        self.current = {}

    def layers(self,at):
        for clips,starts,stack in self.tracks:
            idx = bisect_right(starts,at)-1
            if idx<0: continue
            c = clips[idx]
            if at>=c['start']+c['length'] or not c['opacity']: continue
            if self.current.get(stack,(None,))[0]!=c['id']:
                stack.close()
                reader = cut_playback.open_source(c['item'],stack,accelerate=self.accelerate) if self.accelerate else cut_playback.open_source(c['item'],stack)
                if reader.mic or c['trim']+c['length']>round(reader.duration*1000):
                    raise ValueError('Picture outside recording on '+c['track'])
                self.current[stack] = c['id'],reader
            reader = self.current[stack][1]
            frame = reader.frame_at((at-c['start']+c['trim'])/1000)
            yield c,reader,frame

    def frame(self,at,size):
        from PIL import Image,ImageOps
        out = Image.new('RGB',size)
        for c,reader,frame in self.layers(at):
            source = short_render.oriented(frame).convert('RGB')
            reader.verify()
            tile = ImageOps.contain(source,tuple(max(1,round(n*c['size']/100)) for n in size))
            x,y = (round((limit-value)*c[k]/100) for k,limit,value in zip(('x','y'),size,tile.size))
            if c['opacity']<100:
                tile = Image.blend(out.crop((x,y,x+tile.width,y+tile.height)),tile,c['opacity']/100)
            out.paste(tile,(x,y))
        return out


def lane(data,clips,start,end,warn):
    cursor = start
    for c in clips:
        a,b = max(start,c['start']),min(end,c['start']+c['length'])
        if b<=a: continue
        yield from cut_mix.zeros(a-cursor)
        offset = a-c['start']
        row = dict(start=0,end=b-a,trim=c['trim']+offset,item=c['item'])
        mix = None
        if c['origin'] is not None:
            mix = dict(data['mix'],dialogue_ranges=[(0,b-a,c['origin']+offset)])
        def missing(_):
            raise ValueError('Audio unavailable on '+c['track']+'. Reconnect, mute or remove this audio.')
        gain = 10**(c['gain']/20)
        for block in cut_mix.render([row],0,mix,missing,warn):
            if not c['gain']: yield block
            else:
                scaled = array('h')
                for sample in memoryview(block).cast('h'):
                    value = round(sample*gain)
                    if not -32768<=value<=32767: warn()
                    scaled.append(min(32767,max(-32768,value)))
                yield scaled.tobytes()
        cursor = b
    yield from cut_mix.zeros(end-cursor)


def audio(data,start,end,warn):
    streams = [cut_mix.blocks(lane(data,clips,start,end,warn)) for t in mt.AUDIO if (clips:=active(data,t))]
    if not streams:
        yield from cut_mix.zeros(end-start)
        return
    for group in zip_longest(*streams,fillvalue=b''):
        if len(set(map(len,group)))!=1: raise ValueError('Audio track duration mismatch.')
        if len(group)==1:
            yield group[0]
            continue
        samples = array('h')
        for values in zip(*(memoryview(b).cast('h') for b in group)):
            n = sum(values)
            if not -32768<=n<=32767: warn()
            samples.append(max(-32768,min(32767,n)))
        yield samples.tobytes()


def encode(path,data,start,end,size,progress):
    import av
    mt.validate(data)
    if not 0<=start<end<=data['duration']: raise ValueError('Invalid render range.')
    clipped = False
    def warn():
        nonlocal clipped
        clipped = True
    count = (end-start)*48
    with path.open('xb') as dest,av.open(dest,'w',format='mp4') as out,ExitStack() as stack:
        picture = Picture(data,stack)
        video = out.add_stream('libx264',rate=30)
        video.width,video.height = size
        video.pix_fmt = 'yuv420p'
        video.thread_count = 4
        video.options = {'preset':'veryfast','crf':'18'}
        sound = out.add_stream('aac',rate=48000)
        sound.layout = 'stereo'
        sound.bit_rate = 192000
        samples = n = 0
        for block in audio(data,start,end,warn):
            pcm = av.AudioFrame(format='s16',layout='stereo',samples=len(block)//4)
            pcm.planes[0].update(block)
            pcm.sample_rate = 48000
            pcm.pts,pcm.time_base = samples,Fraction(1,48000)
            samples += pcm.samples
            for packet in sound.encode(pcm): out.mux(packet)
            while n*1600<samples:
                f = av.VideoFrame.from_image(picture.frame(start+n*1000/30,size))
                f.pts,f.time_base = n,Fraction(1,30)
                for packet in video.encode(f): out.mux(packet)
                n += 1
                if n%10==0: progress(min(99,n*160000//count))
        if samples!=count: raise ValueError('Incomplete mix.')
        for stream in (video,sound):
            for packet in stream.encode(): out.mux(packet)
    with av.open(str(path)) as check:
        if check.streams.video[0].frames!=n or not check.streams.audio: raise ValueError('Incomplete MP4.')
    return clipped


def run(req):
    if 'probe' in req:
        with ExitStack() as stack:
            reader = cut_playback.open_source(req['probe'],stack)
            reader.verify()
            return dict(length=round(reader.duration*1000),video=not reader.mic,audio=bool(reader.audio))
    data = req['data']
    mt.validate(data)
    if 'frame' in req:
        import base64,io
        buf = io.BytesIO()
        with ExitStack() as stack:
            Picture(data,stack).frame(req['frame'],(960,540)).save(buf,'PNG')
        return dict(image=base64.b64encode(buf.getvalue()).decode())
    start = req.get('preview',0)
    preview = 'preview' in req
    end = min(start+5000,data['duration']) if preview else data['duration']
    clipped = encode(Path(req['staged']),data,start,end,(960,540) if preview else (1920,1080),
                     lambda n:print(json.dumps(dict(percent=n)),flush=True))
    return dict(peaks=clipped)


if __name__=='__main__':
    try: print(json.dumps(dict(done=True,**run(json.loads(sys.stdin.buffer.readline())))),flush=True)
    except Exception as exc: print(json.dumps(dict(error=str(exc) or type(exc).__name__)),flush=True)
