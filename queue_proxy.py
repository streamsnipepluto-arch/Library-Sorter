"""Run one queued proxy in an isolated decoder. The owner acknowledges checkpoints."""
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))


def child():
    import edit_proxies as px
    from workload_queue import resolve,folder as identity
    request = json.loads(sys.stdin.buffer.readline())
    folder = request['folder']
    dest = resolve(folder)

    def report(phase,value):
        print(json.dumps(dict(progress=f'{phase} {value:.0%}',phase=phase,value=value)),flush=True)
        if sys.stdin.buffer.readline()!=b'next\n': raise px.Cancelled()
        if identity(dest)!=folder: raise ValueError('Destination changed during encoding.')

    status,link = px.generate(request['item'],dest,request['limit'],report,
                              directory=Path(request['directory']))
    if not px.resolve(request['item'],link): raise ValueError('Could not verify the proxy receipt.')
    print(json.dumps(dict(result=status)),flush=True)


def render(directory,folder,item,limit,progress,cancel):
    from duplicates import checkpoint
    python = Path(sys.executable)
    if python.name.lower()=='pythonw.exe': python = python.with_name('python.exe')
    with subprocess.Popen([str(python),'-I','-B',str(Path(__file__).resolve())],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        messages = queue.Queue()
        def reader():
            try:
                for line in proc.stdout: messages.put(json.loads(line))
            finally:
                messages.put(None)
        thread = threading.Thread(target=reader,daemon=True)
        thread.start()
        try:
            proc.stdin.write(json.dumps(dict(folder=folder,item=item,limit=limit,
                                              directory=str(directory))).encode()+b'\n')
            proc.stdin.flush()
            deadline = time.monotonic()+90
            while True:
                try: msg = messages.get(timeout=.25)
                except queue.Empty:
                    if cancel.stop.is_set(): checkpoint(cancel)
                    if time.monotonic()>deadline: raise ValueError('Proxy worker timed out.')
                    continue
                if not msg: raise ValueError('Proxy worker stopped. Check media tools and storage.')
                if 'error' in msg: raise ValueError(msg['error'])
                if 'result' in msg: return msg['result']
                progress(msg['progress'])
                meter = getattr(progress,'work',None)
                if meter: meter.sample(msg['phase'],msg['value'])
                checkpoint(cancel)
                proc.stdin.write(b'next\n')
                proc.stdin.flush()
                deadline = time.monotonic()+90
        finally:
            proc.stdin.close()
            try: proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            thread.join(timeout=1)


if __name__=='__main__':
    try: child()
    except Exception as exc: print(json.dumps(dict(error=str(exc) or type(exc).__name__)),flush=True)
