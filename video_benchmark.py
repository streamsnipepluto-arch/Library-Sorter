"""Local decode benchmark. No image or source path is written to the report."""
from contextlib import ExitStack
from itertools import islice
from pathlib import Path
import os
import sys
import tempfile
import time

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))


def sample(item,mode):
    from footage_worker import Reader
    with ExitStack() as stack:
        start = time.perf_counter()
        reader = Reader(item,stack,accelerate=True,preference=mode)
        if reader.mic: raise ValueError('Choose a video.')
        marks = [(f.pts*reader.track.time_base,f.width,f.height,f.rotation)
                 for f in islice(reader.sequence(),180)]
        elapsed = time.perf_counter()-start
        reader.verify()
        failed = ', '.join(reader.fallback)
        label = reader.backend + (' (unavailable: '+failed+')' if failed else '')
        return marks,f'{label} · {len(marks)} frames · {elapsed:.3f} s · {len(marks)/elapsed:.1f} fps'


def compare(item,log):
    reference,cpu = sample(item,'cpu')
    log('CPU baseline · '+cpu)
    measured,result = sample(item,None)
    log('Configured decoder · '+result)
    if reference!=measured:
        raise ValueError('Timing or geometry mismatch. Use CPU mode.')
    log('Frame timestamps, dimensions and rotation match. Includes startup. Disk cache can affect results.')


def main():
    import tkinter as tk
    from tkinter import filedialog
    import berserk_brand as brand
    import edit_proxies
    try:
        import footage_worker
    except ImportError:
        print('Install media tools through Browse footage first.')
        return 2
    root = tk.Tk()
    root.withdraw()
    icon = tk.PhotoImage(file=str(brand.LOGO))
    root.iconphoto(True,icon)
    path = filedialog.askopenfilename(title=brand.TITLE+' / Benchmark one local clip',
                                      filetypes=[('Video','*.mp4 *.mov *.mkv *.m4v')])
    root.destroy()
    if not path: return 0
    reports = Path(os.environ.get('LOCALAPPDATA',tempfile.gettempdir()))/'LibrarySorter'/'Reports'
    reports.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',prefix='decode-',suffix='.txt',
                                     dir=reports,delete=False) as out:
        def log(line):
            print(line)
            print(line,file=out,flush=True)
        print('Report',out.name)
        log(brand.TITLE+' / Video decode')
        try:
            compare(edit_proxies.location(Path(path)),log)
        except Exception as exc:
            log('Benchmark incomplete ('+type(exc).__name__+'). Check media and try CPU mode.')
            return 1
    return 0


if __name__=='__main__': sys.exit(main())
