"""Apply a single reviewed interval correction. Each schedule owns its atomic receipts."""
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from duplicates import checkpoint
import recovery_remediation as planner

adaptive = planner.adaptive
KINDS = {
    'Backup': (adaptive.schedules.DB,'schedules','hours',3600,adaptive.schedules.INTERVALS),
    'Drill': (adaptive.drills.DB,'drills','days',86400,adaptive.drills.INTERVALS),
}


@dataclass(frozen=True)
class Receipt:
    token: str
    stamp: int
    kind: str
    policy: str
    before: str
    after: str
    undo_of: str | None

    @property
    def source(self):
        return json.loads(self.before)['source']

    @property
    def vault(self):
        row = json.loads(self.before)
        return row['vault'] if self.kind=='Drill' else str(Path(row['destination'])/adaptive.backup.VAULT)

    @property
    def change(self):
        _,_,column,_,units = KINDS[self.kind]
        return ' → '.join(units[json.loads(row)[column]] for row in (self.before,self.after))


def actions(plan):
    if not plan.approved or plan.holds:
        return ()
    return tuple(r for r in plan.storage if r.state=='Increase'
                 and r.current>(plan.policy.hours if r.kind=='Backup' else plan.policy.days)
                 and r.target<r.current)


def _open(directory,kind):
    uri = (directory/KINDS[kind][0]).absolute().as_uri()+'?mode=rw'
    db = sqlite3.connect(uri,uri=True,timeout=1)
    db.row_factory = sqlite3.Row
    return db


def _read(db,kind,key):
    table = KINDS[kind][1]
    row = db.execute(f'SELECT * FROM {table} WHERE id=?',(key,)).fetchone()
    return dict(row) if row else None


def history(directory):
    receipts = []
    for kind,(filename,*_) in KINDS.items():
        if not (directory/filename).is_file():
            continue
        # Opening read/write lets SQLite recover interrupted transactions.
        with closing(_open(directory,kind)) as db:
            db.execute('BEGIN')
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='policy_receipts'").fetchone():
                continue
            for row in db.execute('SELECT * FROM policy_receipts ORDER BY rowid DESC'):
                item = Receipt(*row)
                after = json.loads(item.after)
                eligible = not item.undo_of and _read(db,kind,after['id'])==after
                receipts.append((item,eligible))
    return tuple(sorted(receipts,key=lambda pair:-pair[0].stamp))


def _write(db,kind,before,target,due,policy,undo_of,cancel,baseline=None):
    _,table,column,_,units = KINDS[kind]
    if before['paused'] or type(target) is not int or target not in units:
        raise ValueError('Invalid or paused schedule.')
    generation = uuid4().hex if kind=='Backup' else before['generation']+1
    after = dict(before,**{column:target,'due':due,'generation':generation})
    db.execute("""CREATE TABLE IF NOT EXISTS policy_receipts(
        token TEXT PRIMARY KEY, stamp INTEGER, kind TEXT, policy TEXT, before TEXT,
        after TEXT, undo_of TEXT UNIQUE)""")
    result = db.execute(f"""UPDATE {table} SET {column}=?, due=?, generation=?
        WHERE id=? AND generation=? AND paused=0""",
        (target,due,generation,before['id'],before['generation']))
    if result.rowcount!=1 or _read(db,kind,before['id'])!=after:
        raise ValueError('Schedule verification failed. Change cancelled.')
    receipt = Receipt(uuid4().hex,time.time_ns(),kind,policy,json.dumps(before),json.dumps(after),undo_of)
    db.execute('INSERT INTO policy_receipts VALUES(?,?,?,?,?,?,?)',tuple(vars(receipt).values()))
    if baseline:
        # Commit the exact drift episode with the change, including same-second checks.
        db.execute("""CREATE TABLE IF NOT EXISTS policy_baselines(
            token TEXT PRIMARY KEY, episode INTEGER, first INTEGER, profile TEXT, checks INTEGER)""")
        db.execute('INSERT INTO policy_baselines VALUES(?,?,?,?,?)',
                   (receipt.token,*baseline))
    checkpoint(cancel)
    return receipt


def _verify_rules(db,plan,kind):
    expected = {(r.kind,r.key):(r.generation,r.current,r.due,0) for r in plan.storage}
    actual = {}
    for name,(_,table,column,*_) in KINDS.items():
        schema = 'main' if name==kind else 'peer'
        for row in db.execute(f'SELECT * FROM {schema}.{table} WHERE source=?',(plan.source,)):
            actual[name,row['id']] = row['generation'],row[column],row['due'],row['paused']
    if expected!=actual:
        raise ValueError('Schedule changed. Refresh and review the plan.')


def execute(directory,plan,action,progress=lambda msg:None,cancel=None,*,confirmed=False):
    if confirmed is not True or action not in actions(plan):
        raise ValueError('Confirm one approved interval correction.')
    with planner.policies.exclusive(directory):
        fresh = next((p for p in planner._scan(directory,progress,cancel) if p.source==plan.source),None)
        if not fresh or fresh.holds or fresh.signature()!=plan.signature():
            raise ValueError('Plan changed. Refresh and review the plan.')
        with closing(sqlite3.connect((directory/planner.DB).absolute().as_uri()+'?mode=ro',uri=True)) as reviews:
            row = reviews.execute('SELECT signature FROM reviews WHERE source=?',(fresh.source,)).fetchone()
            if not row or row[0]!=fresh.signature():
                raise ValueError('Plan approval missing or withdrawn.')
        kind = action.kind
        gap, = [g for g in fresh.gaps if g[0]==kind+' interval too long']
        path = directory/planner.drift.DB
        with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True)) as evidence:
            baseline = evidence.execute("""SELECT rowid,first,profile,checks FROM findings
                WHERE rowid=? AND first=? AND source=? AND code=? AND ended IS NULL""",
                (gap[3],gap[2],fresh.source,gap[0])).fetchone()
            if not baseline:
                raise ValueError('Finding changed. Refresh and review the plan.')
        peer = 'Drill' if kind=='Backup' else 'Backup'
        checkpoint(cancel)
        with closing(_open(directory,kind)) as db,db:
            db.execute('ATTACH DATABASE ? AS peer',((directory/KINDS[peer][0]).absolute().as_uri()+'?mode=rw',))
            db.execute('BEGIN IMMEDIATE')
            _verify_rules(db,fresh,kind)
            before = _read(db,kind,action.key)
            due = min(before['due'],int(time.time())+action.target*KINDS[kind][3])
            return _write(db,kind,before,action.target,due,fresh.policy.name,None,cancel,baseline)


def rollback(directory,receipt,cancel=None,*,confirmed=False):
    if confirmed is not True or receipt.undo_of:
        raise ValueError('Confirm rollback of an original correction.')
    checkpoint(cancel)
    kind = receipt.kind
    with planner.policies.exclusive(directory),closing(_open(directory,kind)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT * FROM policy_receipts WHERE token=?',(receipt.token,)).fetchone()
        if not row or Receipt(*row)!=receipt:
            raise ValueError('Receipt changed or unavailable.')
        before,after = json.loads(receipt.before),json.loads(receipt.after)
        if _read(db,kind,after['id'])!=after:
            raise ValueError('Schedule changed since execution. Rollback refused.')
        return _write(db,kind,after,before[KINDS[kind][2]],before['due'],receipt.policy,receipt.token,cancel)
