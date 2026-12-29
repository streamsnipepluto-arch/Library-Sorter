"""Read local production status without decoding or hashing any recordings."""
from contextlib import closing
from dataclasses import dataclass,field
import json
from pathlib import Path
import sqlite3

import archive_index
from duplicates import checkpoint,size_text
import edit_proxies
import media_cache
import production_archive as archive
import production_projects as projects
import sorter as fs
import volumes


def record(directory,revision,kind,results):
    with closing(sqlite3.connect(directory/projects.DB,timeout=4)) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS production_checks(
            revision INTEGER,kind TEXT,checked TEXT,results TEXT,PRIMARY KEY(revision,kind))""")
        db.execute('INSERT OR REPLACE INTO production_checks VALUES(?,?,CURRENT_TIMESTAMP,?)',
                   (revision,kind,json.dumps(results)))


@dataclass
class Revision:
    id: int
    name: str
    date: str
    tracks: int = 0
    missing: int = 0
    linked: int = 0
    unavailable: int = 0
    released: bool = False
    locations: int = 0
    backup_issues: int = 0
    gap: bool = True
    checked: str = ''
    damaged: bool = False
    error: str = ''
    media: list = field(default_factory=list)
    proxies: list = field(default_factory=list)
    backups: list = field(default_factory=list)

    @property
    def blocked(self):
        return bool(self.error or self.missing or self.damaged)

    @property
    def attention(self):
        return self.blocked or bool(self.unavailable or self.gap or self.backup_issues)

    def matches(self,query,mode):
        filters = {'All revisions':True,'Needs attention':self.attention,
                   'Media issues':self.blocked,'Proxy issues':self.unavailable,
                   'Backup gaps':self.gap or self.backup_issues,'No media check':not self.checked}
        if not filters[mode]: return False
        if not query.strip(): return True
        text = '\n'.join([self.name,f'#{self.id}',self.date,*self.media,*self.proxies,*self.backups])
        return query.strip().casefold() in text.casefold()

    def cells(self):
        media = f'{self.missing} unavailable' if self.missing else f'{self.tracks} linked'
        proxies = f'{self.linked-self.unavailable} / {self.linked}' if self.linked else '—'
        backup = f'{self.locations} tracked' if self.locations else 'None'
        if self.backup_issues: backup = f'{self.backup_issues} issues'
        elif self.locations and self.gap: backup = 'Check disks'
        if self.error: return (self.name,f'#{self.id}','Unreadable','—','—','—',self.date[:10])
        return (self.name,f'#{self.id}',media,proxies,backup,
                'Changed' if self.damaged else self.checked[:10] or 'Unchecked',self.date[:10])


def address(uid,rel,mounts):
    if uid not in mounts: return f'Offline or ambiguous · {uid} / {rel}'
    return str(volumes.resolve(uid,rel,mounts))


def describe(entry,data,locations,checks,mounts,cache,cancel):
    entry.tracks = len(data['items'])
    entry.released = cache['released'].get(entry.id)==media_cache.fingerprint(data)
    entry.checked,states = checks.get((entry.id,'media'),('',[]))
    entry.damaged = 'Content changed' in states
    entry.media.append('Last integrity check · '+entry.checked+' UTC' if entry.checked else
                       'No recorded integrity check. Choose Check and recover to establish or compare fingerprints.')
    for k,group in enumerate(data['groups'],1):
        entry.media.append(f'\nGroup {k}')
        for i,start in group:
            checkpoint(cancel)
            item = data['items'][i]
            uid,rel = item['uid'],item['rel']
            key = uid,rel,item['signature']
            if key not in cache['media']:
                try:
                    archive_index.locate(item,fs)
                    state = 'Linked'
                except (OSError,ValueError):
                    state = 'Unavailable'
                cache['media'][key] = state
            state = cache['media'][key]
            entry.missing += int(state!='Linked')
            name = data['labels'][i]
            size = size_text(json.loads(item['signature'])[2])
            entry.media.append(f"{name}   /   {state}   ·   {size}   ·   {start:+d} ms   ·   {len(data['favorites'][i])} favorites")
            entry.media.append(address(uid,rel,mounts))
            if i<len(states): entry.media.append('Last check · '+states[i])
            link = data.get('proxies',[None]*entry.tracks)[i]
            if link:
                entry.linked+=1
                pair = key,link['uid'],link['rel'],link['signature']
                if pair not in cache['proxy']:
                    cache['proxy'][pair] = bool(edit_proxies.resolve(item,link))
                ok = cache['proxy'][pair]
                entry.unavailable += int(not ok)
                entry.proxies.extend([name+'   /   '+('Available' if ok else 'Unavailable or invalid'),
                                      address(link['uid'],link['rel'],mounts)])
    if entry.missing: entry.media.insert(0,'Reconnect unchanged originals and refresh, or choose Check and recover.')
    if entry.damaged: entry.media.insert(0,'Content changed at the last check. Run Check and recover again before use.')
    if entry.linked:
        entry.proxies.insert(0,'Proxy protection released' if entry.released else 'Proxy links protected')
    else: entry.proxies.append('No proxy links saved for this revision.')

    groups = {}
    date,previous = checks.get((entry.id,'backups'),('',[]))
    history = {(uid,rel,digest):(state,disk) for uid,rel,digest,state,disk in previous}
    if date: entry.backups.append('Last Verify all · '+date+' UTC')
    for uid,rel,digest,size,verified in locations:
        checkpoint(cancel)
        entry.locations+=1
        group = groups.setdefault(digest,set())
        path = address(uid,rel,mounts)
        prior,disk = history.get((uid,rel,digest),('',None))
        if uid not in mounts:
            state = 'Offline or ambiguous'
        else:
            try:
                meta = archive.read(Path(path))
                state = 'Manifest matches' if archive.checksum(meta)==digest else 'Manifest changed'
            except (OSError,ValueError,KeyError,IndexError,AttributeError,TypeError,RecursionError):
                state = 'Manifest unavailable or damaged'
        if state!='Manifest matches' or (prior.startswith('Failed') and date>=verified):
            entry.backup_issues+=1
        elif prior=='Verified' and disk is not None and date>=verified:
            group.add(disk)
        entry.backups.extend([f'\n{digest[:12]}   /   {size_text(size)}   ·   {state}',path,
                              f'Last verified · {verified} UTC'])
        if prior: entry.backups.append('Last audit · '+prior)
    entry.gap = not groups or any(len(group)<2 for group in groups.values())
    if entry.gap and locations:
        entry.backups.append('Two independent copies have not been confirmed for every linked package.')
    if not locations: entry.backups.append('No tracked archive. Archive this revision or add an existing package in Backups.')
    else: entry.backups.insert(0,'Use Backups → Verify all for current file integrity and physical disk coverage.')


def rows(db,table,fields):
    if db.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?',('table',table)).fetchone():
        yield from db.execute(f'SELECT {fields} FROM {table}')


def snapshot(directory,progress=lambda msg:None,cancel=None):
    if not (directory/projects.DB).exists(): return []
    mounts = volumes.online()
    cache = {'media':{},'proxy':{},'released':{}}
    if (directory/media_cache.DB).exists():
        with closing(sqlite3.connect(directory/media_cache.DB)) as db:
            cache['released'] = dict(rows(db,'released','revision,fingerprint'))
    result = []
    locations = {}
    with closing(sqlite3.connect(directory/projects.DB)) as db:
        for rev,*location in rows(db,'production_backups','revision,uid,rel,digest,size,verified'):
            locations.setdefault(rev,[]).append(location)
        checks = {(rev,kind):(date,json.loads(payload)) for rev,kind,date,payload in
                  rows(db,'production_checks','revision,kind,checked,results')}
        for rev,name,date,payload in db.execute("SELECT id,name,datetime(created,'localtime'),payload FROM revisions ORDER BY id DESC").fetchall():
            checkpoint(cancel)
            progress(f'Checking links · #{rev} {name}')
            entry = Revision(rev,name,date)
            try:
                data = projects.validate(json.loads(payload))
                describe(entry,data,locations.get(rev,[]),checks,mounts,cache,cancel)
            except (ValueError,OSError,TypeError,AttributeError,IndexError,KeyError,RecursionError) as exc:
                entry.error = str(exc) or 'Unreadable revision'
            result.append(entry)
    return result
