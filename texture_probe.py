"""Run the same Qt widget and CUDA/GL copy used by Tracks in a disposable process."""
from pathlib import Path
import sys
if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))


def validate(image,overlay):
    if image.isNull(): raise RuntimeError('No OpenGL framebuffer.')
    for x,target in ((.25,(255,0,0)),(.75,(128,0,128) if overlay else (255,0,0))):
        color = image.pixelColor(int(image.width()*x),image.height()//2)
        if max(abs(a-b) for a,b in zip(color.getRgb(),target))>12:
            raise RuntimeError('Unexpected framebuffer color '+color.name())


def check():
    from PySide6.QtWidgets import QApplication
    import qt_layer_live as live
    import texture_preview as gpu
    import playback_probe,preview_cuda
    app = QApplication([])
    view = live.monitor()
    if not isinstance(view,live.GL): raise RuntimeError('OpenGL is unavailable.')
    errors = []
    view.texture_error.connect(errors.append)
    view.setWindowTitle('Berserk Studios / Texture check')
    view.resize(320,180)
    view.show()
    app.processEvents()
    if not view.isValid(): raise RuntimeError('Invalid OpenGL context.')
    try:
        view.makeCurrent()
        gl = view.context().functions()
        print('OpenGL renderer',gl.glGetString(0x1F01))
        view.doneCurrent()
        av,cp,_ = gpu.packages()
        cp.cuda.Device(0).use()
        print('CUDA device',cp.cuda.runtime.getDeviceProperties(0)['name'])
        hw = av.codec.hwaccel.HWAccel('cuda',options={'primary_ctx':'1'},
                                     allow_software_fallback=False,is_hw_owned=True)
        with av.open(playback_probe.fixture(av),hwaccel=hw) as src:
            frame = next(src.decode(video=0))
            kernel = cp.RawKernel(preview_cuda.KERNEL,'preview_rgba')
            red = gpu.convert(kernel,frame,160,90)
        blue = cp.zeros((90,80,4),dtype=cp.uint8)
        blue[:,:,2:] = 255
        cp.cuda.get_current_stream().synchronize()
        view.resolution = 160
        for overlay in (True,False,True):
            view.layers = [(red,50,50,100),(gpu.Pixels(blue),100,50,50 if overlay else 0)]
            image = view.grabFramebuffer()
            if errors: raise RuntimeError(errors[0])
            validate(image,overlay)
    finally:
        view.release_textures()
        view.close()
    print('PASS  NVDEC / CUDA device memory / OpenGL texture reuse and blending')


if __name__=='__main__':
    try: check()
    except Exception as exc:
        print('Native textures unavailable:',type(exc).__name__,str(exc))
        sys.exit(1)
