"""Local, declarative asset searches. Store rules only, never membership or SQL."""
from contextlib import closing
from dataclasses import dataclass
from datetime import date,timedelta
import re
import sqlite3

from archive_index import fold

DB = 'smart-collections.sqlite3'
KINDS = ('All media','Photos','Video','Audio')
SCOPES = ('All assets','Multiple locations','In projects','Online','Offline only','No hash',
          'Outside projects','Backup review','With visual tags','Scene scans')
FIELDS = {'camera':'camera','event':'event','project':'projects','path':'rel',
          'drive':"coalesce(label,'')||' '||uid",'hash':'digest','date':'capture'}
TEXT = """terms||' '||fold(coalesce(event,'')||' '||coalesce(tags,'')||' '||suggested||' '||coalesce(scenes,'')||' '||
    coalesce(camera,'')||' '||coalesce(capture,'')||' '||coalesce(label,'')||' '||
    coalesce(projects,'')||' '||coalesce(digest,'')||' '||uid)"""


@dataclass(frozen=True)
class Rule:
    name: str
    query: str = ''
    kind: str = ''
    scope: str = ''


BUILTINS = (
    Rule('LA Comic Con','"LA Comic Con"'),
    Rule('Canon R50','camera:Canon camera:R50'),
    Rule('Berserk Studios productions','project:Berserk project:Studios','','In projects'),
    Rule('Footage outside projects','','Video','Outside projects'),
    Rule('Backup review','','','Backup review'),
    Rule('Captured in the last 30 days','last:30'),
    Rule('Picks','flag:pick'),
    Rule('Offline archives','','','Offline only'),
    Rule('Helmet shots','visual:helmet'),
    Rule('Workshop shots','visual:workshop'),
)


def tokens(query):
    if len(query)>1024: raise ValueError('Use a shorter search (up to 1,024 characters).')
    if query.count('"')%2: raise ValueError('Close the double quote around your phrase.')
    words = re.findall(r'(?:[^\s"]+|"[^"]*")+',query)
    if len(words)>32: raise ValueError('Use at most 32 search terms.')
    for word in words:
        negative = word.startswith('-') and len(word)>1
        term = word[1:] if negative else word
        field,sep,value = term.partition(':')
        if not sep or not re.fullmatch('[A-Za-z]{2,}',field):
            field,value = '',term
        value = fold(value.replace('"','').strip())
        if not value: raise ValueError('Enter a value for '+(field or 'the search')+'.')
        yield negative,field.lower(),value


def predicate(field,value,today):
    if field in FIELDS:
        return "instr(fold(coalesce("+FIELDS[field]+",'')),?)>0",[value]
    if field=='scene': return 'has_tag(scenes,?)',[value]
    if field=='visual': return '(has_tag(suggested,?) OR has_tag(scenes,?))',[value,value]
    if field=='tag':
        return 'has_tag(tags,?)',[value]
    if field=='ext':
        return 'ext=?',[value.removeprefix('.')]
    if field=='flag':
        if value not in ('pick','reject'): raise ValueError('Use flag:pick or flag:reject.')
        return 'lower(flag)=?',[value]
    if field=='stars':
        if not re.fullmatch(r'[0-5]\+?',value): raise ValueError('Use stars:5 or stars:4+.')
        return ('stars>=?' if value.endswith('+') else 'stars=?'),[int(value[0])]
    if field in ('from','to'):
        try: day = date.fromisoformat(value).isoformat()
        except ValueError: raise ValueError('Use a capture date such as 2026-10-01.') from None
        return "length(capture)>=10 AND substr(capture,1,10)"+('>=?' if field=='from' else '<=?'),[day]
    if field=='last':
        if not value.isdecimal() or not 1<=int(value)<=36500:
            raise ValueError('Enter a number of days between 1 and 36500.')
        return 'substr(capture,1,10) BETWEEN ? AND ?',[(today-timedelta(days=int(value)-1)).isoformat(),today.isoformat()]
    if field: raise ValueError('Unknown filter '+field+'. Use Add filter or quote the whole phrase.')
    return 'instr('+TEXT+',?)>0',[value]


def conditions(query,kind='',scope='',today=None):
    if kind and kind not in KINDS or scope and scope not in SCOPES:
        raise ValueError('Choose an existing media type and scope.')
    positive,negative = [],[]
    if kind and kind!=KINDS[0]: positive.append(('kind=?',[kind]))
    for exclude,field,value in tokens(query):
        (negative if exclude else positive).append(predicate(field,value,today or date.today()))
    tests = ['max('+' AND '.join(['1']+['('+expr+')' for expr,_ in positive])+')']
    tests.extend('coalesce(max('+expr+'),0)=0' for expr,_ in negative)
    scopes = {'Offline only':'connected=0','Online':'connected>0','Multiple locations':'locations>1',
              'In projects':'linked>0','Outside projects':'linked=0','No hash':'digest IS NULL',
              'With visual tags':"max(suggested<>'' OR coalesce(scenes,'')<>'')",'Scene scans':'max(scenes IS NOT NULL)',
              'Backup review':'count(DISTINCT CASE WHEN historic=0 AND online(uid) THEN uid END)<2'}
    tests.append(scopes.get(scope,'1'))
    return ' AND '.join(tests),[v for _,args in positive+negative for v in args]


def key(name):
    return name.strip().casefold()


def connect(directory):
    db = sqlite3.connect(directory/DB,timeout=2)
    db.execute('CREATE TABLE IF NOT EXISTS collections(id TEXT PRIMARY KEY,name TEXT,query TEXT,kind TEXT,scope TEXT)')
    return db


def load(directory):
    if not (directory/DB).exists(): return []
    with closing(connect(directory)) as db:
        return [Rule(*row) for row in db.execute('SELECT name,query,kind,scope FROM collections ORDER BY id')]


def save(directory,rule,previous=None):
    if (not rule.name.isprintable() or not 1<=len(rule.name.strip())<=80 or rule.name!=rule.name.strip()):
        raise ValueError('Name the collection using 1–80 printable characters.')
    if key(rule.name) in {key(x.name) for x in BUILTINS}|{'all assets'}:
        raise ValueError('Choose a name different from the built-in collections.')
    conditions(rule.query,rule.kind,rule.scope)
    try:
        with closing(connect(directory)) as db,db:
            if previous: remove_row(db,previous)
            db.execute('INSERT INTO collections VALUES(?,?,?,?,?)',
                       (key(rule.name),rule.name,rule.query,rule.kind,rule.scope))
    except sqlite3.IntegrityError:
        raise ValueError('That collection name is already taken.') from None


def remove_row(db,rule):
    if db.execute('DELETE FROM collections WHERE id=? AND name=? AND query=? AND kind=? AND scope=?',
                  (key(rule.name),rule.name,rule.query,rule.kind,rule.scope)).rowcount!=1:
        raise ValueError('Collection changed. Reopen the library.')


def remove(directory,rule):
    with closing(connect(directory)) as db,db:
        remove_row(db,rule)
