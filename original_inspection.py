"""Isolated still-image decoder. Full frames exist only for this inspection."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

from PIL import Image, ImageChops
import media_decoder
import photo_quality
import sorter as fs
import volumes

CROP = (360,240)
FOCUS = 128


def png(image):
    stream = BytesIO()
    image.save(stream,'PNG',compress_level=1)
    return base64.b64encode(stream.getvalue()).decode('ascii')


def bounds(dimensions,center,size):
    width,height = (min(d,s) for d,s in zip(dimensions,size))
    x,y = (max(0,min(d-s,round(c*d-s/2))) for d,c,s in zip(dimensions,center,(width,height)))
    return x,y,x+width,y+height


def clipped(rgb):
    red,green,blue = rgb.split()
    return ImageChops.lighter(ImageChops.lighter(red,green),blue).point([0]*255+[255])


def overview(pic):
    small = pic.copy() if max(pic.size)<=192 else pic.resize(
        tuple(max(1,round(d*192/max(pic.size))) for d in pic.size),Image.Resampling.LANCZOS,reducing_gap=2)
    hist = pic.histogram()
    return dict(size=pic.size,histogram=hist,overview=png(small),
                saturated=[hist[i] for i in (255,511,767)])


def region(pic,center,overlay):
    rect = bounds(pic.size,center,CROP)
    focus = bounds(pic.size,center,(FOCUS,FOCUS))
    gray = pic.crop(focus).convert('L')
    quality = photo_quality.measure(gray.tobytes(),*gray.size)
    tile = pic.crop(rect)
    mask = clipped(tile)
    count = mask.histogram()[255]
    if overlay: tile.paste((255,0,200),mask=mask)
    return dict(crop=png(tile),rect=rect,focus=focus,clipped=count,
                sharpness=quality.sharpness if quality else None)


class Session:
    def __init__(self,items):
        if len(items)!=2: raise ValueError('Choose two photos.')
        self.items = items
        self.frames = []
        self.adjustments = dict(ev=0,balance="Camera",recover=False)
        for item,path in zip(items,self.paths()):
            pic = media_decoder.decode(dict(path=str(path),uid=item['uid'],sig=item['sig'],thumb=False),original=True)
            if isinstance(pic,dict): raise ValueError(pic['error'])
            self.frames.append(pic)

    def paths(self):
        mounts = volumes.online()
        paths = []
        for item in self.items:
            uid = item['uid']
            path = volumes.resolve(uid,item['rel'],mounts)
            if volumes.key(path)[0]!=uid or fs.existing_signature(path)!=tuple(item['sig']):
                raise ValueError('Original changed. Index the folder again.')
            paths.append(path)
        return paths

    def render(self,request):
        paths = self.paths()
        settings = request.get('raw')
        changed = settings is not None and settings!=self.adjustments
        if changed:
            item = self.items[0]
            pic = media_decoder.decode(dict(path=str(paths[0]),uid=item['uid'],sig=item['sig'],thumb=False),
                                       original=True,adjustments=settings)
            if isinstance(pic,dict): raise ValueError(pic['error'])
            self.frames[0] = pic
            self.adjustments = settings
        centers = request.get('centers',[request['center']]*2)
        if len(centers)!=2: raise ValueError('Invalid positions.')
        results = []
        for pic,center in zip(self.frames,centers):
            if len(center)!=2 or not all(0<=v<=1 for v in center): raise ValueError('Invalid position.')
            data = region(pic,center,request['overlay'])
            if 'items' in request or (changed and not results):
                data.update(overview(pic))
                data['balance'] = pic.info.get('raw','')
            if request.get('fit'):
                fit = pic.resize(tuple(max(1,round(d*min(1,400/pic.width,260/pic.height))) for d in pic.size),
                                 Image.Resampling.LANCZOS,reducing_gap=2)
                data['fit'] = png(fit)
            results.append(data)
        self.paths()
        return dict(images=results)


if __name__=='__main__':
    session = None
    for line in sys.stdin.buffer:
        try:
            req = json.loads(line)
            if session is None: session = Session(req['items'])
            answer = session.render(req)
        except (OSError,Image.DecompressionBombError):
            answer = dict(error='Original unavailable, too large or unreadable. Check both drives and reindex.')
        except ValueError as exc:
            answer = dict(error=str(exc) or 'Could not inspect this pair.')
        except Exception:
            answer = dict(error='Unable to decode this pair. Cached review is still available.')
        print(json.dumps(answer),flush=True)
        if 'error' in answer: break
