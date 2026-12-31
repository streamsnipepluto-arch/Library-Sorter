"""Rehearse a real shoot on disposable copies. Only the local report survives."""
from contextlib import ExitStack
from datetime import datetime
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from xml.etree import ElementTree as ET

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import camera_import as camera
import edit_proxies as px
import media_metadata
import multicam
import nle_export
import production_archive as archive
import production_backups as backups
import production_dashboard as dashboard
import production_projects as projects
import production_recovery as recovery
import production_templates
import sorter as fs
import volumes


def check(condition,message):
    if not condition: raise ValueError(message)


def run(paths,root,log):
    from footage_worker import Reader
    check(2<=len(paths)<=multicam.LIMIT,'Choose two to eight clips.')
    check(len(set(paths))==len(paths),'Choose distinct files.')
    check(all(p.suffix.lower() in ('.mov','.mp4') for p in paths),'Use MOV or MP4 files.')
    stamps = [fs.existing_signature(p) for p in paths]
    size = sum(s[2] for s in stamps)
    check(shutil.disk_usage(root).free>size*4+2*1024**3,'Insufficient workspace. Try shorter clips.')
    card,studio,db,cache,vault,restore,edits = [root/name for name in
            ('Input','Studio','Reports','ProxiesRoot','Vault','Restore','Edits')]
    for folder in (card,studio,db,cache,vault,restore,edits): folder.mkdir()
    log(f'{len(paths)} clips · {size:,} source bytes')
    expected = {}
    for n,(path,stamp) in enumerate(zip(paths,stamps),1):
        dest = card/f'Clip{n:02}{path.suffix.lower()}'
        check(fs.existing_signature(path)==stamp,'Source changed before staging.')
        _,digest = archive.transfer(path,stamp,dest,None)
        expected[dest] = bytes.fromhex(digest)
        check(fs.digest(dest)==expected[dest],'Input copy mismatch.')
    source = camera.Source(card,volumes.key(card)[0],'Camera')
    request = camera.Request((source,),(studio,),'Pilot',production_templates.DEFAULT)
    plan = camera.prepare(db,request,quiet)
    check(len(plan.copies)==len(paths),'Some clips were excluded during ingest.')
    camera.execute(db,plan,quiet)
    repeat = camera.prepare(db,request,quiet)
    check(not repeat.copies and len(repeat.matches)==len(paths),'Repeat import did not reuse every clip.')
    copies = sorted(plan.copies,key=lambda f:f.src.name)
    check(all(fs.digest(f.dst)==expected[f.src] for f in copies),'Import digest mismatch.')
    items = [px.location(f.dst) for f in copies]
    log('Import verified · repeat import produced zero copies')
    descriptions,durations,links = [],[],[]
    for n,(f,item) in enumerate(zip(copies,items),1):
        with ExitStack() as stack:
            r = Reader(item,stack)
            info = r.description()
            duration = round(1000*r.duration)
            check(duration>0,'Unknown duration.')
            descriptions.append(info)
            durations.append(duration)
            check(r.render(0,320)['jpeg'] and r.render(r.duration/2,320)['jpeg'],'Frame preview failed.')
            capture = media_metadata.extract(f.dst,f.sig[2])
            log(f"Clip {n} · {r.track.name} {info['width']}×{info['height']} · {duration} ms · "
                f"{info['channels']} channels · unsupported tracks {info['skipped_audio']} · date {capture.status}")
        last = [None]
        def update(phase,value):
            pct = int(value*4)*25
            if last[0]!=(phase,pct):
                log(f'Clip {n} · {phase} {pct}%')
                last[0] = phase,pct
        status,link = px.generate(item,cache,960,progress=update,directory=db)
        check(status=='Created' and px.resolve(item,link),'Proxy generation failed.')
        check(px.generate(item,cache,960,directory=db)==('Reused',link),'Proxy reuse failed.')
        links.append(link)
        receipt = json.loads((px.resolve(item,link).parent/'receipt.json').read_text(encoding='utf8'))
        log(f"Proxy {n} verified and reused · {receipt['frames']} frames · {receipt['samples']} samples")
    sync = multicam.analyze(items,quiet)
    log(f"Audio analysis · {sum(bool(w) for w in sync['waves'])} waveforms · groups {len(sync['groups'])}")
    check(all(bool(w)==bool(info['streams']) for w,info in zip(sync['waves'],descriptions)),
          'A readable audio track did not produce a waveform.')
    log('Review proposed timing manually. Separate takes may have no overlap.')
    state = dict(version=1,items=items,labels=[f'Clip {i+1}' for i in range(len(items))],
                 favorites=[[] for _ in items],durations=durations,proxies=links,group=0,track=0,pos=0,**sync)
    rev = projects.save(db,'Pilot',state)
    _,tracks = recovery.scan(db,rev)
    check(all(t.digest and t.status=='Baseline recorded' for t in tracks),'Missing recording fingerprint.')
    row = dashboard.snapshot(db)[0]
    check(not row.blocked and not row.unavailable,'Unexpected production link issue.')
    for i,group in enumerate(sync['groups']):
        for ext in ('.xml','.fcpxml'):
            path = edits/f'Group{i+1}{ext}'
            nle_export.write(path,dict(state,group=i),descriptions,'Pilot',Fraction(30000,1001))
            tree = ET.parse(path)
            originals = {copies[j].dst.as_uri() for j,_ in group}
            if ext=='.xml':
                check({node.text for node in tree.findall('.//pathurl')}==originals,'XML source links differ.')
            else:
                check({node.get('src') for node in tree.findall(".//media-rep[@kind='original-media']")}==originals,
                      'FCPXML source links differ.')
                check(len(tree.findall(".//media-rep[@kind='proxy-media']"))==len(group),'Missing FCPXML proxies.')
    log('Both XML formats parsed and source references checked for every group')
    args = db,rev,(edits,),vault
    package = backups.create(*args,archive.plan(*args),quiet,None)
    meta = archive.verify(package)
    studio.rename(root/'Disconnected')
    cache.rename(root/'Detached')
    check(len(projects.unavailable(state))==len(items),'Original paths still online.')
    dest,new = archive.restore(db,package,restore,meta)
    saved = projects.load(db,new)
    check(saved['groups']==state['groups'] and not projects.unavailable(saved),'Restored links or timing changed.')
    restored = []
    for (item,f) in zip(saved['items'],copies):
        path = volumes.resolve(item['uid'],item['rel'],volumes.online())
        restored.append(path)
        check(path.is_relative_to(dest) and fs.digest(path)==expected[f.src],'Restored media differs.')
        with ExitStack() as stack:
            check(Reader(item,stack).render(0,320)['jpeg'],'Restore preview failed.')
    from delivery_audit import rehearse
    log('Testing a layered edit from restored media')
    rehearse(root,restored,durations,[bool(info['streams']) for info in descriptions],log)
    check(all(fs.existing_signature(p)==sig and fs.digest(p)==digest
              for p,sig,digest in zip(paths,stamps,expected.values())),'Source changed during rehearsal.')
    log('Archive verified · all restored clips reopened · source and restored SHA-256 hashes matched')


def quiet(msg):
    pass


def main():
    from importlib.util import find_spec
    import tkinter as tk
    from tkinter import filedialog,messagebox
    import berserk_brand as brand
    if any(find_spec(name) is None for name in ('av','PIL','pillow_heif','numpy')):
        print('Install media tools via Browse footage and NumPy via Group by audio first.')
        return 2
    window = tk.Tk()
    window.withdraw()
    badge = tk.PhotoImage(file=str(brand.LOGO))
    window.iconphoto(True,badge)
    try:
        chosen = filedialog.askopenfilenames(parent=window,title='Berserk Studios / Select 2–8 local test clips',
                                            filetypes=[('Camera clips','*.mov *.mp4')])
        if not chosen: return 0
        if not 2<=len(chosen)<=multicam.LIMIT:
            print('Select two to eight clips.')
            return 2
        if not messagebox.askokcancel('Berserk Studios / Production pilot',
                'Use trusted local footage. This rehearsal creates temporary copies, proxies, XML, a layered MP4 and an archive '
                'under your user profile. Only the local test report is kept. Large clips can take a long time. '
                'Keep the source drive connected. Continue?',parent=window):
            return 0
    finally:
        window.destroy()
    reports = Path(os.environ['LOCALAPPDATA'])/'LibrarySorter'/'Reports'
    reports.mkdir(exist_ok=True,parents=True)
    code = 1
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',prefix='production-pilot-',suffix='.txt',
                                     dir=reports,delete=False) as report:
        print('Report',report.name)
        def log(message):
            print(message.encode('ascii','replace').decode())
            print(message,file=report,flush=True)
        log(brand.TITLE+' · '+datetime.now().isoformat(timespec='seconds'))
        log('Disposable rehearsal. No physical redundancy, color accuracy or editor playback certification.')
        start = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix='StudioPilot-',dir=Path.home()) as folder:
                run([Path(name) for name in chosen],Path(folder),log)
            log('PASSED')
            code = 0
        except KeyboardInterrupt:
            log('CANCELLED')
        except Exception as exc:
            log(f'FAILED · {type(exc).__name__} · {exc}')
        log(f'Elapsed {time.monotonic()-start:.1f} seconds')
    try: os.startfile(report.name)
    except OSError: print('Open the local report shown above.')
    return code


if __name__=='__main__':
    sys.exit(main())
