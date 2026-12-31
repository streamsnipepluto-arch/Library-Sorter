"""Isolated streaming preview worker. One request produces one bounded RGB packet."""
from contextlib import ExitStack
import json
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import layer_render
import multitrack


def packet(picture,index,width,mapped=None,offset=0,limit=0):
    rows,planes = [],[]
    for c,reader,frame in picture.layers(index*1000/30):
        rotated = abs(frame.rotation)==90
        w,h = (frame.height,frame.width) if rotated else (frame.width,frame.height)
        scale = min(width/w,width*9/16/h)*c['size']/100
        dw,dh = max(1,round(w*scale)),max(1,round(h*scale))
        sw,sh = (dh,dw) if rotated else (dw,dh)
        if mapped is not None:
            pitch = mapped.write(frame,offset,limit,sw,sh)
            offset += pitch*sh
        else:
            rgb = frame.reformat(width=sw,height=sh,format='rgb24')
            plane = rgb.planes[0]
            pitch = plane.line_size
            planes.append(memoryview(plane).cast('B')[:pitch*sh])
        reader.verify()
        rows.append([sw,sh,pitch,frame.rotation,c['x'],c['y'],c['opacity'],reader.backend])
    return dict(index=index,width=width,rows=rows),planes


def send(data,planes=()):
    out = sys.stdout.buffer
    out.write(json.dumps(data).encode()+b'\n')
    for block in planes: out.write(block)
    out.flush()


def serve():
    request = json.loads(sys.stdin.buffer.readline())
    data = request['data']
    multitrack.validate(data)
    if 'audio' in request:
        import audio_review
        start,end = request['audio'],data['duration']
        clipped = False
        def peak():
            nonlocal clipped
            clipped = True
        chunks = layer_render.audio(data,start,end,peak)
        audio_review.play(chunks,start,end,lambda ms:send(dict(ms=ms,clipped=clipped)))
        return
    shared = None
    if request.get('shared'):
        from PySide6.QtCore import QSharedMemory
        shared = QSharedMemory(request['shared'])
        if not shared.attach(): shared = None
    with ExitStack() as resources, ExitStack() as stack:
        mapped = None
        if shared is not None and request.get('cuda'):
            import preview_cuda
            mapped = preview_cuda.enable(shared)
            if mapped: resources.callback(mapped.close)
        accelerate = 'mapped' if mapped else True
        picture = layer_render.Picture(data,stack,accelerate=accelerate)
        for line in sys.stdin.buffer:
            index,width,offset,limit = json.loads(line)
            if width not in (480,640,960) or not 0<=index*1000<30*data['duration']:
                raise ValueError('Invalid frame request.')
            if shared is not None and not 0<=offset<=limit<=shared.size():
                raise ValueError('Invalid output range.')
            while True:
                try:
                    header,planes = packet(picture,index,width,mapped,offset,limit)
                    break
                except Exception:
                    if not accelerate: raise
                    stack.close()
                    # Retry the identical timestamp with normal hardware, then CPU.
                    accelerate = bool(mapped)
                    mapped = None
                    picture = layer_render.Picture(data,stack,accelerate=accelerate)
            if shared is not None and sum(map(len,planes))<=limit-offset:
                pos = offset
                for plane in planes:
                    shared.data()[pos:pos+len(plane)] = plane
                    pos += len(plane)
                header.update(shared=True,offset=offset,mapped=bool(mapped))
                send(header)
            else: send(header,planes)


if __name__=='__main__':
    try: serve()
    except Exception as exc: send(dict(error=str(exc) or type(exc).__name__))
