"""Local recovery requirements by exact recorded source. No implicit enrollment or cleanup."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import time

from duplicates import checkpoint
import project_backup as backup
import project_schedule as schedules
import recovery_drills as drills
import recovery_analytics as analytics
from recovery_readiness import local_records
from transfer_recovery import exclusive

DB = 'recovery-policies.sqlite3'


@dataclass(frozen=True)
class Policy:
    name: str
    hours: int
    days: int
    newest: int
    age: int
    minimum: int

    def __post_init__(self):
        if (not isinstance(self.name,str) or not self.name.isprintable() or not self.name
                or self.name!=self.name.strip() or len(self.name)>48):
            raise ValueError('Choose a policy name of 1–48 printable characters.')
        if (any(type(v) is not int for v in (self.hours,self.days,self.newest,self.age,self.minimum))
                or self.hours not in schedules.INTERVALS or self.days not in drills.INTERVALS
                or not 1<=self.newest<=100000 or not 0<=self.age<=36500 or not 0<=self.minimum<=75):
            raise ValueError('Check the policy intervals, retention and readiness requirements.')


PRESETS = (
    Policy('Mission-critical',1,1,30,90,75),
    Policy('Active development',6,7,10,45,65),
    Policy('Experimental',24,7,5,30,55),
    Policy('Dormant',168,30,5,90,60),
    Policy('Long-term archive',168,30,12,365,65),
)


@dataclass(frozen=True)
class Catalog:
    policies: tuple
    assignments: dict

    def get(self,source):
        name = self.assignments.get(str(source))
        return next((p for p in self.policies if p.name==name),None)


def load(directory):
    path = directory/DB
    try:
        path.stat()
    except FileNotFoundError:
        return Catalog(PRESETS,{})
    with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
        db.execute('BEGIN')
        policies = PRESETS+tuple(Policy(*row) for row in db.execute('SELECT * FROM profiles ORDER BY name'))
        assignments = dict(db.execute('SELECT source,name FROM assignments'))
    if (len({p.name.casefold() for p in policies})!=len(policies)
            or set(assignments.values())-{p.name for p in policies}):
        raise ValueError('Inconsistent recovery policy records. Check the local policy database.')
    return Catalog(policies,assignments)


def save(directory,previous,*,sources=(),assign=None,profile=None,remove=None,approved=False):
    """One confirmed batch assignment, profile save or unused profile removal."""
    sources = tuple(dict.fromkeys(sources))
    if approved is not True or sum((bool(sources),profile is not None,remove is not None))!=1:
        raise ValueError('Confirm a single policy operation.')
    with exclusive(directory):
        current = load(directory)
        if current!=previous:
            raise ValueError('Policies changed. Refresh and review the affected projects.')
        names = {p.name for p in current.policies}
        builtins = {p.name.casefold() for p in PRESETS}
        if sources:
            if assign is not None and assign not in names:
                raise ValueError('Unknown policy.')
            if any(not isinstance(s,str) or not Path(s).is_absolute() or '..' in Path(s).parts for s in sources):
                raise ValueError('Select absolute project paths.')
        elif profile is not None:
            if (not isinstance(profile,Policy) or profile.name.casefold() in builtins or
                    any(n!=profile.name and n.casefold()==profile.name.casefold() for n in names)):
                raise ValueError('Choose a unique custom policy name.')
        elif remove not in names or remove.casefold() in builtins or remove in current.assignments.values():
            raise ValueError('Only unused custom policies can be removed.')
        with closing(sqlite3.connect(directory/DB,timeout=1)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("""CREATE TABLE IF NOT EXISTS profiles(name TEXT PRIMARY KEY,hours INTEGER,
                days INTEGER,newest INTEGER,age INTEGER,minimum INTEGER)""")
            db.execute('CREATE TABLE IF NOT EXISTS assignments(source TEXT PRIMARY KEY,name TEXT NOT NULL)')
            if sources and assign is None:
                db.executemany('DELETE FROM assignments WHERE source=?',[(s,) for s in sources])
            elif sources:
                db.executemany('INSERT OR REPLACE INTO assignments VALUES(?,?)',[(s,assign) for s in sources])
            elif profile:
                db.execute('INSERT OR REPLACE INTO profiles VALUES(?,?,?,?,?,?)',
                           (profile.name,profile.hours,profile.days,profile.newest,profile.age,profile.minimum))
            else:
                db.execute('DELETE FROM profiles WHERE name=?',(remove,))


@dataclass(frozen=True)
class Project:
    source: str
    policy: Policy | None
    issues: tuple
    evidence: tuple

    @property
    def state(self):
        if not self.policy:
            return 'Unassigned'
        return 'Review' if self.issues else 'On target'


@dataclass(frozen=True)
class Report:
    catalog: Catalog
    projects: tuple
    warnings: tuple


def readiness(run,policy,now):
    if not run:
        return 'No drill receipt'
    if not run.current:
        return 'Check last drill and snapshot coverage'
    if not 0<=now-run.started<=policy.days*86400:
        return 'Drill evidence outside policy interval'
    if run.score is None or not 0<=run.score<=75:
        return 'Unknown readiness'
    if run.score<policy.minimum:
        return f'Readiness {run.score}/75 below {policy.minimum}/75'
    if run.status!='Passed':
        return 'Check drill warnings'
    return ''


def scan(directory,progress=lambda msg:None,cancel=None,*,extra=()):
    checkpoint(cancel)
    now = time.time()
    catalog = load(directory)
    known,warnings = local_records(directory,cancel)
    backups = {r['source']:r for r in schedules.records(directory)}
    rules = {}
    for rule in drills.rules(directory):
        rules.setdefault(rule['source'],[]).append(rule)
    results = {r.key:r for r in analytics.scan(directory,progress,cancel,now=now)}
    projects = []
    for source in set(known)|set(catalog.assignments)|set(backups)|set(rules)|set(extra):
        checkpoint(cancel)
        p = catalog.get(source)
        issues,lines = [],[]
        b = backups.get(source)
        if b:
            lines.append(f"Backup · {schedules.INTERVALS[b['hours']]} · {b['status']} · {b['destination']}")
            if b['paused']:
                issues.append('Backup paused')
            if p and b['hours']>p.hours:
                issues.append('Backup interval too long')
            if b['status'] not in ('Snapshot verified','Unchanged · verified'):
                issues.append('Check backup result')
            elif p and not 0<=now-b['checked']<=p.hours*3600:
                issues.append('Backup verification overdue')
        else:
            issues.append('No backup schedule')
        enrolled = rules.get(source,[])
        if not enrolled:
            issues.append('No recovery drill')
        elif b and not any(r['vault']==str(Path(b['destination'])/backup.VAULT) for r in enrolled):
            issues.append('Backup vault has no matching drill')
        for r in enrolled:
            outcome = results.get(r['id'])
            last = outcome.attempts[-1] if outcome and outcome.attempts else None
            score = f'{last.score}/75' if last and last.score is not None else 'unscored'
            lines.append(f"Drill · {drills.INTERVALS[r['days']]} · {r['status'] or 'Pending'} · {score} · {r['vault']}")
            if r['paused']:
                issues.append('Drill paused')
            if p:
                if r['days']>p.days:
                    issues.append('Drill interval too long')
                reason = readiness(last,p,now)
                if reason:
                    issues.append(reason)
        projects.append(Project(source,p,tuple(dict.fromkeys(issues)),tuple(lines)))
    projects.sort(key=lambda r:(('Review','Unassigned','On target').index(r.state),r.source.casefold()))
    return Report(catalog,tuple(projects),tuple(warnings))
