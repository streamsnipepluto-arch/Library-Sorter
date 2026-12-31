"""One local, disposable playback check per process. Only a synthetic clip is read."""
import contextlib
import io
import json
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))


def decoder(name):
    import av
    from playback_probe import fixture
    from video_acceleration import device
    options = {}
    if name!='cpu':
        if name not in av.codec.hwaccel.hwdevices_available():
            raise ValueError('Decoder unavailable in this PyAV build.')
        options['hwaccel'] = device(name)
    with av.open(fixture(av),**options) as src:
        stream = src.streams.video[0]
        frame = next(src.decode(stream))
        if name!='cpu' and not stream.codec_context.is_hwaccel:
            raise ValueError('Software fallback detected.')
        if (frame.width,frame.height,frame.pts)!=(160,96,0):
            raise ValueError('Unexpected H.264 geometry or timestamp.')
        rgb = frame.reformat(format='rgb24')
        plane = memoryview(rgb.planes[0]).cast('B')
        for x,y in ((0,0),(80,48),(159,95)):
            pos = y*rgb.planes[0].line_size+3*x
            r,g,b = plane[pos:pos+3]
            if r<210 or max(g,b)>32:
                raise ValueError('Decoded pixels failed verification.')
    return 'H.264 sample verified · PyAV '+av.__version__


def graphics():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage
    import qt_layer_live as live
    app = QApplication.instance() or QApplication([])
    view = live.monitor()
    if not isinstance(view,live.GL): raise RuntimeError('OpenGL unavailable or disabled.')
    view.resize(160,90)
    view.setWindowTitle('Berserk Studios / GPU check')
    img = QImage(160,90,QImage.Format_RGB32)
    img.fill(0xff20c04a)
    view.layers = [(img,50,50,100)]
    view.resolution = 160
    try:
        view.show()
        app.processEvents()
        if not view.isValid(): raise RuntimeError('No valid OpenGL context.')
        result = view.grabFramebuffer()
        if result.isNull() or result.pixelColor(result.width()//2,result.height()//2).name()!='#20c04a':
            raise ValueError('OpenGL pixel verification failed.')
        view.makeCurrent()
        gl = view.context().functions()
        text = ' · '.join(str(gl.glGetString(n)) for n in (0x1F01,0x1F02))
        view.doneCurrent()
        return text
    finally:
        view.close()


def run(name):
    if name in ('cpu','cuda','d3d11va'): return decoder(name)
    if name=='gl': return graphics()
    if name=='texture':
        import texture_probe as probe
    elif name=='mapped':
        import playback_probe as probe
    else: raise ValueError('Unknown check.')
    output = io.StringIO()
    with contextlib.redirect_stdout(output): probe.check()
    return next((line for line in output.getvalue().splitlines() if line.startswith('CUDA device')),
                'Verified CUDA output pixels')


if __name__=='__main__':
    name = sys.argv[1]
    try:
        detail = run(name)
        passed = True
    except ModuleNotFoundError as exc:
        passed,detail = False,'Missing package · '+str(exc.name)
    except Exception as exc:
        passed = False
        # Avoid writing arbitrary exceptions, media names or machine paths to reports.
        message = str(exc).splitlines()
        detail = message[0][:145] if message and type(exc) in (ValueError,RuntimeError) and not any(c in message[0] for c in '/\\') else type(exc).__name__+' · Check GPU driver and runtime.'
    print(json.dumps(dict(probe=name,passed=passed,detail=detail[:190])))
    sys.exit(0 if passed else 1)
