"""Fixed SDR color curves. The same RGB lookup tables serve preview and delivery."""
from functools import lru_cache
import json
from math import log2
from pathlib import Path

LIMITS = dict(exposure=20,contrast=50,shadows=60,highlights=60,warmth=50,tint=50,saturation=100,split=50)
ZERO = dict.fromkeys(LIMITS,0)
PRESETS = {
    'Neutral':ZERO,
    'Teal & amber':dict(ZERO,split=38,contrast=14,saturation=10),
    'Soft film':dict(ZERO,contrast=-12,shadows=16,highlights=-20,warmth=8,saturation=-12),
    'Cool steel':dict(ZERO,contrast=24,warmth=-16,split=14,saturation=-34),
    'Silver print':dict(ZERO,contrast=26,shadows=-6,highlights=-8,saturation=-100)
}


def validate(values):
    if values is None: return None
    if not isinstance(values,dict) or not values.keys()<=LIMITS.keys() or any(
            type(v)!=int or abs(v)>LIMITS[k] for k,v in values.items()):
        raise ValueError('Invalid grade controls. Choose a Library Sorter grade.')
    return dict(ZERO,**values) if any(values.values()) else None


def save(path,values):
    data = json.dumps(dict(version=1,grade=validate(values) or ZERO),indent=2)
    with Path(path).open('x',encoding='utf8') as f: f.write(data+'\n')


def load(path):
    with Path(path).open('rb') as f: data = f.read(8193)
    if len(data)>8192: raise ValueError('Grade file is too large.')
    obj = json.loads(data)
    if not isinstance(obj,dict) or obj.get('version')!=1 or not isinstance(obj.get('grade'),dict):
        raise ValueError('Choose a Library Sorter grade file.')
    return validate(obj['grade']) or ZERO


def auto(image):
    """Estimate a gentle exposure and neutral cast adjustment from a still."""
    sample = image.convert('RGB')
    sample.thumbnail((160,160))
    lights,neutrals = [],[]
    for r,g,b in sample.get_flattened_data():
        y = (54*r+183*g+19*b)/256
        if 6<y<249: lights.append(y)
        if 38<y<220 and max(r,g,b)-min(r,g,b)<.24*y:
            neutrals.append((r,g,b))
    if len(lights)<max(8,sample.width*sample.height//20):
        raise ValueError('Choose a frame with more midtones.')
    lights.sort()
    low,mid,high = [lights[int((len(lights)-1)*f)] for f in (.05,.5,.95)]
    def bounded(x,n): return max(-n,min(n,round(x)))
    spec = dict(ZERO,exposure=bounded(16*log2(112/mid),9),
                highlights=bounded(min(0,205-high)*.6,24),
                shadows=bounded(max(0,36-low)*.4,14),
                contrast=bounded((163-high+low)*.12,15))
    if len(neutrals)>=max(8,len(lights)//12):
        r,g,b = (sum(channel)/len(neutrals) for channel in zip(*neutrals))
        spec.update(warmth=bounded(160*(b-r)/(r+b),16),
                    tint=bounded(110*(2*g-r-b)/(2*g+r+b),14))
    return spec


@lru_cache(maxsize=32)
def curves(values):
    ev,contrast,shadows,highlights,warmth,tint,_,split = values
    gains = (warmth+tint,-tint,-warmth+tint)
    table = []
    for channel in range(3):
        last = 0
        for i in range(256):
            x = (i/255)**2.2 * 2**(ev/10)
            # Roll brightened highlights into white without crushing the midtones.
            if x>.72 and ev>0:
                maximum = 2**(ev/10)
                x = .72+(x-.72)/(1+(x-.72)*(1/.28-1/(maximum-.72)))
            x = x**(1/2.2)
            window = 4*x*(1-x)
            y = x+window*((x-.5)*contrast/100+(shadows*(1-x)**2+highlights*x*x)/240)
            y += window*(gains[channel]/400+(x-.5)*split*(1,.10,-1)[channel]/130)
            last = max(last,min(255,round(255*y)))
            table.append(last)
    return tuple(table)


def apply(image,values):
    from PIL import ImageEnhance
    spec = validate(values)
    if spec is None: return image
    corrected = image.convert('RGB').point(curves(tuple(spec[k] for k in LIMITS)))
    if spec['saturation']:
        corrected = ImageEnhance.Color(corrected).enhance(1+spec['saturation']/100)
    return corrected


def rgb(source):
    from PySide6.QtGui import QImage
    from PIL import Image
    raw = source.convertToFormat(QImage.Format_RGBA8888)
    return Image.frombytes('RGB',(raw.width(),raw.height()),bytes(raw.constBits()),'raw','RGBX')


def qt(image):
    from PySide6.QtGui import QImage
    return QImage(image.tobytes(),image.width,image.height,image.width*3,QImage.Format_RGB888).copy()
