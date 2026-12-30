"""Advisory angle choices for short, aligned recording windows."""
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
import base64
from io import BytesIO
import json
from pathlib import Path
from statistics import median
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import camera_clock
import duplicates

PAGE = 12


@dataclass(frozen=True)
class Window:
    start: int
    end: int
    clips: tuple


def windows(data,*,include_all=False):
    """Coverage rows can hide back-to-back file changes on one camera."""
    changes = defaultdict(list)
    for c in data.clips:
        if c.end>c.start:
            changes[c.start].append((True,c))
            changes[c.end].append((False,c))
    active = set()
    times = sorted(changes)
    for a,b in zip(times,times[1:]):
        for add,c in changes[a]:
            if add: active.add(c)
            else: active.remove(c)
        overlap = len({c.track for c in active})>=2
        if not include_all and not overlap: continue
        clips = tuple(sorted(active,key=lambda c:(c.track,str(c.path))))
        count = (b-a+9999)//10000 if overlap else 1
        for i in range(count):
            yield Window(a+(b-a)*i//count,a+(b-a)*(i+1)//count,clips)


def limit(x): return max(0,min(100,round(x)))


def picture(frames):
    from PIL import ImageFilter,ImageStat,ImageChops
    from video_analysis import Sample
    samples = [Sample(pic,i) for i,pic in enumerate(frames)]
    sharp,light = [],[]
    for s in samples:
        gray = s.pic.convert('L').resize((240,135))
        high = ImageChops.difference(gray,gray.filter(ImageFilter.GaussianBlur(1.3)))
        sharp.append(limit(ImageStat.Stat(high).rms[0]*6))
        light.append(limit(100-125*(s.white+s.black)-max(0,abs(s.level-125)-48)*1.1))
    motion = [s.motion(t) for s,t in zip(samples,samples[1:])]
    return round(median(sharp)),round(median(light)),limit(100-2.5*median(motion))


def sound(reader,start,end):
    import audio_review
    if not reader.audio: return None
    stream = reader.audio[0]
    channels = len(stream.layout.channels)
    if not 1<=channels<=8: return None
    rate = min(48000,stream.rate)
    chunks = audio_review.pcm(reader,start,end,rate,stream.layout.name)
    stats = audio_review.measure(chunks,rate,channels,end-start,lambda _:None)
    return limit(100-100*stats['high_ms']/(end-start)-max(0,-36-stats['rms'])*4)


def sample(reader,start,end):
    from PIL import Image
    length = min(1000,end-start)
    if length<500: raise ValueError('Under half a second')
    begin = (start+end-length)//2
    frames = []
    for i in range(5):
        at = (begin+length*(i+.5)/5)/1000
        shot = reader.render(at,360)
        if abs(shot['at']-at)>.25 or shot['at']>=end/1000:
            raise ValueError('Frame time unavailable')
        frames.append(Image.open(BytesIO(base64.b64decode(shot['jpeg']))).convert('RGB'))
        if i==2: preview = shot['jpeg']
    detail,exposure,steady = picture(frames)
    try: audio = sound(reader,begin,begin+length)
    except Exception: audio = None
    reader.verify()
    return dict(detail=detail,exposure=exposure,steady=steady,audio=audio,preview=preview)


def decode(request):
    from footage_worker import Reader
    rows = []
    for job in request:
        try:
            with ExitStack() as stack:
                reader = Reader(job['item'],stack)
                rows.append(sample(reader,job['start'],job['end']))
        except Exception as exc:
            rows.append(dict(error=str(exc) if type(exc)==ValueError else 'Cannot decode recording'))
    return rows


def rank(rows):
    """Use identical weights across candidates. Abstain on partial or weak evidence."""
    valid = [r for r in rows if 'error' not in r]
    audio = all(r['audio'] is not None for r in valid)
    for r in valid:
        visual = .40*r['detail']+.35*r['exposure']+.25*r['steady']
        r['score'] = round(.9*visual+.1*r['audio'] if audio else visual,1)
    order = sorted(range(len(rows)),key=lambda i:rows[i].get('score',-1),reverse=True)
    if len(valid)!=len(rows) or len(valid)<2: return None,'Incomplete comparison'
    best,second = (rows[i]['score'] for i in order[:2])
    if best<55: return None,'Low scores'
    if best-second<5: return None,'Close scores'
    return order[0],f'Lead of {best-second:.1f} points'


@dataclass
class Review:
    window: Window
    rows: list
    suggested: int | None
    reason: str
    override: int | None = None

    @property
    def choice(self): return self.override if self.override is not None else self.suggested


def analyze(bundle,batch,progress,cancel,preview_starts=None):
    sources = {c.path:(g,c) for g in bundle.groups for c in g.clips}
    results = []
    for n,window in enumerate(batch,1):
        duplicates.checkpoint(cancel)
        progress(f'Comparing angles · {n} / {len(batch)}')
        rows,jobs,indices = [],[],[]
        for i,clip in enumerate(window.clips):
            duplicates.checkpoint(cancel)
            rows.append(dict(error='Unavailable'))
            if window.end-window.start<500:
                rows[i] = dict(error='Under half a second')
                continue
            try: item = camera_clock.item(*sources[clip.path])
            except (OSError,ValueError):
                rows[i] = dict(error='Source changed or disconnected')
                continue
            indices.append(i)
            jobs.append(dict(item=item,start=window.start-clip.start,end=window.end-clip.start))
        if jobs:
            try:
                reply = camera_clock.run_decoder('camera_angles.py',jobs,cancel)
                for i,row in zip(indices,reply): rows[i] = row
            except (OSError,ValueError):
                for i in indices: rows[i] = dict(error='Decoder unavailable or timed out')
        if preview_starts is not None and window.start not in preview_starts:
            for row in rows: row.pop('preview',None)
        results.append(Review(window,rows,*rank(rows)))
    duplicates.checkpoint(cancel)
    return results


def export(path,reviews,names,basis):
    records = []
    for r in reviews:
        w = r.window
        chosen = w.clips[r.choice] if r.choice is not None else None
        records.append(dict(start_ms=w.start,end_ms=w.end,reason=r.reason,
            decision='manual' if r.override is not None else 'suggested' if chosen else 'review',
            camera=names[chosen.track] if chosen else None,path=str(chosen.path) if chosen else None,
            source_in_ms=w.start-chosen.start if chosen else None,
            source_out_ms=w.end-chosen.start if chosen else None,
            candidates=[dict(camera=names[c.track],path=str(c.path),
                             metrics={k:v for k,v in row.items() if k!='preview'})
                        for c,row in zip(w.clips,r.rows)]))
    report = dict(basis=basis,origin='1970-01-01 00:00:00',scope='Analyzed overlaps only',windows=records)
    with Path(path).open('x',encoding='utf8') as f: json.dump(report,f,indent=2,allow_nan=False)


if __name__=='__main__':
    print(json.dumps(decode(json.loads(sys.stdin.buffer.readline())),allow_nan=False))
