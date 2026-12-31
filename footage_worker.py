"""One persistent local decoder per pane. The parent requests both at the same clock time."""
import base64
from contextlib import ExitStack
from io import BytesIO
import json
from math import isfinite
import os
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import av
import archive_index
import media_decoder
import sorter as fs
import volumes
import video_acceleration as accel


def readable_audio(streams):
    """PyAV can expose an audio stream with no decoder before the stereo mix."""
    usable = []
    for stream in streams:
        codec = stream.codec_context
        if codec is not None and codec.sample_rate and codec.layout and codec.layout.channels:
            usable.append(stream)
    return sorted(usable,key=lambda stream:not bool(stream.disposition & av.stream.Disposition.default))


class Reader:
    def __init__(self,item,stack,*,accelerate=False,preference=None):
        self.item = item
        self.path = archive_index.locate(item,fs)
        self.sig = tuple(json.loads(item['signature']))
        self.mic = self.path.suffix.lower()=='.wav'
        self.resources = stack.enter_context(ExitStack())
        self.fallback = []
        self._open()
        if self.mic: return
        self.mapped = accelerate=="mapped"
        choices = accel.candidates(self.track.codec_context.name,preference) if accelerate else []
        if self.mapped: choices = [n for n in choices if n=='cuda']
        self._start()
        if choices:
            # PyAV 16 hardware transfers can drop frame side data such as rotation.
            if self.frame.rotation: return
            reference = self.origin,self.track.time_base,self.frame.width,self.frame.height
            for name in choices:
                self.verify()
                try:
                    self._open(name)
                    self._start()
                    if self.frame.rotation or reference!=(self.origin,self.track.time_base,self.frame.width,self.frame.height):
                        raise ValueError('Hardware frame does not match source timing or geometry.')
                    self.verify()
                    return
                except Exception:
                    self.fallback.append(name)
                    self._open()
            self._start()

    def _open(self,name=None):
        self.resources.close()
        self.cached = None
        self.backend = 'CPU'
        self.stream = self.resources.enter_context(self.path.open('rb'))
        self.verify()
        options = {}
        if name:
            if self.mapped:
                from av.codec.hwaccel import HWAccel
                options['hwaccel'] = HWAccel('cuda',options={'primary_ctx':'1'},
                                              allow_software_fallback=False,is_hw_owned=True)
            else:
                options['hwaccel'] = accel.device(name)
        self.container = self.resources.enter_context(av.open(self.stream,mode='r',
            format="wav" if self.mic else media_decoder.VIDEO[self.path.suffix.lower()],
            options={'protocol_whitelist':'pipe'},**options))
        self.audio = readable_audio(self.container.streams.audio)
        if self.mic:
            if not self.audio: raise ValueError('No supported audio stream.')
            self.track = t = self.audio[0]
            self.origin = t.start_time or 0
            self.duration = float(t.duration*t.time_base) if t.duration else (self.container.duration or 0)/av.time_base
            return
        self.track = t = next(t for t in self.container.streams.video if not t.disposition & av.stream.Disposition.attached_pic)
        if not 0<t.width*t.height<=40000000: raise ValueError('Invalid video dimensions.')
        if name:
            if not t.codec_context.is_hwaccel: raise ValueError('No compatible hardware decoder.')
            self.backend = name.upper()
        else:
            t.thread_count = 2
        self.duration = float(t.duration*t.time_base) if t.duration else (self.container.duration or 0)/av.time_base

    def _start(self):
        self.frames = self.container.decode(self.track)
        self.frame = next(self.frames)
        self.origin = self.frame.pts
        if self.origin is None: raise ValueError('Clip has no usable timestamps.')
        self.following = None
        self.eof = False

    def description(self):
        audio = self.audio
        info = dict(channels=len(audio[0].layout.channels) if audio else 0,
                    hz=audio[0].rate if audio else 0,streams=len(audio),
                    skipped_audio=len(self.container.streams.audio)-len(audio))
        if not self.mic:
            t = self.track
            rate = t.guessed_rate or t.average_rate or t.base_rate
            info.update(width=t.width,height=t.height,rate=str(rate) if rate else '',
                        rotation=self.frame.rotation)
        return info

    def verify(self):
        st = os.fstat(self.stream.fileno())
        if ((st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=self.sig or st.st_nlink!=1 or
                volumes.key(self.path)[0]!=self.item['uid'] or fs.existing_signature(self.path)!=self.sig):
            raise ValueError('Clip changed or disconnected. Reindex and reopen.')

    def position(self):
        return float((self.frame.pts-self.origin)*self.track.time_base)

    def render(self,seconds,limit):
        self.verify()
        if not isfinite(seconds) or seconds<0: raise ValueError('Invalid preview time.')
        try:
            return self._render(seconds,limit)
        except Exception:
            if self.backend=='CPU': raise
            self.verify()
            self.fallback.append(self.backend.lower())
            self._open()
            self._start()
            return self._render(seconds,limit)

    def sequence(self):
        yield self.frame
        try:
            yield from self.frames
        except Exception as exc:
            if self.backend=='CPU': raise
            raise accel.DecodeFailure() from exc

    def frame_at(self,seconds):
        if self.duration>0: seconds = min(seconds,max(0,self.duration-.001))
        if seconds<self.position()-.00001 or seconds-self.position()>1.5:
            target = self.origin+int(seconds/self.track.time_base)
            self.container.seek(target,stream=self.track,backward=True)
            self.frames = self.container.decode(self.track)
            self.frame = next(self.frames)
            self.following = None
            self.eof = False
        while not self.eof:
            if self.following is None: self.following = next(self.frames,None)
            if self.following is None:
                self.eof = True
                break
            if self.following.pts is None: raise ValueError('Missing frame timestamp.')
            if float((self.following.pts-self.origin)*self.track.time_base)>seconds+.00001: break
            self.frame,self.following = self.following,None
        f = self.frame
        if not 0<f.width*f.height<=40000000: raise ValueError('Frame too large.')
        return f

    def _render(self,seconds,limit):
        f = self.frame_at(seconds)
        if self.cached and self.cached[0] is f and self.cached[1]==limit:
            self.verify()
            return self.cached[2].copy()
        scale = min(1,limit/max(f.width,f.height))
        pic = f.reformat(width=max(1,int(f.width*scale)),height=max(1,int(f.height*scale)),format='rgb24').to_image()
        if f.rotation in (90,-90,180,-180): pic = pic.rotate(f.rotation,expand=True)
        out = BytesIO()
        pic.save(out,'JPEG',quality=84)
        self.verify()
        result = dict(at=self.position(),jpeg=base64.b64encode(out.getvalue()).decode('ascii'),decoder=self.backend)
        self.cached = (f,limit,result)
        return result.copy()


def serve():
    readers = []
    import edit_proxies
    with ExitStack() as stack, ExitStack() as proxies:
        attached = None
        previews = {}
        def render(i,seconds,limit):
            original = readers[i]
            original.verify()
            if i in previews:
                try:
                    frame = previews[i].render(seconds,limit)
                    frame['proxy'] = True
                    return frame
                except Exception:
                    previews.pop(i)
            return original.render(seconds,limit)
        for line in sys.stdin.buffer:
            try:
                req = json.loads(line)
                if 'items' in req:
                    stack.close()
                    attached = None
                    readers = [Reader(item,stack,accelerate=True) for item in req['items']]
                if req.get('proxies',[])!=attached:
                    attached = req.get('proxies',[])
                    proxies.close()
                    previews.clear()
                    for i,(r,link) in enumerate(zip(readers,attached)):
                        if not r.mic and edit_proxies.resolve(r.item,link):
                            try: previews[i] = Reader(link,proxies)
                            except Exception: pass
                if 'positions' in req:
                    pictures = []
                    for i,(r,ms) in enumerate(zip(readers,req['positions'])):
                        r.verify()
                        if ms is None or ms<0 or ms>=round(1000*r.duration):
                            pictures.append(None)
                        elif r.mic: pictures.append(dict(at=ms/1000))
                        else: pictures.append(render(i,ms/1000,400))
                    result = dict(pictures=pictures,durations=[round(r.duration*1000) for r in readers])
                    if 'items' in req: result['descriptions'] = [r.description() for r in readers]
                    print(json.dumps(result),flush=True)
                    continue
                limit = 640 if len(readers)>1 else 960
                if req.get('tile'): limit = 180
                def preview(i,r):
                    seconds = (req['ms']+(req.get('offset',0) if i else 0))/1000
                    if i and (seconds<0 or (req.get('aligned') and r.duration and seconds>=r.duration)):
                        return dict(message='Outside B recording')
                    if r.mic: return dict(message='External WAV',at=seconds)
                    return render(i,seconds,limit)
                result = dict(pictures=[preview(i,r) for i,r in enumerate(readers)],
                              durations=[r.duration for r in readers])
                for r in readers: r.verify()
                print(json.dumps(result,allow_nan=False),flush=True)
            except Exception as exc:
                message = str(exc) if type(exc)==ValueError else 'Cannot read video. Check the clip and drive.'
                print(json.dumps(dict(error=message)),flush=True)
                break


if __name__=='__main__': serve()
