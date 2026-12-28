"""Weekly organization policy. Prepare a batch without modifying source files."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import re

import creative
import duplicates
import receipts
import volumes

WEEKLY='Weekly'
EVENT='Event'
REVIEW='Review'
MODES=(WEEKLY,EVENT,REVIEW)
EVENT_ROOT='05_Media/10_Original Imports/Camera'
TYPES={'05_Media/01_Photography':'Photos','05_Media/02_Videography':'Video',
       '05_Media/05_Audio':'Audio'}


def load(directory):
    with closing(receipts.connect(directory)) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS pipelines(
            uid TEXT, rel TEXT, mode TEXT, PRIMARY KEY(uid,rel))''')
        return {(uid,Path(rel)):mode if mode in MODES else REVIEW
                for uid,rel,mode in db.execute('SELECT uid,rel,mode FROM pipelines')}


def save(directory,choices,mode):
    if mode not in MODES:
        raise ValueError('Unknown pipeline')
    load(directory)
    with closing(receipts.connect(directory)) as db,db:
        db.executemany('INSERT OR REPLACE INTO pipelines VALUES(?,?,?)',
                       [(uid,str(Path(rel)),mode) for uid,rel in choices])


def event_folder(src,top):
    """Generate only paths derivable from an actual source under the event."""
    media=creative.MEDIA.get(src.suffix.lower()[1:])
    if media not in TYPES or not top.name or not src.is_relative_to(top):
        return ''
    parts=(top.name,TYPES[media],*src.parent.relative_to(top).parts)
    for part in parts:
        if (not part or part.startswith('.') or part.endswith((' ','.'))
                or re.search(r'[<>:"/\\|?*\x00-\x1f]',part)
                or re.fullmatch(r'(?:CON|AUX|NUL|PRN|COM[1-9¹²³]|LPT[1-9¹²³])',
                                part.split('.')[0].rstrip(),re.I)):
            return ''
    return '/'.join((EVENT_ROOT,*parts))


def valid_event(row):
    return (row.event is not None and bool(row.folder)
            and row.folder==event_folder(row.src,row.event))


def sources(paths,mounts,settings):
    # The closest configured source wins regardless of traversal order.
    return {(uid,volumes.resolve(uid,rel,mounts)):settings.get((uid,Path(rel)),WEEKLY)
            for uid,rel in paths if uid in mounts}


def route(row,configured,fs):
    row.checked=False
    for top in row.src.parents:
        mode=configured.get((row.volume,top))
        if mode is not None:
            break
    else:
        mode=REVIEW
    row.pipeline=mode
    if mode==REVIEW:
        row.folder=''
        row.reason='Review pipeline · assign a destination manually'
    elif not row.sig[2] or not row.folder:
        return
    elif fs.classify(str(row.src.with_suffix('')))[1].startswith('Sensitive document'):
        row.folder=''
        row.reason='Sensitive filename or folder · review manually'
    elif not row.rule_match and mode==EVENT:
        row.event=top
        row.folder=event_folder(row.src,top)
        row.reason='Event · '+top.name if row.folder else 'Event · review non-camera file or unsafe path'
    elif row.folder not in fs.DIRS:
        row.folder=''
        row.reason='Unknown destination · review manually'


def hold(row,label,reason):
    row.hold=label
    row.checked=False
    row.reason=reason


def check_target(row,fs,cancel):
    # Check existing ancestors before probing the destination. Never create folders here.
    path=row.root
    for name in ('',*Path(row.folder).parts):
        path=path/name
        try:
            fs.ensure(path)
        except FileNotFoundError:
            return
    try:
        row.dst.lstat()
    except FileNotFoundError:
        return
    sig=fs.stamp(row.dst)
    same=sig[2]==row.sig[2] and fs.digest(row.src,cancel)==fs.digest(row.dst,cancel)
    if fs.stamp(row.src)!=row.sig or fs.stamp(row.dst)!=sig:
        raise ValueError('File changed during destination check')
    if same:
        hold(row,'Duplicate','Identical file at destination')
    else:
        hold(row,'Conflict','Destination name already in use')


def prepare(rows,configured,directory,mounts,fs,notes,progress=lambda _:None,cancel=None):
    """Respect rule decisions and compare live SHA-256 groups before selecting files."""
    for row in rows:
        duplicates.checkpoint(cancel)
        route(row,configured,fs)
    ready={r.src:r for r in rows if r.status=='Ready'}
    if not ready:
        return
    offline=set()
    progress('Checking prior transfers and matching file sizes…')
    files=duplicates.candidates(ready.values(),directory,mounts,fs.existing_signature,notes,offline,cancel)
    for uid in sorted(offline):
        notes.append(f'Offline archive {uid[-8:]} · duplicate coverage incomplete')
    failed=set()
    groups=duplicates.compare(files,fs.existing_signature,lambda p:fs.digest(p,cancel),notes,progress,cancel,
                              failed=failed)
    for path in failed:
        if path in ready:
            hold(ready[path],'Unchecked','Could not verify content. Refresh before filing.')
    for group in groups:
        members=sorted(group.files,key=lambda f:(not f.recorded,str(f.path).casefold(),str(f.path)))
        for file in members[1:]:
            if file.path in ready:
                hold(ready[file.path],'Duplicate','Same SHA-256 as '+str(members[0].path))
    by_target=defaultdict(list)
    for row in ready.values():
        duplicates.checkpoint(cancel)
        if row.status!='Ready':
            continue
        try:
            if volumes.key(row.src)[0]!=row.volume or fs.existing_signature(row.src)!=row.sig:
                raise ValueError('Source changed')
            check_target(row,fs,cancel)
        except (OSError,ValueError) as ex:
            notes.append(f'{row.src} | {ex}')
            hold(row,'Unchecked','Cannot verify source or destination. Check reports.')
        if row.status=='Ready':
            by_target[str(row.dst).casefold()].append(row)
    duplicates.checkpoint(cancel)
    if volumes.online()!=mounts:
        raise ValueError('Connected drives changed. Run Organize again.')
    for batch in by_target.values():
        if len(batch)>1:
            for row in batch:
                hold(row,'Conflict','Different files would share this destination')
        else:
            batch[0].checked=True


def summary(rows,filed,offline,notes):
    ready=sum(r.checked for r in rows)
    same=sum(r.hold=='Duplicate' for r in rows)
    return (f'{ready:,} checked · {len(rows)-ready-same:,} need attention · {same:,} duplicates skipped · '
            f'{filed:,} filed · {offline} offline sources · {len(notes)} scan notes in Reports')
