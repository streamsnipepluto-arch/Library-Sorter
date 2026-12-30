"""Local, reference-relative camera clock measurements from shared sound."""
from bisect import bisect_left
from dataclasses import dataclass
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

import cross_camera as cross
import duplicates
import scan_jobs
import sorter as fs
import transfer_recovery
import volumes

FILE = 'camera-clocks.json'
LIMIT = 86400


def key(a,b,utc):
    return json.dumps([utc,*[[g.watch,g.uid,cross.normalized(g.camera)] for g in (a,b)]])


def load(directory):
    try:
        data = json.loads((directory/FILE).read_text(encoding='utf8'))
    except FileNotFoundError:
        return {}
    if not isinstance(data,dict) or any(type(v)!=int or abs(v)>LIMIT for v in data.values()):
        raise ValueError('Invalid camera clock settings. Check '+FILE)
    return data


def save(directory,profile,seconds,previous):
    with transfer_recovery.exclusive(directory):
        data = load(directory)
        if data.get(profile)!=previous:
            raise ValueError('Camera profile changed. Reopen Incoming shoots.')
        if seconds is None:
            data.pop(profile,None)
        elif type(seconds)==int and abs(seconds)<=LIMIT:
            data[profile] = seconds
        else:
            raise ValueError('Invalid correction.')
        scan_jobs.write(directory,data,FILE)


def basis(a,b):
    left,right = cross.times(a),cross.times(b)
    if not left or not right or cross.normalized(a.camera)==cross.normalized(b.camera):
        raise ValueError('Choose two different dated camera models.')
    return all(off is not None for _,off,_ in left+right)


def item(group,clip):
    uid,rel = volumes.key(clip.path)
    if (uid!=group.uid or fs.folder_id(group.root)!=group.identity or
            not clip.path.is_relative_to(group.root) or fs.stamp(clip.path)!=clip.sig):
        raise ValueError('Source changed. Refresh the watched folder.')
    return dict(uid=uid,rel=rel,signature=json.dumps(clip.sig))


def compare(a,x,b,y,cancel):
    request = dict(reference=item(a,x),item=item(b,y),calibrate=True)
    reply = run_decoder('audio_review.py',request,cancel)
    if 'error' in reply: raise ValueError(reply['error'].replace(' Set B manually.',''))
    return reply['sync']


def run_decoder(script,request,cancel):
    exe = Path(sys.executable)
    if exe.name.lower()=='pythonw.exe': exe = exe.with_name('python.exe')
    payload = json.dumps(request).encode()+b'\n'
    with subprocess.Popen([str(exe),'-I','-B',str(Path(__file__).with_name(script))],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        deadline = time.monotonic()+35
        try:
            while True:
                duplicates.checkpoint(cancel)
                if time.monotonic()>deadline: raise ValueError('Media read timed out.')
                try:
                    output,_ = proc.communicate(payload,timeout=.25)
                    break
                except subprocess.TimeoutExpired:
                    payload = None
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
    if not output: raise ValueError('Media decoder unavailable.')
    return json.loads(output)


@dataclass(frozen=True)
class Result:
    seconds: int | None
    confidence: str
    rows: tuple
    drift: cross.Drift | None = None
    samples: tuple = ()


def fit_drift(samples,utc):
    """Median pairwise slope with conservative coverage and residual gates."""
    if len(samples)<5: return None
    points = sorted(samples)
    start,end = points[0][0],points[-1][0]
    span = end-start
    if span<1800 or len({t for t,_ in points})<5: return None
    if any(t-s>.4*span+.000001 for (s,_),(t,_) in zip(points,points[1:])): return None
    rate = median((b-a)/(t-s) for i,(s,a) in enumerate(points)
                  for t,b in points[i+1:] if t-s>=span*.2)
    change = abs(rate)*span
    if change<.5 or abs(rate)>.001: return None
    initial = median(v-rate*(t-start) for t,v in points)
    error = max(abs(v-initial-rate*(t-start)) for t,v in points)
    if error>min(.2,change*.15) or max(abs(initial),abs(initial+rate*span))>LIMIT:
        return None
    return cross.Drift(start,end,initial,rate,error,len(points),utc)


def calibrate(a,b,progress=None,cancel=None):
    utc = basis(a,b)
    def ordered(group):
        return sorted(((t-off if utc else t,clip)
                       for (t,off,_),clip in zip(cross.times(group),group.clips)),key=lambda p:p[0])
    left,right = ordered(a),ordered(b)
    starts = [t for t,_ in right]
    samples = []
    used,seen,values,rows = set(),set(),[],[]
    # Sample across the session. A first match predicts which clips to try next.
    count = min(8,len(left))
    order = [0] if count==1 else [0,count-1]
    while len(order)<count:
        remaining = (i for i in range(count) if i not in order)
        order.append(max(remaining,key=lambda i:min(abs(i-j) for j in order)))
    for index in order:
        fraction = index/max(1,count-1)
        duplicates.checkpoint(cancel)
        t,x = left[round(fraction*(len(left)-1))]
        if x.sig[:2] in used: continue
        expected = t-(median(values) if values else 0)
        pos = bisect_left(starts,expected)
        indices = sorted([j for j in (pos-1,pos) if 0<=j<len(right)],key=lambda j:abs(starts[j]-expected))
        ordinal = round(fraction*(len(right)-1))
        indices.insert(1,ordinal)
        for j in indices:
            u,y = right[j]
            pair = x.sig[:2],y.sig[:2]
            if len(rows)>=8 or pair in seen or pair[1] in used or abs(t-u)>LIMIT+60: continue
            seen.add(pair)
            if progress: progress(f'Audio pair {len(rows)+1} of up to 8 · {x.path.name} / {y.path.name}')
            try:
                sync = compare(a,x,b,y,cancel)
                score,lag,span = sync['score'],sync['offset'],sync['overlap']
                if not (.55<=score<=1 and abs(lag)<=60000 and 2<=span<=120):
                    raise ValueError('Insufficient audio evidence')
                # At the same sound, lag = elapsed B minus elapsed A.
                correction = t-u-lag/1000
                if abs(correction)>LIMIT: raise ValueError('Outside ±24 hours')
            except (ValueError,OSError) as exc:
                rows.append((x.path.name,y.path.name,'—','—','—',str(exc)))
                continue
            rows.append((x.path.name,y.path.name,f'{span:g} s',f'{score:.3f}',f'{lag:+} ms',f'{correction:+.3f} s'))
            used.update(pair)
            samples.append((u,correction))
            values.append(correction)
            break
    duplicates.checkpoint(cancel)
    if not values: return Result(None,'No reliable match',tuple(rows))
    drift = fit_drift(samples,utc)
    if drift:
        return Result(None,'High',tuple(rows),drift,tuple(sorted(samples)))
    spread = max(values)-min(values)
    if spread>1 or (len(values)>=5 and spread>=.5):
        return Result(None,'Conflicting measurements',tuple(rows))
    return Result(round(median(values)),'High' if len(values)>1 else 'Medium',tuple(rows))
