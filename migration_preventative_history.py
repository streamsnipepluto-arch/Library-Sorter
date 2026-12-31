"""Opt-in receipts for preventative trials and crash-safe ZIP publication checks."""
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from zipfile import BadZipFile
from zlib import error as CompressionError
from uuid import uuid4

from duplicates import Cancelled, checkpoint
import migration_history as history
import migration_import as importer
import migration_preventative_execution as repair
import project_backup as backup


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


@contextmanager
def exclusive(directory):
    # A separate SQLite lease is released by the OS on process death. Receipt
    # transactions can still commit independently while the lease is held.
    backup.directory(directory)
    with closing(sqlite3.connect(directory/'preventative-lease.sqlite3',timeout=0)) as lease:
        try:
            lease.execute('BEGIN IMMEDIATE')
        except sqlite3.OperationalError as exc:
            raise ValueError('A preventative operation is active or history is unavailable. Try again.') from exc
        yield


@dataclass(frozen=True)
class Receipt:
    id: str
    started: str
    finished: str | None
    operation: str
    state: str
    original: str
    source_hash: str
    declaration: str
    old_hash: str
    new_hash: str
    before_count: int
    after_count: int | None
    cleared: int | None
    added: int | None
    target: str | None
    output_hash: str | None
    trial_id: str | None
    checked: str | None
    source_status: str | None
    output_status: str | None

    @property
    def attention(self):
        return (not self.finished or self.state in ('Failed','Interrupted','Needs review')
                or self.source_status in ('Changed','Unavailable')
                or self.output_status in ('Changed','Unavailable'))


def timeline(directory,cancel=None):
    if not (directory/'migration-history.sqlite3').exists():
        return ()
    rows = []
    with history.database(directory) as db:
        for row in db.execute('SELECT * FROM preventative_receipts ORDER BY started DESC,rowid DESC'):
            checkpoint(cancel)
            rows.append(Receipt(*row))
    return tuple(rows)


def run(directory,trial,progress=lambda msg:None,cancel=None,*,approved=False,parent=None,passed=None):
    if directory is None:
        return repair.execute(trial,progress,cancel,approved=approved,parent=parent,passed=passed)
    if approved is not True or not repair.eligible(trial.item.step):
        raise ValueError('Review and approve the trial first.')
    if parent is not None and (not passed or passed.trial!=trial or not passed.improved):
        raise ValueError('A passing trial is required.')
    item = trial.item
    if any(directory.resolve().is_relative_to(p) for p in item.protected):
        raise ValueError('Keep local history outside protected folders.')
    token = uuid4().hex
    with exclusive(directory):
        with history.database(directory) as db:
            db.execute("""INSERT INTO preventative_receipts
                (id,started,operation,state,original,source_hash,declaration,old_hash,new_hash,before_count,trial_id)
                VALUES(?,?,?,'Running',?,?,?,?,?,?,?)""",
                (token,now(),'Save' if parent is not None else 'Trial',str(item.archive),item.digest,
                 item.name,trial.change.original,trial.change.digest,len(item.before),passed.receipt if passed else None))

        def ready(target,result):
            # Durable intent precedes the exclusive publish, including the *new*
            # ZIP digest. The disposable trial can have different timestamps.
            with history.database(directory) as db:
                updated = db.execute("""UPDATE preventative_receipts SET state='Check save',
                    target=?,output_hash=?,after_count=?,cleared=?,added=? WHERE id=? AND state='Running'""",
                    (str(target),result.digest,len(result.after),len(result.removed),len(result.added),token))
                if updated.rowcount!=1:
                    raise ValueError('Receipt changed before publication.')

        try:
            result = repair.execute(trial,progress,cancel,approved=True,parent=parent,passed=passed,on_ready=ready)
        except Exception as error:
            # Never assert publication failed after the durable handoff.
            with history.database(directory) as db:
                db.execute("""UPDATE preventative_receipts SET finished=?,state=?
                              WHERE id=? AND target IS NULL""",
                           (now(),'Cancelled' if isinstance(error,Cancelled) else 'Failed',token))
            raise
        state = 'Saved' if result.saved else 'Improved' if result.improved else 'Needs review'
        with history.database(directory) as db:
            db.execute("""UPDATE preventative_receipts SET finished=?,state=?,after_count=?,cleared=?,added=?
                          WHERE id=?""",(now(),state,len(result.after),len(result.removed),len(result.added),token))
        return replace(result,receipt=token)


def status(path,digest,progress,cancel):
    checkpoint(cancel)
    try:
        archive = Path(path)
        backup.directory(archive.parent)
        backup.checked(archive,False)
    except (OSError,ValueError):
        return 'Unavailable'
    try:
        actual,_,_ = importer.process(archive,progress,cancel)
        return 'Verified' if actual==digest else 'Changed'
    except (ValueError,BadZipFile,EOFError,OverflowError,CompressionError,RuntimeError):
        return 'Changed'
    except OSError:
        return 'Unavailable'


def current(db,receipt):
    row = db.execute('SELECT * FROM preventative_receipts WHERE id=?',(receipt.id,)).fetchone()
    if not row or Receipt(*row)!=receipt:
        raise ValueError('Receipt changed or forgotten. Refresh history.')


def reconcile(directory,receipt,progress=lambda msg:None,cancel=None):
    with exclusive(directory):
        with history.database(directory) as db:
            current(db,receipt)
        original = status(receipt.original,receipt.source_hash,progress,cancel)
        output = status(receipt.target,receipt.output_hash,progress,cancel) if receipt.target else None
        checkpoint(cancel)
        stamp = now()
        state,finished = receipt.state,receipt.finished
        if not finished:
            if not receipt.target:
                state,finished = 'Interrupted',stamp
            elif output=='Verified':
                state,finished = 'Recovered',stamp
            # Offline or changed ZIPs remain pending for a future check.
        with history.database(directory) as db:
            db.execute('BEGIN IMMEDIATE')
            current(db,receipt)
            db.execute("""UPDATE preventative_receipts SET state=?,finished=?,checked=?,source_status=?,
                          output_status=? WHERE id=?""",(state,finished,stamp,original,output,receipt.id))
        return replace(receipt,state=state,finished=finished,checked=stamp,source_status=original,output_status=output)


def forget(directory,receipt):
    with exclusive(directory),history.database(directory) as db:
        db.execute('BEGIN IMMEDIATE')
        current(db,receipt)
        db.execute('DELETE FROM preventative_receipts WHERE id=?',(receipt.id,))
