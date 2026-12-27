"""Ordered, local filing suggestions. No rule performs a file operation."""
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from fnmatch import fnmatchcase
import json
import math
import re
import unicodedata

import duplicates
import receipts
import selection
import volumes

BUILTIN='Built-in only'
ACTIONS=('Suggest folder','Review','Exclude')
KEY='filing_presets_v1'


def norm(text):
    return unicodedata.normalize('NFC',text).casefold()


def size(value):
    if not value: return None
    n=float(value)
    if not math.isfinite(n) or not 0<=n<2**43:
        raise ValueError('Use a nonnegative size in MiB.')
    return n*1048576


@dataclass(frozen=True)
class Rule:
    name:str
    action:str
    destination:str=''
    pattern:str=''
    extensions:str=''
    parent:str=''
    minimum:str=''
    maximum:str=''
    after:str=''
    before:str=''
    enabled:bool=True

    def __post_init__(self):
        for name,value in asdict(self).items():
            if name=='enabled':
                if type(value) is not bool: raise ValueError('Invalid rule toggle')
            elif not isinstance(value,str) or len(value)>512:
                raise ValueError('Use text fields of at most 512 characters.')
        if not self.name.strip() or self.action not in ACTIONS:
            raise ValueError('Enter a rule name and choose an action.')
        if self.action==ACTIONS[0] and not self.destination:
            raise ValueError('Choose a Library folder.')
        if any(c in self.pattern for c in '/\\'):
            raise ValueError('Use the filename pattern for names only. Set a separate parent condition.')
        types=tuple(norm(t).lstrip('.') for t in self.extensions.replace(',',' ').split())
        if (self.extensions and not types) or any(not re.fullmatch('[a-z0-9]+',t) for t in types):
            raise ValueError('Enter extensions such as pdf, docx or .cr3.')
        if not any((self.pattern,types,self.parent,self.minimum,self.maximum,self.after,self.before)):
            raise ValueError('Add a condition. Use * explicitly to match all eligible files.')
        low,high=size(self.minimum),size(self.maximum)
        if low is not None and high is not None and low>high:
            raise ValueError('Minimum size exceeds maximum size.')
        start=datetime.strptime(self.after,'%Y-%m-%d') if self.after else None
        end=datetime.strptime(self.before,'%Y-%m-%d')+timedelta(days=1) if self.before else None
        if start and end and start>=end: raise ValueError('Start date must not follow end date.')
        for k,v in dict(types=types,low=low,high=high,start=start.timestamp() if start else None,
                        end=end.timestamp() if end else None).items():
            object.__setattr__(self,k,v)

    def matches(self,path,sig):
        modified=sig[3]/1e9
        return (self.enabled
            and (not self.types or norm(path.suffix[1:]) in self.types)
            and (not self.pattern or fnmatchcase(norm(path.name),norm(self.pattern)))
            and (not self.parent or norm(self.parent.replace('\\','/')) in norm(path.parent.as_posix()))
            and (self.low is None or sig[2]>=self.low)
            and (self.high is None or sig[2]<=self.high)
            and (self.start is None or modified>=self.start)
            and (self.end is None or modified<self.end))


@dataclass
class Presets:
    active:str=BUILTIN
    sets:dict=field(default_factory=lambda:{BUILTIN:[]})
    revision:str|None=None

    @property
    def rules(self):
        return self.sets[self.active]

    def create(self,name,copy=False):
        name=name.strip()
        if not name or len(name)>60 or norm(name) in {norm(n) for n in self.sets}:
            raise ValueError('Use a unique name of 1 to 60 characters.')
        self.sets[name]=list(self.rules) if copy else []
        self.active=name

    def validate(self,dirs):
        if self.active not in self.sets or self.sets.get(BUILTIN)!=[]:
            raise ValueError('Invalid active preset or modified built-in preset.')
        for preset,rules in self.sets.items():
            if len({norm(r.name) for r in rules})!=len(rules):
                raise ValueError(f'Duplicate rule name in {preset}.')
            for r in rules:
                if r.action==ACTIONS[0] and r.destination not in dirs:
                    raise ValueError(f'Choose a configured Library folder for {preset} / {r.name}.')

    def save(self,directory,dirs):
        self.validate(dirs)
        value=json.dumps({'active':self.active,'sets':{n:[asdict(r) for r in rules]
                           for n,rules in self.sets.items()}},ensure_ascii=False)
        with closing(receipts.connect(directory)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if raw(db)!=self.revision:
                raise ValueError('Rules were changed in another window. Reopen the editor.')
            db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(KEY,value))
        self.revision=value


def raw(db):
    row=db.execute('SELECT value FROM settings WHERE name=?',(KEY,)).fetchone()
    return row[0] if row else None


def load(directory):
    with closing(receipts.connect(directory)) as db:
        value=raw(db)
    if value is None: return Presets()
    record=json.loads(value)
    return Presets(record['active'],{n:[Rule(**r) for r in rules]
                                   for n,rules in record['sets'].items()},value)


def decide(path,sig,base,rules,fs):
    """Return folder, reason, and all matching names. None means omitted."""
    matches=[r for r in rules if r.matches(path,sig)]
    names=tuple(r.name for r in matches)
    if not matches: return (*base,names)
    winner=matches[0]
    reason='Rule · '+winner.name
    if winner.action=='Exclude': return None,reason,names
    if not sig[2]: return '', 'Empty file',names
    if winner.action=='Review': return '',reason,names
    if winner.destination not in fs.DIRS: return '',reason+' · destination unavailable',names
    # A media extension normally bypasses the document classifier.
    sensitive=fs.classify(str(path.with_suffix('')))[1].startswith('Sensitive document')
    if sensitive: return '', 'Sensitive document - review storage and access',names
    return winner.destination,reason,names


def simulate(directory,paths,rules,fs,progress,cancel):
    mounts=volumes.online()
    pairs=[(volumes.resolve(uid,rel,mounts),mounts[uid]/'Library') for uid,rel in paths if uid in mounts]
    rows,notes=fs.scan(pairs,progress,scope=selection.Scope.load(directory),mounts=mounts,cancel=cancel)
    notes.extend(f'Offline source: {rel}' for uid,rel in paths if uid not in mounts)
    results=[]
    for row in rows:
        duplicates.checkpoint(cancel)
        folder,reason,names=decide(row.src,row.sig,(row.folder,row.reason),rules,fs)
        results.append((row.src,row.folder,folder,reason,names))
    return results,notes
