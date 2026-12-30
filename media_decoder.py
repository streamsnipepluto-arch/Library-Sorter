"""Isolated local preview worker. One line of JSON per request and response."""
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import sorter as fs
import raw_engine
import volumes
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
import av

register_heif_opener(thumbnails=False)
Image.MAX_IMAGE_PIXELS = 64000000
av.logging.set_level(av.logging.ERROR)
VIDEO = {'.mov':'mov','.mp4':'mov','.m4v':'mov','.mkv':'matroska','.webm':'matroska',
         '.avi':'avi','.mts':'mpegts','.m2ts':'mpegts','.mxf':'mxf','.mpg':'mpeg','.mpeg':'mpeg'}
PHOTO = {'.jpg','.jpeg','.jpe','.heic','.heif','.png','.webp','.bmp','.tif','.tiff','.avif','.gif'}


def movie(stream,kind,fraction,limit):
    with av.open(stream,mode='r',format=kind,options={'protocol_whitelist':'pipe'}) as container:
        track = next(t for t in container.streams.video if not (t.disposition & av.stream.Disposition.attached_pic))
        width,height = track.width,track.height
        if not 0<width*height<=40000000: raise ValueError()
        track.thread_count = 2
        duration = float(track.duration*track.time_base) if track.duration else (container.duration or 0)/av.time_base
        target = (track.start_time or 0)+int(max(0,duration-.1)*fraction/track.time_base)
        if fraction and duration>0:
            container.seek(target,stream=track,backward=True)
        frame = None
        for i,frame in enumerate(container.decode(track)):
            if not fraction or frame.pts is None or frame.pts>=target or i>=240: break
        if frame is None: raise ValueError()
        scale = min(1,limit/max(frame.width,frame.height))
        img = frame.reformat(width=max(1,int(frame.width*scale)),height=max(1,int(frame.height*scale)),
                             format='rgb24').to_image()
        if frame.rotation in (-90,90,180,-180): img = img.rotate(frame.rotation,expand=True)
        at = float(((frame.pts or 0)-(track.start_time or 0))*track.time_base)
        return img,width,height,duration,max(0,at)


def decode(request,*,original=False,adjustments=None):
    path = Path(request['path'])
    uid,sig = request['uid'],tuple(request['sig'])
    if not path.is_absolute() or '..' in path.parts or not uid: return {'error':'Refresh the preview to verify this path.'}
    def current():
        return volumes.key(path)[0]==uid and fs.existing_signature(path)==sig
    limit = 192 if request['thumb'] else 1600
    try:
        if not current(): raise ValueError()
        stream = path.open('rb')
    except (OSError,ValueError):
        return {'error':'File changed or unavailable. Refresh the preview.'}
    duration = at = 0
    with stream:
        st = os.fstat(stream.fileno())
        if (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=sig or st.st_nlink!=1:
            return {'error':'File changed. Refresh the preview.'}
        ext = path.suffix.lower()
        if request.get('analyze'):
            if ext not in VIDEO: return {'error':'Unsupported video container.'}
            import video_analysis
            def notify(at,duration):
                if request.get('interactive'):
                    print(json.dumps(dict(progress=at,duration=duration)),flush=True)
                    if sys.stdin.buffer.readline().strip()!=b'continue': raise ValueError('Analysis stopped.')
            analysis = video_analysis.analyze(stream,VIDEO[ext],notify,recognize=request.get('recognize',False))
        elif ext in raw_engine.EXTENSIONS:
            if st.st_size>512*1024**2: return {'error':'RAW file exceeds 512 MiB.'}
            try:
                image = raw_engine.develop(stream,small=not original,**(adjustments or {}))
            except ImportError:
                return {'error':'Select a RAW photo in Media catalog and open RAW studio to install rawpy.'}
            except Exception:
                return {'error':'Unreadable or unsupported RAW photo. Check format and 64 MP sensor limit.'}
            w,h = image.size
            if not original: image.thumbnail((limit,limit))
        elif original and ext not in PHOTO: return {'error':'Unsupported still image.'}
        elif ext in VIDEO:
            image,w,h,duration,at = movie(stream,VIDEO[ext],min(1,max(0,request['fraction'])),limit)
        elif ext in PHOTO:
            with Image.open(stream,formats=['JPEG','HEIF','PNG','WEBP','BMP','TIFF','AVIF','GIF']) as src:
                w,h = src.size
                if w*h>Image.MAX_IMAGE_PIXELS: raise ValueError()
                if not original: src.thumbnail((limit,limit))
                image = ImageOps.exif_transpose(src).convert('RGB')
        else:
            return {'error':'No decoder for this format. Metadata only.'}
    if not current(): return {'error':'File changed during preview. Refresh the preview.'}
    if request.get('analyze'): return analysis
    if request.get('portrait'):
        import portrait
        return portrait.analyze(image)
    if original: return image
    out = BytesIO()
    image.save(out,'JPEG',quality=87)
    return dict(data=base64.b64encode(out.getvalue()).decode('ascii'),width=w,height=h,duration=duration,at=at)


if __name__=='__main__':
    for line in sys.stdin.buffer:
        try: result = decode(json.loads(line))
        except Exception: result = {'error':'Cannot decode this file. Metadata only.'}
        print(json.dumps(result,allow_nan=False),flush=True)
