"""Opt-in local migration timeline. Saved summaries never authorize recovery."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from duplicates import checkpoint
import migration_execution as execution
import migration_journal as journal
import migration_validation as validation
import project_backup as backup


@dataclass(frozen=True)
class Event:
    stamp: str
    action: str
    integrity: str
    matched: int
    expected: int
    receipt: str = ''


@dataclass(frozen=True)
class Receipt:
    path: Path
    stamp: str
    kind: str
    count: int


@dataclass(frozen=True)
class Entry:
    key: int
    root: Path
    archive: Path
    digest: str
    identity: tuple
    events: tuple
    status: str
    pending: tuple
    receipts: tuple
    warnings: tuple

    @property
    def candidates(self):
        return tuple(r for r in self.receipts if r.kind=='Repair')


@contextmanager
def database(directory):
    with closing(sqlite3.connect(directory/'migration-history.sqlite3',timeout=5)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript("""
            CREATE TABLE IF NOT EXISTS copies(
                id INTEGER PRIMARY KEY AUTOINCREMENT, root TEXT NOT NULL, archive TEXT NOT NULL,
                digest TEXT NOT NULL, identity TEXT NOT NULL, UNIQUE(root,digest,identity));
            CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY, copy INTEGER REFERENCES copies ON DELETE CASCADE,
                stamp TEXT, action TEXT, integrity TEXT, matched INTEGER, expected INTEGER, receipt TEXT);
            CREATE TABLE IF NOT EXISTS migration_lifecycle(
                id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, identity TEXT NOT NULL,
                kind TEXT NOT NULL, snapshot TEXT, archive TEXT, digest TEXT,
                copy INTEGER REFERENCES copies ON DELETE CASCADE, closed TEXT, revision INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS migration_handoff(
                lifecycle INTEGER PRIMARY KEY REFERENCES migration_lifecycle ON DELETE CASCADE,
                revision INTEGER NOT NULL, request TEXT NOT NULL, receipt TEXT);
            CREATE TABLE IF NOT EXISTS migration_health(
                copy INTEGER PRIMARY KEY REFERENCES copies ON DELETE CASCADE,
                minutes INTEGER NOT NULL DEFAULT 0, generation INTEGER NOT NULL,
                checked INTEGER DEFAULT 0, due INTEGER DEFAULT 0, status TEXT DEFAULT 'Unchecked',
                detail TEXT DEFAULT '', signature TEXT DEFAULT '', alert INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS build_trials(
                id TEXT PRIMARY KEY, copy INTEGER NOT NULL REFERENCES copies ON DELETE CASCADE,
                started TEXT NOT NULL, finished TEXT, signature TEXT NOT NULL, outcome TEXT NOT NULL,
                evidence TEXT NOT NULL, target TEXT, fingerprint TEXT, published TEXT);
            CREATE TABLE IF NOT EXISTS preventative_receipts(
                id TEXT PRIMARY KEY, started TEXT NOT NULL, finished TEXT, operation TEXT NOT NULL,
                state TEXT NOT NULL, original TEXT NOT NULL, source_hash TEXT NOT NULL,
                declaration TEXT NOT NULL, old_hash TEXT NOT NULL, new_hash TEXT NOT NULL,
                before_count INTEGER NOT NULL, after_count INTEGER, cleared INTEGER, added INTEGER,
                target TEXT, output_hash TEXT, trial_id TEXT, checked TEXT, source_status TEXT, output_status TEXT);
            CREATE TABLE IF NOT EXISTS build_signals(
                copy INTEGER NOT NULL REFERENCES copies ON DELETE CASCADE,
                tool TEXT NOT NULL, stage TEXT NOT NULL, category TEXT NOT NULL, signal TEXT NOT NULL,
                executable TEXT NOT NULL, prepared INTEGER NOT NULL, seen TEXT NOT NULL,
                PRIMARY KEY(copy,tool,stage,category,signal,executable,prepared));
            CREATE INDEX IF NOT EXISTS build_timeline ON build_trials(copy,started DESC);
            CREATE INDEX IF NOT EXISTS build_match ON build_trials(copy,signature,outcome);
            CREATE INDEX IF NOT EXISTS timeline ON events(copy,id);
        """)
        with db:
            yield db


def record(directory,report,action='Validated',receipt=None,*,track=False):
    """Only explicit tracking can insert a copy or update its trusted ZIP location."""
    if not track and not (directory/'migration-history.sqlite3').exists():
        return False
    if not report.identity or backup.directory(report.root)!=report.identity:
        raise ValueError('Restored folder changed. Validate again.')
    if directory.resolve().is_relative_to(report.root):
        raise ValueError('Choose a copy outside the application reports directory hierarchy.')
    identity = json.dumps(report.identity)
    key = str(report.root),report.digest,identity
    with database(directory) as db:
        db.execute('BEGIN IMMEDIATE')
        if track:
            db.execute("""INSERT INTO copies(root,digest,identity,archive) VALUES(?,?,?,?)
                          ON CONFLICT(root,digest,identity) DO UPDATE SET archive=excluded.archive""",
                       (*key,str(report.archive)))
        row = db.execute('SELECT id FROM copies WHERE root=? AND digest=? AND identity=?',key).fetchone()
        if not row:
            return False
        db.execute("UPDATE migration_health SET generation=generation+1,due=0 WHERE copy=?",(row[0],))
        integrity = 'Recovery review' if report.interrupted else report.integrity
        db.execute('INSERT INTO events(copy,stamp,action,integrity,matched,expected,receipt) VALUES(?,?,?,?,?,?,?)',
                   (row[0],report.checked,action,integrity,report.matched,report.expected,str(receipt or '')))
        return True


def forget(directory,key):
    with database(directory) as db:
        db.execute('DELETE FROM copies WHERE id=?',(key,))


def receipts(root,identity,digest,cancel):
    found,warnings = [],[]
    for folder in root.parent.iterdir():
        checkpoint(cancel)
        if not folder.name.startswith(journal.PREFIX) or folder==root:
            continue
        try:
            backup.directory(folder)
            for path in folder.iterdir():
                checkpoint(cancel)
                if not path.name.startswith(('completed-','reverted-')):
                    continue
                _,data = journal.read(path,closed=True)
                if (data['root']!=root.name or data.get('identity')!=list(identity)
                        or data.get('package')!=digest):
                    continue
                if (data.get('version')!=1 or type(data.get('undo')) is not bool
                        or not isinstance(data.get('changes'),list)
                        or not 1<=len(data['changes'])<=execution.LIMIT):
                    raise ValueError('Invalid receipt.')
                kind = 'Rollback' if data['undo'] else 'Repair'
                if path.name.startswith('reverted-'):
                    kind = 'Reversed '+kind.lower()
                stamp = datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(timespec='seconds')
                found.append(Receipt(path,stamp,kind,len(data['changes'])))
        except (OSError,ValueError,RecursionError,OverflowError):
            warnings.append('Unreadable or invalid sibling history · '+folder.name)
    return tuple(sorted(found,key=lambda r:r.stamp,reverse=True)),warnings


def dashboard(directory,progress=lambda msg:None,cancel=None,*,only=None):
    with database(directory) as db:
        rows = db.execute("""SELECT copies.* FROM copies JOIN events ON copies.id=events.copy
                             WHERE ? IS NULL OR copies.id=? GROUP BY copies.id ORDER BY MAX(events.id) DESC""",(only,only)).fetchall()
        events = {}
        for key,*values in db.execute("""SELECT copy,stamp,action,integrity,matched,expected,receipt
                                        FROM events WHERE ? IS NULL OR copy=? ORDER BY id DESC""",(only,only)):
            events.setdefault(key,[]).append(Event(*values))
    entries = []
    for i,(key,root,archive,digest,identity) in enumerate(rows,1):
        checkpoint(cancel)
        progress(f'Checking migration histories · {i:,} of {len(rows):,}')
        root,archive,identity = Path(root),Path(archive),tuple(json.loads(identity))
        pending,found,warnings = (),(),[]
        status = 'Available'
        try:
            if backup.directory(root)!=identity:
                status = 'Folder changed'
            else:
                pending = journal.discover(root,cancel)
                found,warnings = receipts(root,identity,digest,cancel)
                missing = {e.receipt for e in events[key] if e.receipt} - {str(r.path) for r in found}
                if missing:
                    warnings.append(f'{len(missing)} recorded receipt(s) unavailable')
                try:
                    backup.directory(archive.parent)
                    backup.checked(archive,False)
                except (OSError,ValueError):
                    status = 'ZIP unavailable'
                if pending and status=='Available':
                    status = 'Recovery review'
        except (OSError,ValueError):
            status = 'Unavailable'
        entries.append(Entry(key,root,archive,digest,identity,tuple(events[key]),status,
                             pending,found,tuple(warnings)))
    return tuple(entries)


def validate(entry,progress=lambda msg:None,cancel=None):
    if backup.directory(entry.root)!=entry.identity:
        raise ValueError('Project identity changed. Validate the new location separately.')
    report = validation.validate(entry.archive,entry.root,progress,cancel,fingerprint=entry.digest)
    if report.identity!=entry.identity:
        raise ValueError('Project changed during validation.')
    return report


def rollback(entry,receipt,progress=lambda msg:None,cancel=None):
    if receipt not in entry.candidates or entry.pending:
        raise ValueError('Choose a completed repair without pending recovery.')
    report = validate(entry,progress,cancel)
    if report.interrupted:
        raise ValueError('Pending operation detected. Refresh migration history first.')
    return execution.rollback_preview(report,receipt.path,progress,cancel)
