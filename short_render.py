"""Isolated portrait encoder. Only the parent can publish a finished file."""
from contextlib import ExitStack
from fractions import Fraction
import json
import os
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

FIT = '9:16 fit'
CROP = '9:16 center crop'


def oriented(frame):
    picture = frame.to_image()
    if frame.rotation in (90,-90,180,-180):
        picture = picture.rotate(frame.rotation,expand=True)
    return picture


def portrait(frame,mode,point=None):
    from PIL import Image,ImageOps
    import subject_track
    picture = oriented(frame)
    size = (1080,1920)
    if mode==subject_track.TRACK and point:
        return picture.resize(size,Image.Resampling.BICUBIC,box=subject_track.box(*picture.size,point))
    if mode==FIT: return ImageOps.pad(picture,size,color='black')
    if mode==CROP: return ImageOps.fit(picture,size)
    raise ValueError('Select portrait framing.')


def encode(path,request,progress):
    import av
    import cut_mix
    import cut_playback
    rows = request['rows']
    duration = rows[-1]['end']
    if not 0<duration<=90000: raise ValueError('Use an edit of up to 90 seconds.')
    if any(not r['item'] for r in rows): raise ValueError('Resolve picture gaps before exporting.')
    if any((r['end']*30+999)//1000<=(r['start']*30+999)//1000 for r in rows):
        raise ValueError('A shot is shorter than one output frame. Review the edit.')
    def missing(_): raise ValueError('Missing audio. Reconnect the recording or choose a master mix.')
    clipped = []
    chunks = cut_mix.render(request['audio'],0,request.get('mix'),missing,
                            lambda:clipped.append(True),request.get('fades',()))
    if request.get('music'):
        import short_music
        chunks = short_music.mix(chunks,request['music'],0,lambda:clipped.append(True))
    effects = None
    if request.get('effects'):
        from short_effects import Effects
        effects = Effects(rows,request['effects'])
    overlay = None
    mark = None
    sequence = request.get('sequence') or {}
    intro,outro = sequence.get('intro',0),sequence.get('outro',0)
    if any(type(v)!=int or v not in range(0,2001,500) for v in (intro,outro)) or duration+intro+outro>90000:
        raise ValueError('Invalid brand sequence duration. Keep the complete export within 90 seconds.')
    if request.get('captions') or request.get('watermark') or sequence:
        from PySide6.QtGui import QGuiApplication
        from dynamic_captions import Overlay
        app = QGuiApplication.instance() or QGuiApplication(['short_render','-platform','offscreen'])
        if request.get('watermark'):
            from video_mark import Mark
            mark = Mark(**request['watermark'])
        if request.get('captions'): overlay = Overlay(**request['captions'])
        if sequence:
            from brand_sequence import Cards
            cards = Cards(sequence)
    frames = ((duration+intro+outro)*30+999)//1000
    with path.open('xb') as dest, av.open(dest,'w',format='mp4') as out, ExitStack() as stack:
        video = out.add_stream('libx264',rate=30)
        video.width,video.height = 1080,1920
        video.pix_fmt = 'yuv420p'
        video.thread_count = 4
        video.options = {'preset':'veryfast','crf':'19'}
        audio = out.add_stream('aac',rate=48000)
        audio.layout = 'stereo'
        audio.bit_rate = 192000
        samples = n = 0
        index = -1
        reader = None
        def blocks():
            if intro: yield bytes(intro*48*4)
            total = 0
            for block in chunks:
                total += len(block)
                yield block
            if total!=duration*48*4: raise ValueError('Incomplete source audio.')
            if outro: yield bytes(outro*48*4)
        for block in blocks():
            if not block: continue
            pcm = av.AudioFrame(format='s16',layout='stereo',samples=len(block)//4)
            pcm.planes[0].update(block)
            pcm.sample_rate = 48000
            pcm.pts = samples
            pcm.time_base = Fraction(1,48000)
            samples += pcm.samples
            for packet in audio.encode(pcm): out.mux(packet)
            while n*1600<samples:
                at = n*1000/30-intro
                if at<0 or at>=duration:
                    end = at>=duration
                    start = ((intro+duration)*30+999)//1000 if end else 0
                    image = cards.picture(end,n-start)
                else:
                    if index<0 or at>=rows[index]['end']:
                        if reader: reader.verify()
                        stack.close()
                        index += 1
                        row = rows[index]
                        reader = cut_playback.open_source(row['item'],stack)
                        if reader.mic or row['trim']+row['end']-row['start']>round(reader.duration*1000):
                            raise ValueError('Picture outside recording. Check the selected shot.')
                    seconds = (row['trim']+at-row['start'])/1000
                    frame = reader.frame_at(seconds)
                    import subject_track
                    point = (subject_track.at(request['paths'][index],at)
                             if request['framing']==subject_track.TRACK else None)
                    image = portrait(frame,request['framing'],point)
                    if effects: image = effects.render(image,at)
                    if mark: mark.burn(image)
                    if overlay: overlay.burn(image,at)
                output = av.VideoFrame.from_image(image)
                output.pts = n
                output.time_base = Fraction(1,30)
                for packet in video.encode(output): out.mux(packet)
                n += 1
                if n%10==0:
                    if reader: reader.verify()
                    progress(n*100//frames)
        if samples!=(duration+intro+outro)*48 or n!=frames: raise ValueError('Incomplete audio or picture.')
        reader.verify()
        for stream in (video,audio):
            for packet in stream.encode(): out.mux(packet)
    with av.open(str(path),'r') as check:
        if check.streams.video[0].frames!=frames or not check.streams.audio:
            raise ValueError('Incomplete MP4. Try exporting again.')
    return bool(clipped)


def publish(staged,path):
    import sorter
    sorter.ensure(path.parent)
    if os.name=='nt': os.rename(staged,path)
    else: os.link(staged,path)


if __name__=='__main__':
    def report(**values): print(json.dumps(values),flush=True)
    try:
        req = json.loads(sys.stdin.buffer.readline())
        if req.get('track'):
            import subject_track
            report(done=True,paths=subject_track.analyze(req['rows'],lambda percent:report(percent=percent)))
            sys.exit(0)
        peaks = encode(Path(req['staged']),req,lambda percent:report(percent=percent))
        report(done=True,peaks=peaks)
    except Exception as exc:
        report(error=str(exc) or type(exc).__name__)
