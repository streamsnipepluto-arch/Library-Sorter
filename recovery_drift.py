"""Track observed policy gaps locally, without scheduling or repairing projects."""
from contextlib import closing
from dataclasses import astuple, dataclass
import json
import sqlite3
import time

from duplicates import checkpoint
import recovery_policies as policies

DB = 'recovery-drift.sqlite3'
FLAG = 'recovery-drift.enabled'
TASK = 'Recovery policy check'
HOUR = 3600
ACTIONS = {
    'No backup schedule': 'Choose a backup destination and enroll the project in Backup schedules.',
    'Backup paused': 'Check the backup destination before resuming the schedule.',
    'Check backup result': 'Review the last backup result and verify a fresh snapshot.',
    'Backup verification overdue': 'Check available storage and run a backup verification.',
    'No recovery drill': 'Enroll the backup vault in Recovery drills.',
    'Backup vault has no matching drill': 'Add a drill for the current backup destination.',
    'Drill paused': 'Check scratch space and review the paused recovery drill.',
    'Low readiness': 'Review the readiness findings, correct gaps and repeat the drill.',
    'Backup interval too long': 'Review the backup interval in Adaptive scheduling.',
    'Drill interval too long': 'Review the drill interval in Adaptive scheduling.',
}


@dataclass(frozen=True)
class Finding:
    source: str
    profile: str
    code: str
    detail: str
    first: int
    last: int
    checks: int
    ended: int | None
    outcome: str
    episode: int = 0

    @property
    def policy(self):
        return json.loads(self.profile)[0]

    @property
    def priority(self):
        if self.code in ('No backup schedule','Backup paused','Check backup result','Backup verification overdue'):
            return 'Critical'
        if self.last-self.first>=86400 or self.policy=='Mission-critical' or self.code=='Low readiness':
            return 'High'
        return 'Review'

    @property
    def action(self):
        return ACTIONS.get(self.code,'Inspect the latest drill receipt and run a fresh recovery drill.')


@dataclass(frozen=True)
class Check:
    observed: int
    assigned: int
    active: tuple
    history: tuple
    new: int
    warnings: tuple


def monitor(directory,enabled):
    flag = directory/FLAG
    if enabled:
        flag.touch()
    else:
        flag.unlink(missing_ok=True)


def check(directory,progress=lambda msg:None,cancel=None):
    with policies.exclusive(directory):
        report = policies.scan(directory,progress,cancel)
        return record(directory,report,int(time.time()),cancel)


def record(directory,report,now,cancel=None):
    checkpoint(cancel)
    profiles = {}
    current = {}
    for project in report.projects:
        if not project.policy:
            continue
        profile = json.dumps(astuple(project.policy))
        profiles[project.source] = profile
        for issue in project.issues:
            code = 'Low readiness' if issue.startswith('Readiness ') else issue
            current.setdefault((project.source,profile,code),[]).append(issue)
    if set(profiles)!=set(report.catalog.assignments):
        raise ValueError('Incomplete policy coverage. Check the project assignments.')
    with closing(sqlite3.connect(directory/DB,timeout=1)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("""CREATE TABLE IF NOT EXISTS findings(
            source TEXT,profile TEXT,code TEXT,detail TEXT,first INTEGER,last INTEGER,
            checks INTEGER,ended INTEGER,outcome TEXT)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS active ON findings(source,profile,code)
                      WHERE ended IS NULL""")
        db.execute('CREATE TABLE IF NOT EXISTS clock(id INTEGER PRIMARY KEY, observed INTEGER)')
        observed = db.execute('SELECT observed FROM clock WHERE id=1').fetchone()
        previous = observed[0] if observed else 0
        if now<previous:
            raise ValueError('Clock moved backwards. Check system time before recording drift.')
        new = 0
        if not report.warnings:
            for rowid,src,profile,code in db.execute(
                    'SELECT rowid,source,profile,code FROM findings WHERE ended IS NULL').fetchall():
                checkpoint(cancel)
                detail = current.pop((src,profile,code),None)
                if detail:
                    db.execute('UPDATE findings SET last=?,checks=checks+1,detail=? WHERE rowid=?',
                               (now,' · '.join(detail),rowid))
                else:
                    outcome = ('Unassigned' if src not in profiles else
                               'Policy changed' if profiles[src]!=profile else 'Cleared')
                    db.execute('UPDATE findings SET ended=?,outcome=? WHERE rowid=?',(now,outcome,rowid))
            new = len(current)
            db.executemany("INSERT INTO findings VALUES(?,?,?,?,?,?,1,NULL,'Open')",
                           [(*key,' · '.join(details),now,now) for key,details in current.items()])
            db.execute('INSERT OR REPLACE INTO clock VALUES(1,?)',(now,))
            previous = now
            db.execute("""DELETE FROM findings WHERE rowid IN (SELECT rowid FROM findings
                WHERE ended IS NOT NULL ORDER BY ended DESC,rowid DESC LIMIT -1 OFFSET 2000)""")
        active = [Finding(*r) for r in db.execute('SELECT *,rowid FROM findings WHERE ended IS NULL')]
        active.sort(key=lambda f:(('Critical','High','Review').index(f.priority),f.first,f.source,f.code))
        history = tuple(Finding(*r) for r in db.execute(
            'SELECT *,rowid FROM findings WHERE ended IS NOT NULL ORDER BY ended DESC,rowid DESC'))
        checkpoint(cancel)
        return Check(previous,len(profiles),tuple(active),history,new,report.warnings)
