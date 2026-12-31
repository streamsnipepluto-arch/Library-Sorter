"""Plan unique vertical renders and publish them with a local delivery receipt."""
import csv
import json
from dataclasses import dataclass
from pathlib import Path
import re
import tempfile

import cut_speech
import dynamic_captions as captions
import short_render
import subject_track

TARGETS = ('YouTube Shorts','Instagram Reels','TikTok')
MODES = (short_render.FIT,short_render.CROP,subject_track.TRACK)


@dataclass(frozen=True)
class Job:
    number: int
    lines: tuple
    targets: tuple
    framing: str
    style: str
    position: str
    stem: str


def plan(selections,profiles):
    groups = {}
    for target,mode,style,position in profiles:
        if (target not in TARGETS or mode not in MODES or style not in captions.STYLES
                or position not in captions.POSITIONS):
            raise ValueError('Unknown export setting.')
        key = mode,style,position if style!='Off' else ''
        groups.setdefault(key,[]).append(target)
    jobs = []
    seen = set()
    for title,lines in selections:
        lines = tuple(lines)
        if lines in seen: continue
        seen.add(lines)
        slug = re.sub(r'[^\w-]+','-',title)[:40].strip('-_') or 'Short'
        for n,((mode,style,position),targets) in enumerate(groups.items(),1):
            jobs.append(Job(len(seen),lines,tuple(targets),mode,style,position,
                            f'{len(seen):02d}-{slug}-{n:02d}'))
    return jobs


def start(folder):
    import sorter
    sorter.ensure(folder)
    return Path(tempfile.mkdtemp(prefix='Shorts-',dir=folder))


def run(root,jobs,prepare,worker,subtitles=True,notify=lambda *_:None,font='Arial',kit=None,sequences=True,music=None,effects=None):
    """Stop on cancellation or error. Keep a receipt for each completed output."""
    import sorter,brand_kit,short_effects
    effects = short_effects.settings(effects)
    sorter.ensure(root)
    complete = warnings = 0
    previous = None
    with (root/'Deliveries.csv').open('x',encoding='utf-8-sig',newline='') as out:
        receipt = csv.writer(out)
        receipt.writerow(['File','Platforms','Duration ms','Framing','Caption style','Position',
                          'Estimated lines','Subtitle files','Audio peak','Tracking samples to review','Watermark','Corner','Opacity %','Size %','Intro ms','Outro ms','Motion','Music BPM','Music start ms','Music gain dB','Music ducking','Music duration ms','Picture mode','Take','Shots','Transition','Max ms','Transitions applied','Look','Vignette %','Push %','Color grade'])
        out.flush()
        for i,job in enumerate(jobs):
            message = f'{i+1} / {len(jobs)}   ·   {job.stem}'
            notify(i,'Preparing')
            if previous!=job.lines:
                edit,request,evidence = prepare(job.lines)
                import short_music,short_montage
                bed = short_music.plan(music,request['rows'],edit.cues)
                pictures = short_montage.assemble(request['rows'],bed)
                request = dict(request,rows=pictures)
                previous = job.lines
                paths = None
                words,estimated = captions.plan(edit,evidence)
            duration = request['rows'][-1]['end']
            seq = brand_kit.sequence(kit,duration) if sequences else None
            lead,tail = (seq['intro'],seq['outro']) if seq else (0,0)
            track = job.framing==subject_track.TRACK
            if track and paths is None:
                notify(i,'Tracking')
                result = worker(dict(rows=request['rows'],track=True),'Tracking   '+message)
                if not result:
                    notify(i,'Cancelled')
                    break
                paths = result['paths']
            uncertain = sum(pt[3] not in ('Face','Motion') for path in paths for pt in path) if track else 0
            spec = None if job.style=='Off' else dict(words=words,style=job.style,position=job.position,font=font)
            notify(i,'Rendering')
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                staged = Path(tmp)/(job.stem+'.mp4')
                req = dict(request,staged=str(staged),framing=job.framing,captions=spec,
                           paths=paths if track else None)
                mark = brand_kit.watermark(kit,job.style,job.position) if kit else None
                req['watermark'] = mark
                req['sequence'] = seq
                req['music'] = bed
                req['effects'] = effects
                visual = short_effects.Effects(pictures,effects) if effects else None
                style = effects or short_effects.DEFAULT
                result = worker(req,'Rendering   '+message)
                if not result:
                    notify(i,'Cancelled')
                    break
                sidecars = []
                if subtitles:
                    for suffix in ('.srt','.vtt'):
                        path = staged.with_suffix(suffix)
                        cut_speech.export(path,[(a+lead,b+lead,text) for a,b,text in edit.cues])
                        sidecars.append(path)
                for path in sidecars+[staged]:
                    short_render.publish(path,root/path.name)
                peak = result['peaks']
                receipt.writerow([staged.name,' / '.join(job.targets),duration+lead+tail,
                                  job.framing,job.style,job.position,estimated if spec else 0,
                                  ' / '.join(p.name for p in sidecars),'Yes' if peak else 'No',uncertain,
                                  *([mark[k] for k in ('mark','corner','opacity','size')] if mark else ['Off','','','']),
                                  lead,tail,seq['motion'] if seq else 'Off',
                                  round(60000/bed['period'],1) if bed and bed['period'] else '',
                                  bed['offset'] if bed else '',bed['level'] if bed else '',
                                  'Yes' if bed and bed['duck'] else 'No',
                                  min(duration,bed['length']-bed['offset']) if bed else 0,
                                  (bed or {}).get('montage',short_montage.MODES[0]),
                                  'ABC'[bed.get('variant',0)] if bed and bed.get('montage',short_montage.MODES[0])!=short_montage.MODES[0] else '',
                                  len(pictures),style['transition'],style['duration'] if style['transition']!='Cut' else 0,
                                  len(visual.events) if visual else 0,style['look'],style['vignette'],style['push'],
                                  json.dumps(style['grade'],sort_keys=True) if style['grade'] else 'Off'])
                out.flush()
                complete += 1
                review = bool(peak or uncertain or (spec and estimated))
                warnings += int(review)
                notify(i,'Check receipt' if review else 'Done')
    return complete,warnings
