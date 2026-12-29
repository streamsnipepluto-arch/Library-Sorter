"""Production timeline. A placement is the start of a recording in group time."""
from contextlib import ExitStack
from itertools import combinations
import json
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

LIMIT = 8


def groups(count,edges):
    """Join strongest matches first. Keep disconnected clocks independent."""
    sets = [{i:0} for i in range(count)]
    for score,a,b,offset in sorted(edges,reverse=True):
        left = next(g for g in sets if a in g)
        right = next(g for g in sets if b in g)
        if left is right: continue
        delta = left[a]-offset-right[b]
        left.update({i:value+delta for i,value in right.items()})
        sets.remove(right)
    result = []
    for group in sorted(sets,key=min):
        anchor = group[min(group)]
        result.append([[i,group[i]-anchor] for i in sorted(group)])
    return result


def bounds(rows,durations):
    return min(start for i,start in rows),max(start+durations[i] for i,start in rows)


def analyze(items,progress):
    from audio_sync import signal,estimate
    from footage_worker import Reader
    import numpy as np
    if not 2<=len(items)<=LIMIT: raise ValueError('Choose two to eight tracks.')
    edges,signals,waves = [],[],[]
    with ExitStack() as stack:
        readers = [Reader(item,stack) for item in items]
        for i,r in enumerate(readers):
            progress(f'Reading audio · {i+1} / {len(items)}')
            try:
                x = signal(r,round(r.duration*1000))
                if not len(x): raise ValueError()
            except Exception:
                r.verify()
                signals.append(None)
                waves.append([])
                continue
            signals.append(x)
            step = max(1,(len(x)+799)//800)
            peaks = np.maximum.reduceat(abs(x),np.arange(0,len(x),step))
            waves.append((100*peaks/max(1,peaks.max())).astype(int).tolist())
        pairs = list(combinations(range(len(items)),2))
        for k,(i,j) in enumerate(pairs,1):
            if signals[i] is None or signals[j] is None: continue
            progress(f'Comparing recordings · {k} / {len(pairs)}')
            try: result = estimate(signals[i],signals[j])
            except ValueError: continue
            edges.append((result['score'],i,j,result['offset']))
        for r in readers: r.verify()
    return dict(groups=groups(len(items),edges),waves=waves)


if __name__=='__main__':
    def emit(**data): print(json.dumps(data),flush=True)
    try:
        emit(**analyze(json.loads(sys.stdin.buffer.readline()),lambda text:emit(progress=text)))
    except Exception as exc:
        emit(error=str(exc) if type(exc)==ValueError else 'Cannot match recordings. Check media tools and sources.')
