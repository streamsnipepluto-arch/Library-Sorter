"""Read-only migration checks with persistent opt-in schedules and latest alerts."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import sqlite3
import threading
import time
import zipfile
import zlib

from duplicates import Cancelled, checkpoint
import migration_history as history
import migration_execution as execution
import migration_journal as journal

INTERVALS = {'Off':0,'Hourly':60,'Daily':1440,'Weekly':10080}


@dataclass(frozen=True)
class Health:
    minutes: int = 0
    generation: int = 0
    checked: int = 0
    due: int = 0
    status: str = 'Unchecked'
    detail: str = ''
    signature: str = ''
    alert: int = 0


def snapshot(directory):
    if not (directory/'migration-history.sqlite3').is_file():
        return {}
    with history.database(directory) as db:
        return {key:Health(*values) for key,*values in db.execute('SELECT * FROM migration_health')}


def configure(directory,key,minutes):
    if minutes not in INTERVALS.values():
        raise ValueError('Unsupported health interval.')
    with history.database(directory) as db:
        db.execute("""INSERT INTO migration_health(copy,minutes,generation) VALUES(?,?,1)
                      ON CONFLICT(copy) DO UPDATE SET minutes=excluded.minutes,
                      generation=generation+1,due=0""",(key,minutes))


def acknowledge(directory,key,token):
    with history.database(directory) as db:
        db.execute('UPDATE migration_health SET alert=0 WHERE copy=? AND alert=?',(key,token))


def evidence(entry,cancel):
    """Check retained repair preimages without treating history as permission to restore."""
    for receipt in entry.candidates:
        checkpoint(cancel)
        try:
            _,data = journal.read(receipt.path,closed=True)
            if (data['root']!=entry.root.name or data['package']!=entry.digest
                    or data['identity']!=list(entry.identity) or data['undo'] is not False
                    or len(data['changes'])!=receipt.count):
                raise ValueError
            for item in data['changes']:
                checkpoint(cancel)
                name = item['name']
                execution.importer.validate_name(name)
                before = execution.saved_version(item['before'])
                after = execution.saved_version(item['after'])
                if not after:
                    raise ValueError
                if before:
                    execution.expect(receipt.path.parent/'before',name,before,cancel)
                if execution.version(entry.root,name,cancel) not in (before,after):
                    raise ValueError
        except (KeyError,TypeError,ValueError,OSError,RecursionError):
            yield receipt.path.parent.name


def inspect(entry,progress,cancel):
    issues = []
    keys = []
    def add(status,action,values=()):
        issues.append((status,action))
        keys.extend(values)

    if entry.pending:
        add('Interrupted','Revalidate for recovery and inspect pending work.',map(str,entry.pending))
    if entry.status not in ('Available','Recovery review'):
        add(entry.status,'Reconnect the original folder and ZIP. Validate replacement locations separately.')
    if entry.warnings:
        add('Receipt review','Inspect unavailable or unreadable recovery receipts.',entry.warnings)
    if entry.status in ('Available','Recovery review'):
        try:
            report = history.validate(entry,progress,cancel)
        except (OSError,ValueError,zipfile.BadZipFile,zlib.error,EOFError,RuntimeError):
            add('Validation failed','Check ZIP integrity, folder access and fingerprint. Revalidate before repair.')
        else:
            if report.interrupted and not entry.pending:
                add('Interrupted','Refresh and review pending recovery.',map(str,report.interrupted))
            counts = Counter(f.state for f in report.issues)
            if counts:
                summary = ', '.join(f'{n:,} {state.lower()}' for state,n in sorted(counts.items()))
                add('Files differ' if set(counts)!={'Extra'} else 'Additions',
                    summary+'. Revalidate to inspect individual paths.',
                    sorted(f.state+' '+f.name for f in report.issues))
            progress('Checking repair backups and current versions')
            stale = sorted(evidence(entry,cancel))
            if stale:
                add('Backup review',f'{len(stale)} stale or damaged repair record(s). Check rollback before relying on backups.',stale)
    if not issues:
        return 'Healthy','Package and project files matched. Build and dependencies unchecked.',''
    detail = '\n'.join(text for _,text in issues)
    signature = sha256(repr((issues,sorted(keys))).encode()).hexdigest()
    return issues[0][0],detail,signature


def check(directory,key,progress=lambda msg:None,cancel=None,*,rule=None,now=None):
    checkpoint(cancel)
    with history.database(directory) as db:
        db.execute('INSERT OR IGNORE INTO migration_health(copy,generation) SELECT id,1 FROM copies WHERE id=?',(key,))
        row = db.execute('SELECT * FROM migration_health WHERE copy=?',(key,)).fetchone()
    if not row:
        return False
    old = Health(*row[1:])
    if rule is not None and (not old.minutes or rule!=old.generation):
        return False
    entries = history.dashboard(directory,progress,cancel,only=key)
    if not entries:
        return False
    status,detail,signature = inspect(entries[0],progress,cancel)
    stamp = int(time.time()) if now is None else now
    due = stamp+old.minutes*60 if old.minutes else 0
    changed = bool(signature and signature!=old.signature)
    with history.database(directory) as db:
        checkpoint(cancel)
        # Concurrent acknowledgements survive identical checks. A new finding gets a new token.
        updated = db.execute("""UPDATE migration_health SET generation=generation+1,checked=?,due=?,
            status=?,detail=?,alert=CASE WHEN ?='' THEN 0 WHEN signature<>? THEN generation+1 ELSE alert END,
            signature=? WHERE copy=? AND generation=?""",
            (stamp,due,status,detail,signature,signature,signature,key,old.generation))
        return bool(updated.rowcount and changed)


class Monitor:
    def __init__(self,directory):
        self.directory = directory
        self.thread = None
        self.stop = threading.Event()
        self.retry = 0
        self.reload()

    def reload(self):
        self.error = ''
        try:
            self.states = snapshot(self.directory)
        except (OSError,sqlite3.Error):
            self.states = {}
            self.error = 'Migration history unavailable'
        self.pending = sum(bool(v.alert) for v in self.states.values())

    def interrupt(self):
        self.stop.set()

    def _run(self,key,rule):
        try:
            self.notify = check(self.directory,key,cancel=self.stop,rule=rule)
        except Cancelled:
            pass
        except Exception:
            self.failed = True

    def tick(self,busy=False,now=None):
        now = int(time.time()) if now is None else now
        if self.thread is not None:
            if self.thread.is_alive():
                if busy:
                    self.interrupt()
                return
            self.thread.join()
            self.thread = None
            self.reload()
            if self.failed:
                self.retry = now+300
                self.error = 'Migration check incomplete'
                return self.error
            if self.notify and self.pending:
                noun = 'alert' if self.pending==1 else 'alerts'
                return f'{self.pending:,} migration {noun} · open Storage'
            return
        if busy or now<self.retry:
            return
        if self.error:
            self.retry = now+60
            self.reload()
        due = [(v.due,k) for k,v in self.states.items() if v.minutes and v.due<=now]
        if not due:
            return
        _,key = min(due)
        self.stop = threading.Event()
        self.failed = self.notify = False
        self.thread = threading.Thread(target=self._run,args=(key,self.states[key].generation),
                                       daemon=True,name='Migration health')
        self.thread.start()
