"""RAW types and read-only comparison pairing. Native dependencies load in the decoder only."""
import json
import math
from pathlib import Path

import archive_index
import sorter as fs
import volumes

EXTENSIONS = {'.cr3','.cr2','.nef','.nrw','.arw','.raf','.rw2','.orf','.pef','.srw','.raw','.dng'}
BALANCES = ('Camera','Auto','Daylight')
VERSION = '0.28.0'


def pair(item):
    path = archive_index.locate(item,fs)
    if path.suffix.lower() not in EXTENSIONS: raise ValueError('Select a RAW photo.')
    peers = [p for p in path.parent.iterdir() if p.stem.casefold()==path.stem.casefold()
             and p.suffix.lower() in ('.jpg','.jpeg','.jpe')]
    if not peers: return [item,item]
    if len(peers)>1: raise ValueError('Multiple JPEG companions. Keep the intended pair together in one folder.')
    peer = peers[0]
    uid,rel = volumes.key(peer)
    if uid!=item['uid']: raise ValueError('Drive changed. Reindex the folder.')
    return [item,dict(uid=uid,rel=rel,signature=json.dumps(fs.existing_signature(peer)))]


def gains(values):
    if not values or any(not math.isfinite(v) or v<=0 for v in values[:3]): return 'unavailable'
    return ' / '.join(f'{v/values[1]:.2f}' for v in values[:3])


def develop(stream,*,ev=0,balance='Camera',recover=False,small=False):
    import os
    os.environ.setdefault("OMP_NUM_THREADS","2")
    import rawpy
    from PIL import Image
    if balance not in BALANCES or not -2<=ev<=3: raise ValueError('Invalid RAW adjustment.')
    with rawpy.RawPy() as raw:
        raw.open_buffer(stream)
        sizes = raw.sizes
        if not 0<sizes.raw_width*sizes.raw_height<=64000000:
            raise ValueError('RAW sensor frame exceeds the 64 MP limit.')
        raw.unpack()
        camera = gains(raw.camera_whitebalance)
        daylight = gains(raw.daylight_whitebalance)
        if balance=='Camera' and camera=='unavailable': balance = 'Daylight'
        rgb = raw.postprocess(half_size=small,use_camera_wb=balance=='Camera',use_auto_wb=balance=='Auto',
            no_auto_bright=True,output_bps=8,output_color=rawpy.ColorSpace.sRGB,
            exp_shift=2.0**ev,exp_preserve_highlights=1.0 if recover and ev>0 else 0.0,
            highlight_mode=rawpy.HighlightMode.ReconstructDefault if recover else rawpy.HighlightMode.Clip)
        pic = Image.fromarray(rgb)
        pic.info['raw'] = f'{balance} WB · RGB gains relative to green · Camera {camera} · Daylight {daylight}'
        return pic
