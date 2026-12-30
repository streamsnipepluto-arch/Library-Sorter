"""Isolated ProRes Proxy encoder. Each complete directory contains one verified MOV and its receipt."""
from array import array
from contextlib import ExitStack
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import adaptive_performance as performance
import archive_index
import sorter as fs
import volumes
from video_acceleration import DecodeFailure

FOLDER = 'Library Sorter Proxies'
BASE = Fraction(1,90000)
RESERVE = 256*1024**2


class Cancelled(Exception): pass


def size(width,height,limit):
    scale = min(1,limit/max(width,height))
    return tuple(max(2,2*round(x*scale/2)) for x in (width,height))


def key(item,limit):
    return sha256(json.dumps([1,item,limit],sort_keys=True).encode()).hexdigest()[:24]


def location(path):
    uid,rel = volumes.key(path)
    return dict(uid=uid,rel=rel,signature=json.dumps(fs.existing_signature(path)))


def resolve(item,link):
    """Check both identities and the recorded relationship before using a proxy."""
    if not link: return None
    try:
        archive_index.locate(item,fs)
        path = archive_index.locate(link,fs)
        if path.parent.parent.name!="Proxies" or path.parent.parent.parent.name!=FOLDER or path.suffix.lower()!='.mov': return None
        receipt = path.parent/'receipt.json'
        if fs.existing_signature(receipt)[2]>65536: return None
        data = json.loads(receipt.read_text(encoding='utf8'))
        if (data['source']==item and data['proxy']==link and data['version']==1 and
                path.parent.name==key(item,data['limit'])):
            return path
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError):
        pass
    return None


def encode(reader,stack,path,limit,report):
    import av
    from audio_review import pcm
    from footage_worker import Reader
    info = reader.description()
    if not info['rate'] or reader.duration<=0: raise ValueError('Missing timing information.')
    if not info['streams'] and info.get('skipped_audio'):
        raise ValueError('No readable audio stream. Refusing to create a silent proxy.')
    if info['streams']>1 or (info['streams'] and not 1<=info['channels']<=8):
        raise ValueError('Expected one audio stream with up to eight channels or silent video.')
    rate = Fraction(info['rate'])
    width,height = size(info['width'],info['height'],limit)
    rotation = info['rotation']
    if rotation%90: raise ValueError('Unsupported camera rotation.')
    duration = round(reader.duration*1000)
    ticks = array('q')
    samples = 0
    digest = sha256()
    with av.open(str(path),'w',format='mov',options={'video_track_timescale':'90000'}) as out:
        v = out.add_stream('prores_ks',rate=rate,options={'profile':'proxy'})
        v.width,v.height = (height,width) if rotation%180 else (width,height)
        v.pix_fmt = 'yuv422p10le'
        v.codec_context.time_base = BASE
        v.thread_count = 2
        for field in ('colorspace','color_trc','color_primaries','color_range'):
            setattr(v.codec_context,field,getattr(reader.track.codec_context,field))
        audio = None
        if info['streams']:
            other = Reader(reader.item,stack)
            hz = info['hz']
            layout = other.audio[0].layout.name
            audio = out.add_stream('pcm_s16le',rate=hz)
            audio.layout = layout
            blocks = pcm(other,0,duration,hz,layout)
        def fill(until):
            nonlocal samples
            while audio is not None and samples<until*hz:
                block = next(blocks,None)
                if block is None: break
                digest.update(block)
                frame = av.AudioFrame(format='s16',layout=layout,samples=len(block)//(2*info['channels']))
                frame.planes[0].update(block)
                frame.sample_rate,frame.time_base,frame.pts = hz,Fraction(1,hz),samples
                samples += frame.samples
                for packet in audio.encode(frame): out.mux(packet)
        for frame in reader.sequence():
            if frame.pts is None or (frame.width,frame.height)!=(info['width'],info['height']):
                raise ValueError('Missing timestamps or variable dimensions.')
            tick = round((frame.pts-reader.origin)*reader.track.time_base/BASE)
            if ticks and tick<=ticks[-1]: raise ValueError('Non-increasing camera timestamps.')
            ticks.append(tick)
            report('Encoding · '+reader.backend,min(1,tick/90000/reader.duration))
            if rotation:
                pic = frame.reformat(width=width,height=height,format='rgb24').to_image()
                frame = av.VideoFrame.from_image(pic.rotate(rotation,expand=True))
            scaled = frame.reformat(width=v.width,height=v.height,format=v.pix_fmt)
            scaled.pts,scaled.time_base = tick,BASE
            scaled.pict_type = 0
            for packet in v.encode(scaled): out.mux(packet)
            fill(tick/90000)
        fill(duration/1000)
        for stream in (v,audio):
            if stream is not None:
                for packet in stream.encode(): out.mux(packet)
        dims = (v.width,v.height)
    count = written = 0
    check = sha256()
    with av.open(str(path),format='mov') as result:
        video = result.streams.video[0]
        if not video.duration or abs(float(video.duration*video.time_base)-reader.duration)>max(.002,1/float(rate)):
            raise ValueError('Proxy duration mismatch.')
        if (video.width,video.height)!=dims or video.codec_context.codec_tag!='apco':
            raise ValueError('Unexpected proxy profile or dimensions.')
        if len(result.streams.audio)!=info['streams']: raise ValueError('Missing proxy audio.')
        for packet in result.demux():
            for frame in packet.decode():
                if isinstance(frame,av.VideoFrame):
                    if count>=len(ticks) or round(frame.pts*frame.time_base/BASE)!=ticks[count]:
                        raise ValueError('Proxy timing mismatch.')
                    count += 1
                    report('Verifying',count/len(ticks))
                elif isinstance(frame,av.AudioFrame):
                    if frame.sample_rate!=hz or len(frame.layout.channels)!=info['channels']:
                        raise ValueError('Proxy audio layout mismatch.')
                    check.update(bytes(frame.planes[0])[:frame.samples*2*info['channels']])
                    written += frame.samples
    if audio is not None and written!=round(duration*hz/1000):
        raise ValueError('Audio duration mismatch.')
    if count!=len(ticks) or written!=samples or check.digest()!=digest.digest():
        raise ValueError('Incomplete proxy or mismatched PCM audio.')
    return dict(width=dims[0],height=dims[1],frames=count,samples=samples,duration_ms=duration)


def generate(item,parent,limit,progress=lambda *_:None,cancel=lambda:False,*,directory=None,pacer=None):
    try:
        return _generate(item,parent,limit,progress,cancel,directory,True,pacer)
    except DecodeFailure:
        if cancel(): raise Cancelled()
        progress('Restarting on CPU',0)
        return _generate(item,parent,limit,progress,cancel,directory,False,pacer)


def _generate(item,parent,limit,progress,cancel,directory,accelerate,pacer):
    import media_cache
    from footage_worker import Reader
    if limit not in (0,960,1280,1920): raise ValueError('Unknown proxy size.')
    fs.ensure(parent)
    root = parent/FOLDER/"Proxies"
    if cancel(): raise Cancelled()
    with ExitStack() as stack:
        r = Reader(item,stack,accelerate=accelerate)
        if r.mic: return 'External audio',None
        if FOLDER in r.path.parts: raise ValueError('Select the original, not a proxy.')
        if not limit and max(r.track.width,r.track.height)<=1280: return 'Already small',None
        limit = limit or 1280
        fs.ensure(root,create=True)
        dest = root/key(item,limit)
        filename = r.path.stem[:70]+'_Proxy.mov'
        held = root/(media_cache.HOLD+dest.name)
        if directory: media_cache.register(directory,root)
        if held.exists(): raise ValueError('Proxy on hold. Restore it in Media cache.')
        if dest.exists():
            link = location(dest/filename)
            if resolve(item,link): return 'Reused',link
            raise ValueError('Existing proxy does not match its receipt. Choose another folder.')
        stage = Path(tempfile.mkdtemp(dir=root,prefix='.partial-'))
        stage_id = fs.folder_id(stage)
        try:
            last = -1
            def report(phase,fraction):
                nonlocal last
                if pacer: pacer.step()
                now = time.monotonic()
                if now-last<.25: return
                if cancel(): raise Cancelled()
                last = now
                r.verify()
                if shutil.disk_usage(stage).free<RESERVE:
                    raise ValueError('Less than 256 MiB free. Choose another drive.')
                progress(phase,fraction)
            report('Preparing',0)
            details = encode(r,stack,stage/filename,limit,report)
            r.verify()
            link = location(stage/filename)
            link['rel'] = volumes.key(dest/filename)[1]
            receipt = dict(version=1,source=item,proxy=link,limit=limit,decoder=r.backend,**details)
            with (stage/'receipt.json').open('x',encoding='utf8') as f:
                json.dump(receipt,f,indent=2)
            if directory:
                digest = sha256()
                with (stage/filename).open('rb') as stream:
                    for block in iter(lambda:stream.read(1048576),b''):
                        report('Verifying',1)
                        digest.update(block)
                if fs.stamp(stage/filename)!=tuple(json.loads(link['signature'])):
                    raise ValueError('Proxy changed during verification.')
            if cancel(): raise Cancelled()
            if dest.exists() or held.exists(): raise FileExistsError('Proxy already exists.')
            if fs.folder_id(stage)!=stage_id: raise ValueError('Proxy workspace changed.')
            stage.rename(dest)
            if directory: media_cache.record(directory,root,receipt,digest.hexdigest())
            return 'Created',link
        finally:
            if stage.exists() and fs.folder_id(stage)==stage_id:
                shutil.rmtree(stage,ignore_errors=True)


def main():
    def emit(**data): print(json.dumps(data),flush=True)
    request = json.loads(sys.stdin.buffer.readline())
    pacer = performance.Manager(request.get('performance','Auto'))
    try:
        batch(request,emit,pacer)
    finally:
        pacer.close()


def batch(request,emit,pacer):
    cancel = Path(request['cancel']).exists
    if request.get('idle') is True:
        from workload_schedule import ProxyPacer
        pacer = ProxyPacer(pacer,Path(request['parent']),cancel,
                           Path(request['cancel']).with_name('run-now').exists,emit,Cancelled)
    for i,item in enumerate(request['items']):
        try:
            if request.get('idle') is True:
                pacer.step()
                pacer.validate()
            status,link = generate(item,Path(request['parent']),request['limit'],
                lambda phase,value:emit(index=i,phase=phase,value=value,load=pacer.status),
                cancel,directory=Path(request['reports']),pacer=pacer)
            emit(index=i,status=status,link=link)
        except Cancelled:
            emit(done='Cancelled')
            return
        except Exception as error:
            emit(index=i,status='Failed · '+str(error),link=None)
    emit(done='Finished')


if __name__=='__main__': main()
