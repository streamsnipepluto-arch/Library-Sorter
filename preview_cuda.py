"""Optional NVDEC -> mapped Qt buffer. No GUI imports or file IO."""
import ctypes
import sys
from pathlib import Path

KERNEL = r'''
__device__ void convert_nv12(const unsigned char* y, const unsigned char* uv,
    unsigned char* out, int w, int h, int ys, int uvs, int dw, int dh, int pitch, int hd, int channels) {
    int x = blockIdx.x*blockDim.x+threadIdx.x;
    int v = blockIdx.y*blockDim.y+threadIdx.y;
    if (x>=dw || v>=dh) return;
    float sx = fmaxf(0.f,(x+.5f)*w/dw-.5f);
    float sy = fmaxf(0.f,(v+.5f)*h/dh-.5f);
    int i = (int)sx, j = (int)sy;
    int i1 = min(i+1,w-1), j1 = min(j+1,h-1);
    float a = sx-i, b = sy-j;
    float top = (1-a)*y[j*ys+i]+a*y[j*ys+i1];
    float bot = (1-a)*y[j1*ys+i]+a*y[j1*ys+i1];
    float l = 1.164384f*((1-b)*top+b*bot-16);
    int c = (j/2)*uvs+(i/2)*2;
    float u = uv[c]-128.f, r = uv[c+1]-128.f;
    float rgb[3] = {l+(hd?1.79274f:1.59603f)*r,
        l-(hd?.21325f:.39176f)*u-(hd?.53291f:.81297f)*r,
        l+(hd?2.11240f:2.01723f)*u};
    for (int k=0;k<3;k++) out[v*pitch+x*channels+k]=(unsigned char)fminf(255.f,fmaxf(0.f,rgb[k]+.5f));
    if(channels==4) out[v*pitch+x*4+3]=255;
}
#define PREVIEW(name,channels) extern "C" __global__ void name(const unsigned char* y, const unsigned char* uv, unsigned char* out, int w,int h,int ys,int uvs,int dw,int dh,int pitch,int hd) { convert_nv12(y,uv,out,w,h,ys,uvs,dw,dh,pitch,hd,channels); }
PREVIEW(preview,3)
PREVIEW(preview_rgba,4)
'''


def enable(shared,strict=False):
    """Load separate, explicitly installed wheels in the preview subprocess only."""
    folder = Path(sys.prefix)/'playback-cuda'
    if not folder.is_dir():
        if strict: raise RuntimeError('Missing playback-cuda packages.')
        return None
    sys.path.insert(0,str(folder))
    try:
        import av
        if av.__version__!='19.1.0' or 'cuda' not in av.codec.hwaccel.hwdevices_available():
            raise RuntimeError('The playback worker needs PyAV 19.1.0 with CUDA support.')
        import cupy as cp
        return Mapped(shared,cp)
    except Exception:
        if strict: raise
        return None


class Mapped:
    def __init__(self,shared,cp):
        self.cp = cp
        self.kernel = cp.RawKernel(KERNEL,'preview')
        self.kernel.compile()
        self.size = shared.size()
        self.host = ctypes.addressof(ctypes.c_ubyte.from_buffer(shared.data()))
        rt = cp.cuda.runtime
        rt.hostRegister(self.host,self.size,2)  # cudaHostRegisterMapped
        try:
            self.address = rt.pointerGetAttributes(self.host).devicePointer
            if not self.address: raise RuntimeError('CUDA host mapping unavailable.')
        except Exception:
            self.close()
            raise

    def close(self):
        if self.host:
            self.cp.cuda.runtime.hostUnregister(self.host)
            self.host = None

    def write(self,frame,offset,limit,dw,dh):
        cp = self.cp
        w,h = frame.width,frame.height
        pitch = (dw*3+3)&~3
        if not 0<=offset<offset+pitch*dh<=limit<=self.size:
            raise ValueError('Invalid output range.')
        y,uv = planes(cp,frame)
        memory = cp.cuda.UnownedMemory(self.address+offset,pitch*dh,self,device_id=y.device.id)
        out = cp.ndarray((dh,pitch),dtype=cp.uint8,memptr=cp.cuda.MemoryPointer(memory,0))
        run(cp,self.kernel,frame,y,uv,out,dw,dh,pitch)
        return pitch


def planes(cp,frame):
    w,h = frame.width,frame.height
    if (frame.format.name!='cuda' or frame.sw_format.name!='nv12' or
            frame.rotation or w%2 or h%2 or frame.interlaced_frame or
            int(frame.color_range)!=1 or int(frame.colorspace) not in (1,5,6) or
            int(frame.color_trc) in (16,18)):
        raise ValueError('Use standard video conversion.')
    y,uv = [cp.from_dlpack(p) for p in frame.planes]
    for plane,shape in ((y,(h,w)),(uv,(h//2,w//2,2))):
        if (plane.shape!=shape or plane.dtype!=cp.uint8 or
                plane.device.id!=cp.cuda.runtime.getDevice() or
                plane.strides[1:] not in ((1,),(2,1)) or
                not w<=plane.strides[0]<=2147483647//h):
            raise ValueError('Unsupported NV12 layout.')
    return y,uv


def run(cp,kernel,frame,y,uv,out,dw,dh,pitch):
    w,h = frame.width,frame.height
    args = (w,h,y.strides[0],uv.strides[0],dw,dh,pitch,int(frame.colorspace)==1)
    kernel(((dw+15)//16,(dh+15)//16),(16,16),(y,uv,out,*(cp.int32(v) for v in args)))
    cp.cuda.get_current_stream().synchronize()
