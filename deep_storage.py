"""Bounded rankings over a read-only snapshot of the Whole PC database."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass,field
from heapq import heappush,heapreplace,nlargest
import json
from berserk_brand import TITLE
import os
from pathlib import Path
import sqlite3

import app_cleanup
import duplicates
import storage
import creative
import universal_index
import volumes

LIMIT=100
FOLDERS='Largest folders'
FILES='Largest files'
DESKTOP='Desktop'
APPS='AppData'
DOWNLOADS='Downloads'
GAMES='Game libraries'
CACHE='Creative caches and temp'
DISKS='Virtual disks'
OLD='Old installers and archives'
LEFT='Unmatched app folders'
ROOT='Drive roots'
GROUPS=(FOLDERS,FILES,DESKTOP,APPS,DOWNLOADS,GAMES,CACHE,DISKS,OLD,LEFT,ROOT)
HINTS={
 FOLDERS:'Folder sizes include descendants. Double-click a folder to inspect its largest entries.',
 FILES:'Logical sizes can exceed space on disk. Check dependencies before moving any file.',
 DESKTOP:'Direct children of indexed Desktop folders across user profiles.',
 APPS:'Local, LocalLow and Roaming subfolders. These can hold settings, saves and credentials.',
 DOWNLOADS:'Direct children of indexed Downloads folders. Keep original project assets together.',
 GAMES:'Known library layouts only. Use the game launcher to manage installations and saves.',
 CACHE:'Path hints only. Review caches in their owning apps. Preserve autosaves and simulation data.',
 DISKS:'Virtual disks may contain entire systems and databases. Use the owning app to manage them.',
 OLD:'Modified at least 180 days before the saved scan. Age does not indicate last use.',
 LEFT:'No simple installed name match. Shared data, custom names and portable apps can appear here.',
 ROOT:'Top-level entries on each drive. These sizes overlap other views.'}
GAMING={'xboxgames':'Xbox','epic games':'Epic','riot games':'Riot','gog games':'GOG',
        'ea games':'EA','origin games':'Origin','ubisoft game launcher/games':'Ubisoft',
        'steamapps/common':'Steam','steamapps/workshop/content':'Steam Workshop'}
ARCHIVES=('.zip','.rar','.7z','.tar','.gz','.iso','.bz2','.xz')
INSTALLERS=('.msi','.msix','.msixbundle','.appx')
DRIVES=('.vhd','.vhdx','.vdi','.vmdk')


@dataclass(frozen=True,slots=True)
class Entry:
    uid:str
    parent:str
    name:str
    kind:str
    size:int
    files:int
    project:bool
    category:str

    @property
    def path(self):
        return self.name if self.parent=='.' else self.parent.rstrip('/\\')+'\\'+self.name


@dataclass
class Analysis:
    drives:dict
    ranks:dict=field(default_factory=lambda:defaultdict(list))
    counts:dict=field(default_factory=lambda:defaultdict(int))
    duplicate:dict|None=None
    notes:list=field(default_factory=list)
    codes:dict=field(default_factory=dict)

    def add(self,group,row,category):
        uid,parent,name,kind,size,modified,files,project=row
        key=uid,group
        self.counts[key]+=1
        heap=self.ranks[key]
        if len(heap)>=LIMIT and size<heap[0][0]: return
        item=Entry(uid,parent,name,kind,size,files,bool(project),file_type(name) if category=='File' else category)
        value=(size,uid,parent,name,item)
        if len(heap)<LIMIT: heappush(heap,value)
        elif value[:4]>heap[0][:4]: heapreplace(heap,value)

    def rows(self,group,uid=None):
        keys=[uid] if uid else self.drives
        return [v[-1] for v in nlargest(LIMIT,(v for k in keys for v in self.ranks.get((k,group),())))]

    def assign_codes(self):
        for group in GROUPS:
            for uid in self.drives:
                for item in self.rows(group,uid):
                    self.codes.setdefault((uid,item.path),f'S{len(self.codes)+1:04}')

    def code(self,item):
        return self.codes.get((item.uid,item.path),'—')


def normalized(s):
    return ''.join(c for c in s.casefold() if c.isalnum())


def file_type(name):
    suffix=name.rsplit('.',1)[-1].casefold() if '.' in name else ''
    if suffix in creative.PROJECT: return 'Project or companion'
    if suffix in creative.MEDIA: return storage.category(Path(name))
    if '.'+suffix in ARCHIVES: return 'Archive or disk image'
    if '.'+suffix in DRIVES: return 'Virtual disk'
    if '.'+suffix in INSTALLERS: return 'Installer'
    if suffix in ('mpg','webm','m2ts'): return 'Video'
    if suffix in ('pdf','doc','docx','pptx','xlsx','txt'): return 'Document'
    return 'Other file'


def classify(out,row,names,system_uid,cutoff):
    uid,parent,name,kind,size,modified,files,project=row
    folder=kind=='Directory'
    base=name.casefold()
    p=parent.replace('\\','/').casefold()
    tail=p.rsplit('/',1)[-1]
    if parent=='.': out.add(ROOT,row,'Root folder' if folder else 'Root file')
    if tail in ('desktop','downloads') and p.startswith('users/') and p.count('/')==2:
        out.add(DESKTOP if tail=='desktop' else DOWNLOADS,row,'Folder' if folder else 'File')
    if not folder:
        if base.endswith(DRIVES):
            tag='Docker' if 'docker' in p or base.startswith('docker') else (
                'Possible WSL' if '/wsl/' in '/'+p+'/' or base=='ext4.vhdx' else 'Virtual disk')
            out.add(DISKS,row,tag)
        if type(modified)==int and 0<modified<=cutoff:
            if base.endswith(ARCHIVES): out.add(OLD,row,'Archive or disk image')
            elif base.endswith(INSTALLERS) or (base.endswith('.exe') and ('setup' in base or 'install' in base)):
                out.add(OLD,row,'Possible installer')
        if base.endswith(('.blend1','.blend2')) or (base.endswith('.blend') and tail=='temp'):
            out.add(CACHE,row,'Blender backup · preserve')
        return
    parts=p.split('/')
    appdata=len(parts)==4 and parts[0]=='users' and parts[2]=='appdata' and tail in ('local','roaming','locallow')
    if appdata:
        out.add(APPS,row,'Profile app data')
    if names and uid==system_uid and (appdata or p in ('program files','program files (x86)','programdata')):
        token=normalized(base)
        if len(token)>=4 and not app_cleanup.PROTECTED.search(base) and not project and base not in ('temp','common files','packages','windowsapps','microsoft','windows','programs','package cache','connecteddevicesplatform') and not any(
                n in token or token in n for n in names):
            out.add(LEFT,row,'Unconfirmed match')
    game=GAMING.get(tail) or GAMING.get('/'.join(parts[-2:])) or GAMING.get('/'.join(parts[-3:]))
    if game: out.add(GAMES,row,game)
    if appdata and base=='temp': out.add(CACHE,row,'Local Temp')
    elif ('adobe' in p or 'adobe' in base) and ('cache' in base or 'preview files' in base or 'auto-save' in base):
        out.add(CACHE,row,'Adobe autosave · preserve' if 'auto-save' in base else 'Adobe cache or previews')
    elif base.startswith('blendcache_') or ('blender' in p and 'cache' in base):
        out.add(CACHE,row,'Blender cache · check simulations')


def read_db(directory):
    cache=directory/universal_index.CACHE
    if not cache.is_file(): raise ValueError('Run Storage → Whole PC → Scan all drives first.')
    db=sqlite3.connect(cache.resolve().as_uri()+'?mode=ro',uri=True,timeout=2)
    db.execute('BEGIN')
    return db


def analyze(directory,cancel=None,progress=lambda msg:None,software=None):
    progress('Reading saved drive snapshots…')
    with closing(read_db(directory)) as db:
        db.row_factory=sqlite3.Row
        drives={d['uid']:dict(d) for d in db.execute('SELECT * FROM drives ORDER BY mount,uid')}
        if not drives: raise ValueError('Run Whole PC → Scan all drives first.')
        out=Analysis(drives)
        mounts=volumes.online()
        for i,(uid,d) in enumerate(drives.items(),1):
            d['online']=uid in mounts
            d['label']=f'D{i} · '+str(mounts.get(uid,d['mount']))+(' online' if d['online'] else ' offline')
        system_uid=next((u for u,m in mounts.items() if m.drive and m.drive.casefold()==os.environ.get('SystemDrive','').casefold()),None)
        names=set()
        if system_uid in drives:
            progress('Comparing app folder names with installed software…')
            try:
                apps,warnings=(software or app_cleanup.scan)()
                if not warnings:
                    names={normalized(s) for a in apps for s in (a.name,a.publisher) if len(normalized(s))>=4}
            except (OSError,ImportError): pass
        if not names: out.notes.append('App folder comparison unavailable')
        cutoffs={uid:(d['measured']-180*86400)*10**9 for uid,d in drives.items()}
        db.row_factory=None
        total=sum(d['files']+d['folders'] for d in drives.values())
        for i,row in enumerate(db.execute("""SELECT uid,parent,name,kind,size,modified,files,project
                FROM items NOT INDEXED WHERE kind IN ('Directory','File') AND issue=''""")):
            if i%10000==0:
                duplicates.checkpoint(cancel)
                progress(f'Reading index · {i:,} / {total:,} entries')
            if row[0] not in drives: continue
            out.add(FOLDERS if row[3]=='Directory' else FILES,row,'Folder' if row[3]=='Directory' else 'File')
            classify(out,row,names,system_uid,cutoffs[row[0]])
    duplicates.checkpoint(cancel)
    previous=storage.last_report(directory)
    if (previous and len(previous['matches'])==previous['groups'] and
            sum(m[2] for m in previous['matches'])==previous['extra_bytes'] and
            sum(m[1] for m in previous['matches'])<=previous['candidates']):
        out.duplicate={k:previous[k] for k in ('groups','extra_bytes','candidates','include_targets','notes','measured')}
    out.assign_codes()
    return out


def children(directory,item,measured):
    with closing(read_db(directory)) as db:
        if db.execute('SELECT measured FROM drives WHERE uid=?',(item.uid,)).fetchone()!=(measured,):
            raise ValueError('Index changed. Reopen Deep analysis.')
        return [Entry(*r,'Folder' if r[3]=='Directory' else 'File') for r in db.execute("""
            SELECT uid,parent,name,kind,size,files,project FROM items
            WHERE uid=? AND parent=? AND issue='' ORDER BY size DESC,name LIMIT ?""",
            (item.uid,item.path,LIMIT))]


def share(out,uid=None):
    keys=[uid] if uid else list(out.drives)
    ids={k:f'D{i}' for i,k in enumerate(out.drives,1)}
    result={'report':TITLE+' · Deep storage','notes':out.notes,
        'scope':'Top 100 by logical bytes per view. Nested sizes overlap. Last duplicate report covers separate scanned sources only. Hints do not prove safe removal.',
        'last_duplicate_scan_all_sources':out.duplicate,'drives':{},'views':{}}
    for k in keys:
        d=out.drives[k]
        result['drives'][ids[k]]={field:d[field] for field in ('files','folders','size','issues','online','measured')}
    for group in GROUPS:
        entries=[]
        for a in out.rows(group,uid):
            entries.append([out.code(a),ids[a.uid],out.codes.get((a.uid,a.parent)),a.category,a.size,a.files,bool(a.project)])
        result['views'][group]={'matches':sum(out.counts[k,group] for k in keys),'top':entries}
    result['columns']=['ID','drive','parent ID if ranked','category','bytes','files','project markers']
    return json.dumps(result,ensure_ascii=False,indent=1)
