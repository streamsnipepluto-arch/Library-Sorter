"""Inventory only registered proxy locations. Never sweep general storage for cleanup."""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import uuid

import archive_index
import edit_proxies as px
import production_projects as projects
import quarantine
import sorter as fs
import transfer_recovery
import volumes

DB = 'media-cache.sqlite3'
HOLD = '.held-'


def connect(directory):
    db = sqlite3.connect(directory/DB,timeout=5)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS roots(uid TEXT,rel TEXT,bytes INTEGER DEFAULT 0,PRIMARY KEY(uid,rel));
        CREATE TABLE IF NOT EXISTS created(receipt TEXT PRIMARY KEY,digest TEXT);
        CREATE TABLE IF NOT EXISTS released(revision INTEGER PRIMARY KEY,fingerprint TEXT);
        CREATE TABLE IF NOT EXISTS actions(at TEXT DEFAULT CURRENT_TIMESTAMP,action TEXT,path TEXT,receipt TEXT);
    """)
    return db


def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


def register(directory,folder):
    folder = Path(folder)
    if folder.name=='Proxies' and folder.parent.name==px.FOLDER: root = folder
    elif folder.name==px.FOLDER: root = folder/'Proxies'
    else: root = folder/px.FOLDER/'Proxies'
    fs.ensure(root)
    with closing(connect(directory)) as db,db:
        db.execute('INSERT OR IGNORE INTO roots(uid,rel) VALUES(?,?)',volumes.key(root))


def record(directory,root,data,digest):
    register(directory,root)
    with closing(connect(directory)) as db,db:
        db.execute('INSERT OR IGNORE INTO created VALUES(?,?)',(fingerprint(data),digest))


def released(directory,revision,data):
    with closing(connect(directory)) as db:
        return bool(db.execute('SELECT 1 FROM released WHERE revision=? AND fingerprint=?',
                               (revision,fingerprint(data))).fetchone())


def set_released(directory,revision,release):
    with transfer_recovery.exclusive(directory),closing(connect(directory)) as db,db:
        data = projects.load(directory,revision)
        if release: db.execute('INSERT OR REPLACE INTO released VALUES(?,?)',(revision,fingerprint(data)))
        else: db.execute('DELETE FROM released WHERE revision=?',(revision,))


def references(directory,db):
    refs = {}
    roots = set()
    for revision,name,_ in projects.history(directory):
        data = projects.load(directory,revision)
        free = db.execute('SELECT 1 FROM released WHERE revision=? AND fingerprint=?',
                          (revision,fingerprint(data))).fetchone()
        for link in data.get('proxies',[]):
            if not link: continue
            root = Path(link['rel']).parent.parent
            if root.name=='Proxies' and root.parent.name==px.FOLDER:
                roots.add((link['uid'],str(root)))
            if not free: refs.setdefault((link['uid'],Path(link['rel'])),[]).append(f'{name} #{revision}')
        for item in data['items']:
            refs.setdefault((item['uid'],Path(item['rel'])),[]).append(f'{name} #{revision} · original')
    return refs,roots


@dataclass(frozen=True)
class Entry:
    path: Path
    uid: str
    status: str
    size: int = 0
    detail: str = ''
    receipt: str = ''
    identity: tuple = ()
    digest: str = ''
    held: bool = False
    modified: int = 0


def inspect(folder,uid,refs,db):
    identity = fs.folder_id(folder)
    held = folder.name.startswith(HOLD)
    key = folder.name.removeprefix(HOLD)
    if not re.fullmatch('[0-9a-f]{24}',key): raise ValueError('Unknown or incomplete cache folder.')
    receipt = folder/'receipt.json'
    if fs.stamp(receipt)[2]>65536: raise ValueError('Invalid receipt size.')
    data = json.loads(receipt.read_text(encoding='utf8'))
    link,source = data['proxy'],data['source']
    filename = Path(source['rel']).stem[:70]+'_Proxy.mov'
    movie = folder/filename
    original = folder.parent/key/filename
    sig = fs.stamp(movie)
    if (data['version']!=1 or data['limit'] not in (960,1280,1920) or key!=px.key(source,data['limit']) or
            volumes.key(original)!=(uid,link['rel']) or link['uid']!=uid or
            list(sig)!=json.loads(link['signature']) or not sig[1] or not identity[1] or
            set(folder.iterdir())!={movie,receipt} or px.FOLDER in Path(source['rel']).parts):
        raise ValueError('Changed files, unexpected contents or invalid receipt.')
    token = fingerprint(data)
    known = db.execute('SELECT digest FROM created WHERE receipt=?',(token,)).fetchone()
    digest = known[0] if known else ''
    used = refs.get((uid,Path(link['rel'])),[])
    if held: used = used+refs.get((uid,Path(volumes.key(movie)[1])),[])
    status = 'Held' if held else 'Unlinked'
    note = str(source['rel'])
    try: archive_index.locate(source,fs)
    except (OSError,ValueError):
        status = 'Source unavailable'
    if used:
        status = 'Protected'
        note = ', '.join(dict.fromkeys(used))+' · '+note
    if not digest: note = 'Earlier or imported cache · restore or hold only · '+note
    return Entry(movie,uid,status,sig[2],note,token,identity,digest,held,sig[3])


def scan(directory,progress=lambda _:None):
    entries = []
    mounts = volumes.online()
    with closing(connect(directory)) as db,db:
        refs,roots = references(directory,db)
        db.executemany('INSERT OR IGNORE INTO roots(uid,rel) VALUES(?,?)',roots)
        for uid,rel,last in db.execute('SELECT uid,rel,bytes FROM roots').fetchall():
            if uid not in mounts:
                entries.append(Entry(Path(rel),uid,'Offline',last,'Last known bytes'))
                continue
            try:
                root = volumes.resolve(uid,rel,mounts)
                if root.name!='Proxies' or root.parent.name!=px.FOLDER: raise ValueError('Invalid cache root.')
                fs.ensure(root)
                folders = list(root.iterdir())
            except (ValueError,OSError) as exc:
                entries.append(Entry(Path(rel),uid,'Unavailable',last,str(exc)))
                continue
            progress('Reviewing '+str(root))
            total = 0
            for folder in folders:
                if folder.name.startswith('.purged-'): continue
                try: item = inspect(folder,uid,refs,db)
                except (OSError,TypeError,ValueError,KeyError,IndexError,AttributeError) as exc:
                    item = Entry(folder,uid,'Review',0,str(exc))
                entries.append(item)
                total += item.size
            db.execute('UPDATE roots SET bytes=? WHERE uid=? AND rel=?',(total,uid,rel))
    return sorted(entries,key=lambda item:-item.size)


def history(directory):
    with closing(connect(directory)) as db:
        return db.execute("SELECT datetime(at,'localtime'),action,path FROM actions ORDER BY rowid DESC LIMIT 500").fetchall()


def eligible(item,action):
    if action=='Hold': return item.status=='Unlinked' and not item.held
    if action=='Restore': return item.held and bool(item.receipt)
    if action=='Purge': return item.held and item.status=='Held' and bool(item.digest)
    return False


def execute(directory,items,action,phrase,progress=lambda _:None):
    if not items or len(set(items))!=len(items) or not all(eligible(x,action) for x in items):
        raise ValueError('Select eligible cache entries only.')
    if action=='Purge' and phrase!=f'PURGE {len(items)}': raise ValueError('Confirmation did not match.')
    total = 0
    with transfer_recovery.exclusive(directory),closing(connect(directory)) as db:
        def check(item):
            refs,_ = references(directory,db)
            if (volumes.online().get(item.uid)!=Path(item.path.anchor) or
                    inspect(item.path.parent,item.uid,refs,db)!=item):
                raise ValueError('Cache or project links changed. Refresh before continuing.')
        def log(item,event):
            with db:
                db.execute('INSERT INTO actions(action,path,receipt) VALUES(?,?,?)',
                           (event,str(item.path),item.receipt))
        for i,item in enumerate(items,1):
            progress(f'{action} · {i} / {len(items)} · {item.path.name}')
            check(item)
            folder = item.path.parent
            if action=='Purge':
                source = json.loads((folder/'receipt.json').read_text(encoding='utf8'))['source']
                original = archive_index.locate(source,fs)
                sig = fs.stamp(item.path)
                source_sig = fs.stamp(original)
                with quarantine.locked(original,source_sig,fs.digest(original).hex()), \
                     quarantine.locked(item.path,sig,item.digest,True) as dispose:
                    check(item)
                    log(item,'Purge pending')
                    dispose()
                try: item.path.lstat()
                except FileNotFoundError: pass
                else: raise ValueError('Purge unconfirmed. Inspect the cache folder.')
                fs.rename_new(folder,folder.with_name('.purged-'+uuid.uuid4().hex))
                total += item.size
            else:
                name = folder.name.removeprefix(HOLD) if item.held else HOLD+folder.name
                target = folder.with_name(name)
                if os.path.lexists(target): raise ValueError('Destination occupied. Nothing was overwritten.')
                log(item,action+' pending')
                check(item)
                fs.rename_new(folder,target)
                if fs.folder_id(target)!=item.identity: raise ValueError('Folder changed. Inspect the cache.')
            log(item,action)
    return total
