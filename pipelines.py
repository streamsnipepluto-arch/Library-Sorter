"""Weekly organization policy. Prepare a batch without modifying source files."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path
import re

import destinations
import cleanup
import creative
import phone
import duplicates
import receipts
import volumes

WEEKLY='Weekly'
EVENT='Event'
INBOX='Event inbox'
REVIEW='Review'
PHONE=phone.MODE
CLEANUP=cleanup.MODE
MODES=(WEEKLY,EVENT,INBOX,PHONE,CLEANUP,REVIEW)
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


GENERIC=frozenset(('day card cam camera sd roll take folder new import imports '
                   'raw photo photos pictures video videos audio clips media downloads unsorted '
                   'originals dcim iphone phone canon eos dji osmo action pocket gopro r '
                   'apple nikon sony lumix storage memory pro max mini edit exports').split())


def event_root(src,top,mode):
    if mode==EVENT:
        return top
    # Only the immediate child can name an event. Never promote a camera or
    # card nested below it when the event name is unclear.
    folders=src.parent.relative_to(top).parts
    if not folders:
        return None
    name=folders[0]
    tokens=re.findall(r'[^\W\d_]+',name.casefold())
    if not tokens or all(word in GENERIC for word in tokens):
        return None
    return top/name


def shooting_day(media):
    if not media or media.status not in ('Capture','Local time'):
        return 'Undated'
    try:
        # Preserve the calendar day recorded by the camera, including around midnight.
        if not re.match(r'^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}',media.date):
            return 'Undated'
        return datetime.fromisoformat(media.date).date().isoformat()
    except (ValueError,TypeError):
        return 'Undated'


def event_folder(src,top,capture=None):
    """Generate only paths derivable from an actual source under the event."""
    media=creative.MEDIA.get(src.suffix.lower()[1:])
    if media not in TYPES or not top.name or not src.is_relative_to(top):
        return ''
    parts=(top.name,shooting_day(capture),TYPES[media],*src.parent.relative_to(top).parts)
    for part in parts:
        if (not part or part.startswith('.') or part.endswith((' ','.'))
                or re.search(r'[<>:"/\\|?*\x00-\x1f]',part)
                or re.fullmatch(r'(?:CON|AUX|NUL|PRN|COM[1-9¹²³]|LPT[1-9¹²³])',
                                part.split('.')[0].rstrip(),re.I)):
            return ''
    return '/'.join((EVENT_ROOT,*parts))


def valid_event(row):
    capture=row.naming.capture(row.media) if row.naming else row.media
    return (row.event is not None and bool(row.folder)
            and row.folder==event_folder(row.src,row.event,capture))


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
    if mode==CLEANUP:
        if row.src.parent!=top:
            hold(row,'Unchecked','Cleanup handles loose files only')
        else:
            cleanup.route(row,fs)
    elif mode==REVIEW:
        row.folder=''
        row.reason='Review pipeline · assign a destination manually'
    elif not row.sig[2] or not row.folder:
        return
    elif fs.classify(str(row.src.with_suffix('')))[1].startswith('Sensitive document'):
        row.folder=''
        row.reason='Sensitive filename or folder · review manually'
    elif not row.rule_match and mode in (EVENT,INBOX):
        event=event_root(row.src,top,mode)
        if event is None:
            row.folder=''
            row.reason='No clear event name · choose Event on the individual shoot folder'
            return
        row.folder=event_folder(row.src,event,row.media)
        if not row.folder:
            row.reason='Event · review non-camera file or unsafe path'
            return
        row.event=event
        day=shooting_day(row.media)
        row.reason=f'{event.name} · {day}'
        if day=='Undated':
            row.reason+=' · check manually to file without a date'
    elif row.folder not in fs.DIRS:
        row.folder=''
        row.reason='Unknown destination · review manually'


def hold(row,label,reason):
    row.hold=label
    row.checked=False
    row.reason=reason


def check_target(row,fs,cancel):
    # Check existing ancestors before probing the destination. Never create folders here.
    path=row.link.path(row.src) if row.link else row.root
    for name in ('',*row.destination.relative_to(path).parts):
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
    phone.connect(rows,hold)
    destinations.route(rows,configured,directory,fs,hold)
    ready={r.src:r for r in rows if r.status=='Ready'}
    if not ready:
        return
    offline=set()
    progress('Checking prior transfers and matching file sizes…')
    files=duplicates.candidates(ready.values(),directory,mounts,fs.existing_signature,notes,offline,cancel)
    for uid in sorted(offline):
        notes.append(f'Offline archive {uid[-8:]} · duplicate coverage incomplete')
    failed=set()
    # Historical-only size groups cannot affect any decision in this batch.
    # Still verify all equal-size candidates, including previously filed copies.
    sizes={r.sig[2] for r in ready.values()}
    relevant=(file for file in files if file.size in sizes)
    groups=duplicates.compare(relevant,fs.existing_signature,lambda p:fs.digest(p,cancel),notes,progress,cancel,
                              failed=failed)
    for path in failed:
        if path in ready:
            hold(ready[path],'Unchecked','Could not verify content. Refresh before filing.')
    for group in groups:
        if duplicates.image_roles([f.path for f in group.files]):
            for member in group.files:
                if member.path in ready:
                    hold(ready[member.path],'Review','Shared image · keep separate catalog or project paths')
            continue
        def priority(file):
            row=ready.get(file.path)
            uncertain=row and individual(row)
            return not file.recorded,bool(uncertain),str(file.path).casefold(),str(file.path)
        members=sorted(group.files,key=priority)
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
            row=batch[0]
            row.checked=not individual(row)
    phone.protect_pairs(rows,hold)


def individual(row):
    return needs_date(row) or cleanup.individual(row)


def needs_date(row):
    return (row.event is not None and shooting_day(row.media)=='Undated') or (row.pipeline==PHONE and '/Undated/' in row.folder)


def event_summary(rows):
    events={r.event for r in rows if r.event}
    if not events:
        return ''
    days={(r.event,shooting_day(r.media)) for r in rows if r.event and not needs_date(r)}
    missing=sum(needs_date(r) and r.status=='Ready' for r in rows)
    event_label='event' if len(events)==1 else 'events'
    day_label='shooting day' if len(days)==1 else 'shooting days'
    return f'{len(events)} {event_label} · {len(days)} {day_label} · {missing} undated for review'


def summary(rows,filed,offline,notes):
    ready=sum(r.checked for r in rows)
    same=sum(r.hold=='Duplicate' for r in rows)
    events='\n'.join(filter(None,(event_summary(rows),phone.summary(rows),cleanup.summary(rows))))
    return (f'{ready:,} checked · {len(rows)-ready-same:,} need attention · {same:,} duplicates skipped · '
            f'{filed:,} filed · {offline} offline sources · {len(notes)} scan notes in Reports'+('\n'+events if events else ''))
