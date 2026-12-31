"""Assemble calibrated camera windows without modifying sources or angle picks."""
from contextlib import ExitStack
from dataclasses import dataclass,replace
from fractions import Fraction
import json
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import camera_angles
import camera_clock
import duplicates
import nle_export as nle
import sorter


@dataclass(frozen=True)
class Part:
    start: int
    end: int
    clip: object
    reason: str


def assemble(windows,reviews,edits,minimum=3000):
    parts = []
    previous = None
    since = 0
    for w in windows:
        review = reviews.get(w.start)
        if review and review.window!=w: raise ValueError('Footage changed. Compare angles again.')
        if w.start in edits:
            clip = edits[w.start]
            if clip is not None and clip not in w.clips:
                raise ValueError('The chosen recording does not cover this window.')
            reason = 'Manual' if clip else 'Manual gap'
        elif not w.clips:
            clip,reason = None,'Gap'
        elif len(w.clips)==1:
            clip,reason = w.clips[0],'Single'
        elif not review or review.choice is None:
            clip,reason = None,'Review'
        else:
            clip = w.clips[review.choice]
            reason = 'Angle override' if review.override is not None else 'Suggested'
            if review.override is None and previous in w.clips and previous!=clip:
                old = review.rows[w.clips.index(previous)]
                lead = review.rows[review.choice]['score']-old['score']
                if w.start-since<minimum or clip.end-w.start<minimum or lead<8:
                    clip,reason = previous,'Continuity'
        if previous!=clip: since = w.start
        previous = clip
        parts.append(Part(w.start,w.end,clip,reason))
    return parts


def shots(parts):
    """Merge continuous source ranges only. Preserve every hole on the timeline."""
    out = []
    for p in parts:
        if out and p.clip and out[-1].clip==p.clip and out[-1].end==p.start:
            out[-1] = replace(out[-1],end=p.end)
        else: out.append(p)
    return out


def inspect(items):
    from footage_worker import Reader
    results = []
    for item in items:
        with ExitStack() as stack:
            reader = Reader(item,stack)
            info = reader.description()
            reader.verify()
            results.append([info,round(reader.duration*1000)])
    return results


def prepare(bundle,parts,rate,suffix,progress,cancel,*,keep_cuts=False):
    if any(p.reason=='Review' for p in parts):
        raise ValueError('Resolve each Review window or mark it as a gap.')
    cuts = [p for p in (parts if keep_cuts else shots(parts)) if p.clip]
    if not cuts: raise ValueError('Choose at least one recording.')
    sources = {c.path:(g,c) for g in bundle.groups for c in g.clips}
    paths = list(dict.fromkeys(p.clip.path for p in cuts))
    info = {}
    for i in range(0,len(paths),8):
        duplicates.checkpoint(cancel)
        batch = paths[i:i+8]
        progress(f'Checking recordings · {i+len(batch)} / {len(paths)}')
        items = [camera_clock.item(*sources[path]) for path in batch]
        result = camera_clock.run_decoder('rough_cut.py',items,cancel)
        if isinstance(result,dict): raise ValueError(result['error'])
        info.update(zip(batch,result))
    origin = parts[0].start
    clips = []
    for p in cuts:
        c = p.clip
        desc,duration = info[c.path]
        native = Fraction(desc['rate'] or '0')
        if not 0<native<=1000 or desc['streams']>1 or desc.get('skipped_audio'):
            raise ValueError('Check frame rate and audio stream layout for '+c.path.name)
        start = nle.frames(p.start-origin,rate)
        end = nle.frames(p.end-origin,rate)
        first = nle.frames(p.start-c.start,native)
        last = nle.frames(p.end-c.start,native)
        available = nle.frames(duration,native)
        if end<=start or last<=first or last>available or first<0:
            raise ValueError('Shot is shorter than a frame or outside the source. Review '+c.path.name)
        clips.append(nle.Clip(c.path,bundle.groups[c.track].camera+' · '+c.path.name,
                              start,end-start,available,native,desc,[],source_in=first,source_out=last))
    duplicates.checkpoint(cancel)
    for path in paths: camera_clock.item(*sources[path])
    return nle.render(clips,bundle.title+' - Rough cut',rate,suffix,
                      sequence_length=nle.frames(parts[-1].end-origin,rate))


def write(path,data):
    sorter.ensure(path.parent)
    with path.open('xb') as f: f.write(data)


if __name__=='__main__':
    try: result = inspect(json.loads(sys.stdin.buffer.readline()))
    except Exception: result = dict(error='Cannot read selected recording. Refresh the sources and check media tools.')
    print(json.dumps(result,allow_nan=False))
