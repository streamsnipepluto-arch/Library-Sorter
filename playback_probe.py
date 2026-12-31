"""Exercise NVDEC, CUDA conversion and a second Qt mapping without any user files."""
from io import BytesIO
from pathlib import Path
import sys
from uuid import uuid4

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))


def fixture(av):
    buffer = BytesIO()
    with av.open(buffer,mode='w',format='mp4') as out:
        stream = out.add_stream('libx264',rate=30)
        c = stream.codec_context
        c.width,c.height,c.pix_fmt = 160,96,'yuv420p'
        c.options = {'x264-params':'colorprim=bt709:transfer=bt709:colormatrix=bt709:range=tv'}
        # Limited-range BT.709 red. Exercise both chroma channels and padded rows.
        frame = av.VideoFrame(160,96,'yuv420p')
        for p,value in zip(frame.planes,(63,102,240)):
            p.update(bytes([value])*p.buffer_size)
        for packet in stream.encode(frame)+stream.encode():
            out.mux(packet)
    buffer.seek(0)
    return buffer


def check():
    from PySide6.QtCore import QSharedMemory
    from PySide6.QtGui import QImage
    import preview_cuda
    shared = QSharedMemory('LibrarySorterProbe'+uuid4().hex)
    if not shared.create(60*1024**2): raise RuntimeError(shared.errorString())
    reader = QSharedMemory(shared.key())
    if not reader.attach(): raise RuntimeError(reader.errorString())
    mapped = preview_cuda.enable(shared,strict=True)
    try:
        import av
        hw = av.codec.hwaccel.HWAccel('cuda',options={'primary_ctx':'1'},
                                     allow_software_fallback=False,is_hw_owned=True)
        with av.open(fixture(av),hwaccel=hw) as src:
            frame = next(src.decode(video=0))
            if frame.format.name!='cuda': raise RuntimeError('NVDEC did not return a device frame.')
            pitch = mapped.write(frame,64,shared.size(),81,48)
            view = QImage(reader.data()[64:64+pitch*48],81,48,pitch,QImage.Format_RGB888)
            for x,y in ((0,0),(40,24),(80,47)):
                color = view.pixelColor(x,y)
                if color.red()<240 or max(color.green(),color.blue())>15:
                    raise RuntimeError('Unexpected CUDA output '+color.name())
            del view
    finally:
        mapped.close()
    print('PASS  NVDEC -> CUDA -> shared Qt image. Final screen upload is separate.')


if __name__=='__main__':
    try: check()
    except Exception as exc:
        print('CUDA mapped preview unavailable:',type(exc).__name__,str(exc))
        sys.exit(1)
