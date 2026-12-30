"""Opt-in, local metadata history for non-overlapping development roots."""
from collections import defaultdict
from contextlib import contextmanager, closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

import development_discovery as dev
from duplicates import checkpoint
import sorter as fs
import volumes


@contextmanager
def database(directory):
    with closing(sqlite3.connect(directory/'project-registry.sqlite3', timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript("""
            CREATE TABLE IF NOT EXISTS roots(
              id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL, rel TEXT NOT NULL,
              mount TEXT NOT NULL, folder TEXT NOT NULL, scanned INTEGER, status TEXT NOT NULL, UNIQUE(uid,rel));
            CREATE TABLE IF NOT EXISTS projects(
              id INTEGER PRIMARY KEY AUTOINCREMENT, root INTEGER REFERENCES roots ON DELETE CASCADE,
              path TEXT NOT NULL, kind TEXT, languages TEXT, files INTEGER, signature TEXT,
              first_seen INTEGER, last_seen INTEGER, state TEXT, UNIQUE(root,path));
            CREATE TABLE IF NOT EXISTS events(
              id INTEGER PRIMARY KEY, project INTEGER REFERENCES projects ON DELETE CASCADE,
              stamp INTEGER, action TEXT, files INTEGER, kind TEXT);
            CREATE TABLE IF NOT EXISTS project_watch(
              root INTEGER PRIMARY KEY REFERENCES roots ON DELETE CASCADE,
              minutes INTEGER NOT NULL, generation INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS project_alert(
              project INTEGER PRIMARY KEY REFERENCES projects ON DELETE CASCADE,
              event INTEGER NOT NULL REFERENCES events ON DELETE CASCADE);
            CREATE INDEX IF NOT EXISTS project_events ON events(project,id);
        """)
        with db:
            yield db


def roots(directory):
    with database(directory) as db:
        return db.execute('SELECT * FROM roots ORDER BY id').fetchall()


def location(record, mounts):
    return volumes.resolve(record['uid'], record['rel'], mounts)


def register(directory, root):
    root = Path(os.path.abspath(root))
    if str(root).startswith(('\\\\', '//')):
        raise ValueError('Select a local directory.')
    folder = str(fs.folder_id(root)[1])
    uid, rel = volumes.key(root)
    if volumes.resolve(uid, rel, volumes.online()) != root:
        raise ValueError('Drive identity changed. Select the folder again.')
    with database(directory) as db:
        db.execute('BEGIN IMMEDIATE')
        for other in db.execute('SELECT * FROM roots WHERE uid=?', (uid,)):
            path = Path(other['rel'])
            if path == Path(rel):
                return other['id']
            if path.is_relative_to(rel) or Path(rel).is_relative_to(path):
                raise ValueError('This folder overlaps a tracked root. Choose a separate folder.')
        return db.execute("INSERT INTO roots(uid,rel,mount,folder,status) VALUES(?,?,?,?,'Pending')",
                          (uid, rel, root.anchor, folder)).lastrowid


def forget(directory, root_id):
    with database(directory) as db:
        db.execute('DELETE FROM roots WHERE id=?', (root_id,))


def records(directory):
    with database(directory) as db:
        return db.execute('SELECT * FROM projects ORDER BY root,path').fetchall()


def history(directory, project_id):
    with database(directory) as db:
        return db.execute('SELECT * FROM events WHERE project=? ORDER BY id DESC',
                          (project_id,)).fetchall()


def collect(root, progress, cancel):
    parts = defaultdict(list)
    gaps = set()

    def observe(owner, files):
        for path, info, _ in files:
            checkpoint(cancel)
            parts[owner].append((str(path.relative_to(owner)), info.st_size, info.st_mtime_ns))

    inventory = dev.discover(root, progress, cancel, observe=observe, on_gap=gaps.add)
    if inventory.truncated:
        return {}, 'Entry limit'
    owners = {p.path for p in inventory.projects}
    affected = set()
    for gap in gaps:
        for ancestor in (gap, *gap.parents):
            if ancestor in owners:
                affected.add(ancestor)
                break
    result = {}
    for p in inventory.projects:
        checkpoint(cancel)
        if p.path in affected:
            continue
        signature = hashlib.sha256(json.dumps(
            (p.kind, p.evidence, sorted(parts.pop(p.path, ())))).encode()).hexdigest()
        result[str(p.path.relative_to(root))] = (
            p.kind, json.dumps(p.languages), p.files, signature)
    return result, 'Partial' if gaps else 'Complete'


def apply(db, rid, rows, status, stamp, cancel):
    previous = {os.path.normcase(r['path']): r for r in db.execute('SELECT * FROM projects WHERE root=?', (rid,))}

    watched = db.execute('SELECT 1 FROM project_watch WHERE root=?', (rid,)).fetchone()

    def event(pid, action, files, kind):
        event_id = db.execute('INSERT INTO events(project,stamp,action,files,kind) VALUES(?,?,?,?,?)',
                              (pid, stamp, action, files, kind)).lastrowid
        if watched:
            db.execute('INSERT OR REPLACE INTO project_alert VALUES(?,?)', (pid, event_id))

    for path, (kind, languages, files, signature) in rows.items():
        checkpoint(cancel)
        old = previous.pop(os.path.normcase(path), None)
        if old is None:
            state = 'New'
            pid = db.execute("""INSERT INTO projects
                (root,path,kind,languages,files,signature,first_seen,last_seen,state)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (rid, path, kind, languages, files, signature, stamp, stamp, state)).lastrowid
        else:
            pid = old['id']
            state = ('Returned' if old['state'] == 'Missing' else
                     'Modified' if old['signature'] != signature else 'Unchanged')
            db.execute("""UPDATE projects SET path=?,kind=?,languages=?,files=?,signature=?,
                          last_seen=?,state=? WHERE id=?""",
                       (path, kind, languages, files, signature, stamp, state, pid))
        if state != 'Unchanged':
            event(pid, state, files, kind)
    if status == 'Complete':
        for old in previous.values():
            checkpoint(cancel)
            if old['state'] != 'Missing':
                db.execute("UPDATE projects SET state='Missing' WHERE id=?", (old['id'],))
                event(old['id'], 'Missing', old['files'], old['kind'])


def refresh(directory, progress=lambda message: None, cancel=None, *, root_id=None, generation=None):
    """Commit each completed root independently. Offline roots retain prior evidence."""
    checkpoint(cancel)
    for record in roots(directory):
        rid, uid = record['id'], record['uid']
        if root_id is not None and root_id != rid:
            continue
        checkpoint(cancel)

        def authorized(db):
            return generation is None or db.execute(
                'SELECT 1 FROM project_watch WHERE root=? AND generation=?', (rid, generation)).fetchone()

        if generation is not None:
            with database(directory) as db:
                if not authorized(db):
                    continue
        try:
            root = location(record, volumes.online())
            identity = fs.folder_id(root)
            if volumes.key(root)[0] != uid or str(identity[1]) != record['folder']:
                raise ValueError
            rows, status = collect(root, progress, cancel)
            checkpoint(cancel)
            with database(directory) as db:
                db.execute('BEGIN IMMEDIATE')
                current = db.execute('SELECT * FROM roots WHERE id=?', (rid,)).fetchone()
                if not authorized(db) or current is None or current['scanned'] != record['scanned']:
                    continue
                stamp = time.time_ns()
                apply(db, rid, rows, status, stamp, cancel)
                checkpoint(cancel)
                if (location(record, volumes.online()) != root or volumes.key(root)[0] != uid
                        or fs.folder_id(root) != identity):
                    raise ValueError
                db.execute('UPDATE roots SET scanned=?,status=?,mount=? WHERE id=?',
                           (stamp, status, root.anchor, rid))
        except (OSError, ValueError):
            with database(directory) as db:
                db.execute('BEGIN IMMEDIATE')
                if not authorized(db):
                    continue
                db.execute("""UPDATE roots SET status='Unavailable'
                              WHERE id=? AND scanned IS ?""", (rid, record['scanned']))
    checkpoint(cancel)
