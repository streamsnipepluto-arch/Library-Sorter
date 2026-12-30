"""Optional PyAV video decode. Device support varies by driver, build and bitstream."""
import os
from pathlib import Path


def candidates(codec, preference=None):
    mode = (preference or os.getenv('LIBRARY_SORTER_DECODE','auto')).strip().lower()
    if mode == 'cpu' or codec not in ('h264','hevc','vp9','av1','mpeg2video'):
        return []
    try:
        from av.codec.hwaccel import hwdevices_available
        available = hwdevices_available()
    except (ImportError, RuntimeError, OSError):
        return []
    choices = []
    for name in ('cuda','d3d11va'):
        if mode not in ('auto',name) or name not in available:
            continue
        if name == 'cuda' and mode == 'auto' and os.name != 'nt' and not Path('/dev/nvidiactl').exists():
            continue
        choices.append(name)
    return choices


def device(name):
    from av.codec.hwaccel import HWAccel
    return HWAccel(name,allow_software_fallback=False)


class DecodeFailure(Exception):
    """Only a failure reading accelerated frames may restart proxy encoding."""
