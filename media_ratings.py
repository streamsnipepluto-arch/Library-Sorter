"""Local culling metadata. Stored paths never authorize file operations."""
from contextlib import closing
import json
import sqlite3

import manual_bin
import sorter as fs
import volumes

DB = 'media-ratings.sqlite3'
EMPTY = (0,'')


def key(row):
    return row.volume,str(row.src.relative_to(row.src.anchor)),json.dumps(row.sig)


def load(directory,rows):
    if not (directory/DB).exists(): return {}
    with closing(sqlite3.connect(directory/DB,timeout=1)) as db:
        marks = {(uid,path,sig):(stars,flag) for uid,path,sig,stars,flag in
                 db.execute('SELECT uid,path,sig,stars,flag FROM ratings')}
    return {i:marks[k] for i,row in enumerate(rows) if (k:=key(row)) in marks}


def save(directory,row,*,stars=None,flag=None):
    if stars is not None and (type(stars)!=int or not 0<=stars<=5):
        raise ValueError('Stars must be between 0 and 5.')
    if flag not in (None,'','Pick','Reject'): raise ValueError('Unknown flag.')
    if volumes.key(row.src)[0]!=row.volume or fs.existing_signature(row.src)!=row.sig:
        raise ValueError('File changed. Refresh your preview.')
    k = key(row)
    with closing(sqlite3.connect(directory/DB,timeout=1)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS ratings(
            uid TEXT,path TEXT,sig TEXT,stars INTEGER,flag TEXT,PRIMARY KEY(uid,path,sig))''')
        db.execute('BEGIN IMMEDIATE')
        old = db.execute('SELECT stars,flag FROM ratings WHERE uid=? AND path=? AND sig=?',k).fetchone() or EMPTY
        mark = (old[0] if stars is None else stars,old[1] if flag is None else flag)
        if mark==EMPTY:
            db.execute('DELETE FROM ratings WHERE uid=? AND path=? AND sig=?',k)
        else:
            db.execute('INSERT OR REPLACE INTO ratings VALUES (?,?,?,?,?)',k+mark)
    return mark


def prepare(directory,rows):
    if not rows or len({r.src.parent for r in rows})!=1:
        raise ValueError('Select rejects from one folder at a time.')
    folder = rows[0].src.parent
    marks = load(directory,rows)
    for i,r in enumerate(rows):
        if marks.get(i,EMPTY)[1]!='Reject' or r.hold or r.partner:
            raise ValueError('Only rejected, unpaired files without holds can move.')
    choices = manual_bin.prepare(folder,rows[0].volume,[
        dict(name=r.src.name,kind='File',issue='',size=r.sig[2],modified=r.sig[3]) for r in rows],fs)
    stems = {r.src.stem.casefold() for r in rows}
    if sum(p.stem.casefold() in stems for p in folder.iterdir())!=len(stems):
        raise ValueError('Possible companion files. Keep the set together.')
    if any(c.signature!=r.sig or c.uid!=r.volume for c,r in zip(choices,rows)):
        raise ValueError('Source replaced. Refresh your preview.')
    return choices


def move(directory,rows,approved,progress):
    if prepare(directory,rows)!=approved:
        raise ValueError('Selection changed. Review again.')
    return manual_bin.move(directory,approved,fs,progress)
