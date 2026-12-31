"""Exercise Tracks on disposable restored recordings, then decode the delivered file."""
from contextlib import ExitStack
from fractions import Fraction
from types import SimpleNamespace

import layer_render
import multitrack as mt
import sorter
import volumes


def verify(path,data):
    import av
    from PIL import ImageChops,ImageStat
    count = (data['duration']*30+999)//1000
    with av.open(str(path)) as src, ExitStack() as stack:
        if len(src.streams.video)!=1 or len(src.streams.audio)!=1:
            raise ValueError('Expected one picture and one sound stream.')
        video,sound = src.streams.video[0],src.streams.audio[0]
        if (video.name,video.width,video.height,sound.name,sound.sample_rate,sound.channels)!=(
                'h264',1920,1080,'aac',48000,2):
            raise ValueError('Unexpected delivery format.')
        reference = layer_render.Picture(data,stack)
        frames = samples = 0
        for frame in src.decode():
            if isinstance(frame,av.VideoFrame):
                if frame.pts is None or frame.pts*frame.time_base!=Fraction(frames,30):
                    raise ValueError('Delivery video clock changed.')
                if frames in (0,count//2,count-1):
                    expected = reference.frame(frames*1000/30,(1920,1080))
                    delta = ImageChops.difference(expected.resize((160,90)),frame.to_image().resize((160,90)))
                    if max(ImageStat.Stat(delta).mean)>12:
                        raise ValueError('Rendered picture differs from the saved edit.')
                frames += 1
            elif isinstance(frame,av.AudioFrame):
                if frame.pts is None or frame.pts*frame.time_base!=Fraction(samples,48000):
                    raise ValueError('Delivery audio clock changed.')
                samples += frame.samples
        # AAC can finish with one partially filled 1024-sample packet.
        if frames!=count or not 0<=samples-data['duration']*48<1024:
            raise ValueError('Incomplete delivery or unexpected padding.')
    return frames,samples


def rehearse(root,paths,durations,audible,log):
    # Prefer an audible base, then a distinct overlay. Very short clips can still be restored.
    usable = [i for i,d in enumerate(durations) if d>=100]
    if len(usable)<2:
        raise ValueError('Delivery rehearsal needs two clips of at least 100 ms.')
    first,second = sorted(usable,key=lambda i:not audible[i])[:2]
    length = min(3000,durations[first],durations[second])
    def source(i):
        path = paths[i]
        from edit_proxies import location
        return dict(location(path),root=volumes.key(path.parent)[1],
                    identity=list(sorter.folder_id(path.parent)))
    base = mt.initial([dict(start=0,end=length,item=source(first))],None)
    if not audible[first]: base['muted'].append('A1')
    editor = mt.Layers(base)
    editor.change('split',base['clips'][0]['id'],at=length//2)
    before = editor.data
    overlay = dict(mt.clip('V2',0,length,source(second)),size=45,x=95,y=5,opacity=85)
    editor.change('add',clips=[overlay])
    edit = editor.data
    editor.replay()
    if editor.data!=before: raise ValueError('Undo changed the underlying timeline.')
    editor.replay(True)
    if editor.data!=edit: raise ValueError('Redo failed to recover the overlay.')
    rev = SimpleNamespace(project='Delivery rehearsal',number=1)
    store = mt.Store(root,rev,1)
    initial = store.save(base,None,0)
    version = store.save(edit,initial,initial)
    reopened = mt.Store(root,rev,1)
    data = reopened.read(version)
    if data!=edit or reopened.read(initial)!=base:
        raise ValueError('Saved layer versions changed.')
    log(f'Tracks · clips {first+1} and {second+1} · split, undo, redo and both revisions verified')
    path = root/'Delivery.mp4'
    peaks = layer_render.encode(path,data,0,length,(1920,1080),lambda _:None)
    frames,samples = verify(path,data)
    mode = 'camera mix' if audible[first] else 'intentional silence'
    log(f'Delivery verified · 1080p30 · {frames} frames · {samples} decoded stereo samples · {mode}')
    if peaks: log('Review audio levels · clipping detected')
