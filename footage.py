"""Favorite ranges in milliseconds. A path alone never restores a selection."""
from contextlib import closing
from pathlib import Path
import sqlite3

import archive_index
import sorter as fs

DB = 'footage-favorites.sqlite3'


def ranges(directory,item,duration,*,add=None,remove=None):
    archive_index.locate(item,fs)
    key = item['uid'],item['rel'],item['signature']
    path = Path(directory)/DB
    if add is None and not path.exists(): return []
    with closing(sqlite3.connect(path,timeout=2)) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS favorites(
            uid TEXT,rel TEXT,sig TEXT,start INTEGER,stop INTEGER,
            PRIMARY KEY(uid,rel,sig,start,stop))""")
        if add is not None:
            a,b = add
            if type(a)!=int or type(b)!=int or not 0<=a<b<=duration:
                raise ValueError('Set In before Out within this clip.')
            db.execute('INSERT OR IGNORE INTO favorites VALUES(?,?,?,?,?)',key+(a,b))
        if remove is not None:
            db.execute('DELETE FROM favorites WHERE uid=? AND rel=? AND sig=? AND start=? AND stop=?',key+remove)
        return db.execute('''SELECT start,stop FROM favorites WHERE uid=? AND rel=? AND sig=?
                             AND start>=0 AND start<stop AND stop<=? ORDER BY start,stop''',key+(duration,)).fetchall()
