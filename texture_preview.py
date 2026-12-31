"""Opt-in CUDA/OpenGL interop. Only the Qt GUI thread owns GL resources."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import sys

from PySide6.QtCore import QRectF
from PySide6.QtGui import QOpenGLContext
from PySide6.QtOpenGL import QOpenGLTexture as Texture, QOpenGLTextureBlitter as Blitter

import preview_cuda


def packages():
    folder = str(Path(sys.prefix)/'playback-cuda')
    if not Path(folder).is_dir():
        raise RuntimeError('Install the optional playback packages first.')
    # Keep the base environment first for package metadata and other app tools.
    sys.path.insert(0,folder)
    try:
        import av
        if av.__version__!='19.1.0':
            raise RuntimeError('Native preview needs PyAV 19.1.0 in a fresh session.')
        import cupy
        from cuda.bindings import driver
    finally:
        sys.path.remove(folder)
    if folder not in sys.path: sys.path.append(folder)
    return av,cupy,driver


class Pixels:
    def __init__(self,array):
        self.array = array

    def sizeInBytes(self):
        return self.array.nbytes


class Decoder:
    def __init__(self,data):
        self.stack = ExitStack()
        self.picture = None
        self.data = deepcopy(data)
        self.executor = ThreadPoolExecutor(max_workers=1,thread_name_prefix='TexturePreview')

    def submit(self,index,width):
        return self.executor.submit(self.frame,index,width)

    def frame(self,index,width):
        if self.picture is None:
            import cupy as cp
            import layer_render,multitrack
            multitrack.validate(self.data)
            cp.cuda.Device(0).use()
            self.picture = layer_render.Picture(self.data,self.stack,accelerate='mapped')
            self.kernel = cp.RawKernel(preview_cuda.KERNEL,'preview_rgba')
        result = []
        for clip,reader,frame in self.picture.layers(index*1000/30):
            scale = min(width/frame.width,width*9/16/frame.height)*clip['size']/100
            w,h = max(1,round(frame.width*scale)),max(1,round(frame.height*scale))
            rgba = convert(self.kernel,frame,w,h)
            reader.verify()
            result.append((rgba,clip['x'],clip['y'],clip['opacity']))
        return result

    def release(self):
        self.picture = None
        self.stack.close()

    def close(self):
        self.executor.submit(self.release)
        self.executor.shutdown(wait=False)


def convert(kernel,frame,width,height):
    import cupy as cp
    y,uv = preview_cuda.planes(cp,frame)
    array = cp.empty((height,width,4),dtype=cp.uint8)
    preview_cuda.run(cp,kernel,frame,y,uv,array,width,height,4*width)
    return Pixels(array)


def checked(response):
    status,*values = response
    if int(status):
        raise RuntimeError('CUDA interop failed ('+str(status)+')')
    return values[0] if values else None


class Slot:
    def __init__(self,width,height):
        import cupy as cp
        from cuda.bindings import driver as d
        cp.cuda.Device(0).use()
        cp.cuda.runtime.free(0)
        self.driver = d
        self.resource = None
        t = self.texture = Texture(Texture.Target.Target2D)
        t.setFormat(Texture.TextureFormat.RGBA8_UNorm)
        t.setSize(width,height)
        t.setMipLevels(1)
        t.allocateStorage()
        t.setMinificationFilter(Texture.Filter.Linear)
        t.setMagnificationFilter(Texture.Filter.Linear)
        t.setWrapMode(Texture.WrapMode.ClampToEdge)
        try:
            if not t.isStorageAllocated(): raise RuntimeError('OpenGL texture allocation failed.')
            flags = d.CUgraphicsRegisterFlags.CU_GRAPHICS_REGISTER_FLAGS_WRITE_DISCARD
            self.resource = checked(d.cuGraphicsGLRegisterImage(t.textureId(),0x0DE1,int(flags)))
        except Exception:
            t.destroy()
            raise

    def copy(self,pixels):
        d = self.driver
        a = pixels.array
        w,h = self.texture.width(),self.texture.height()
        if (a.shape!=(h,w,4) or a.strides!=(4*w,4,1) or a.itemsize!=1 or a.device.id!=0):
            raise ValueError('Invalid device surface.')
        stream = d.CUstream(0)
        checked(d.cuGraphicsMapResources(1,self.resource,stream))
        try:
            target = checked(d.cuGraphicsSubResourceGetMappedArray(self.resource,0,0))
            desc = d.CUDA_MEMCPY2D()
            desc.srcMemoryType = d.CUmemorytype.CU_MEMORYTYPE_DEVICE
            desc.srcDevice = d.CUdeviceptr(a.data.ptr)
            desc.srcPitch = w*4
            desc.dstMemoryType = d.CUmemorytype.CU_MEMORYTYPE_ARRAY
            desc.dstArray = target
            desc.WidthInBytes = w*4
            desc.Height = h
            checked(d.cuMemcpy2D(desc))
        finally:
            checked(d.cuGraphicsUnmapResources(1,self.resource,stream))

    def close(self):
        if self.resource is not None:
            checked(self.driver.cuGraphicsUnregisterResource(self.resource))
            self.resource = None
        self.texture.destroy()


class Renderer:
    def __init__(self):
        self.slots = []
        self.blitter = Blitter()
        if not self.blitter.create(): raise RuntimeError('OpenGL texture shader failed.')

    def paint(self,rect,layers,width):
        textures = []
        for i,(pixels,x,y,opacity) in enumerate(layers):
            h,w,_ = pixels.array.shape
            if i<len(self.slots):
                t = self.slots[i].texture
                if (w,h)!=(t.width(),t.height()):
                    self.slots[i].close()
                    self.slots.pop(i)
                    # Later layers will be reallocated on demand.
                    while len(self.slots)>i: self.slots.pop().close()
            if i==len(self.slots): self.slots.append(Slot(w,h))
            self.slots[i].copy(pixels)
            textures.append((self.slots[i].texture,x,y,opacity))
        self.draw(rect,textures,width)

    def draw(self,rect,textures,width):
        gl = QOpenGLContext.currentContext().functions()
        gl.glDisable(0x0B71)  # depth test
        gl.glDisable(0x0C11)  # scissor
        gl.glClearColor(0,0,0,1)
        gl.glClear(0x4000)
        gl.glEnable(0x0BE2)
        gl.glBlendFuncSeparate(0x0302,0x0303,1,0x0303)
        scale = min(rect.width()/width,rect.height()/(width*9/16))
        self.blitter.bind()
        try:
            for t,x,y,opacity in textures:
                w,h = t.width()*scale,t.height()*scale
                left = (rect.width()-width*scale)/2+(width*scale-w)*x/100
                top = (rect.height()-width*scale*9/16)/2+(width*scale*9/16-h)*y/100
                transform = Blitter.targetTransform(QRectF(left,top,w,h),rect)
                self.blitter.setOpacity(opacity/100)
                self.blitter.blit(t.textureId(),transform,Blitter.Origin.OriginTopLeft)
        finally:
            self.blitter.release()
            gl.glDisable(0x0BE2)
        if gl.glGetError(): raise RuntimeError('OpenGL texture draw failed.')

    def close(self):
        try:
            while self.slots: self.slots.pop().close()
        finally:
            self.blitter.destroy()
