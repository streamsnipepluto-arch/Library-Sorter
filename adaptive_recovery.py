"""Review-only scheduling proposals. Applying one approval rechecks the underlying evidence."""
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
import shutil
import sqlite3
import time
from uuid import uuid4

import adaptive_performance as performance
import backup_dashboard
from duplicates import checkpoint
import project_backup as backup
import project_schedule as schedules
import recovery_analytics as analytics
import recovery_drills as drills
import recovery_policies as policies

DAY = 86400
RESERVE = 256*1024**2


@dataclass(frozen=True)
class Activity:
    changes: int = 0
    quiet: bool = False
    note: str = 'No recent complete registry scan'


def activity(directory,now,cancel):
    path = directory/'project-registry.sqlite3'
    result = {}
    if not path.is_file():
        return result
    try:
        with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
            for mount,rel,name,state,status,first,last,edits,recent in db.execute("""
                SELECT r.mount,r.rel,p.path,p.state,r.status,p.first_seen,p.last_seen,
                    SUM(CASE WHEN e.action='Modified' AND e.stamp>=? THEN 1 ELSE 0 END),
                    MAX(e.stamp)
                FROM projects p JOIN roots r ON r.id=p.root LEFT JOIN events e ON e.project=p.id
                GROUP BY p.id""",((now-7*DAY)*10**9,)):
                checkpoint(cancel)
                key = str(Path(mount)/rel/name)
                if key in result or status!='Complete' or state=='Missing' or not recent or not (
                        first<=recent<=last<=now*10**9 and last>=(now-7*DAY)*10**9):
                    result[key] = Activity()
                    continue
                quiet = recent<=(now-30*DAY)*10**9
                result[key] = Activity(edits,quiet,f'{edits} registry changes in 7 days'+
                                       (' · quiet for 30 days' if quiet else ''))
    except sqlite3.Error:
        return {}
    return result


@dataclass(frozen=True)
class Plan:
    kind: str
    key: int
    generation: object
    source: str
    vault: str
    current: int
    target: int
    due: int
    state: str
    reasons: tuple
    free: int | None = field(default=None,compare=False)
    needed: int | None = None

    def interval(self,value):
        return (drills.INTERVALS if self.kind=='Drill' else schedules.INTERVALS)[value]

    @property
    def actionable(self):
        return self.state in ('Increase','Reduce')


def recommend(kind,current,active,outlook,editing,policy=None,now=None):
    """Absolute targets prevent repeated approvals from ratcheting the same finding."""
    history = outlook.attempts if outlook else ()
    times = [r.elapsed for r in history if r.restored and r.elapsed is not None]
    heavy = editing or (len(times)>=3 and median(times[-3:])>=600)
    notes = [active.note]
    if outlook:
        notes.extend(outlook.signals)
    if heavy:
        notes.append('Editing mode or median drill time of at least 10 minutes')
    target = current
    if kind=='Backup':
        if active.changes or (outlook and outlook.priority in ('Act now','Review')):
            target = min(current,6 if active.changes>=3 and not heavy else 24)
            notes.append('Preserve frequent edits and limit exposure between snapshots.')
    elif outlook:
        if outlook.priority in ('Act now','Review') or active.changes:
            urgent = outlook.priority in ('Act now','Review') or active.changes>=3
            target = min(current,1 if urgent and not heavy else 7)
            notes.append('Check recovery more often while evidence is changing.')
        elif (outlook.priority=='Stable' and active.quiet and current<30 and len(outlook.sample)>=8
              and len({r.started//DAY for r in outlook.sample})>=7
              and outlook.sample[-1].started-outlook.sample[0].started>=7*current*DAY
              and all(r.current and r.status=='Passed' and not r.regressed for r in history)):
            target = 7 if current==1 else 30
            notes.append('At least eight clean passes across seven dates. A longer interval delays detection of damage.')
    if policy:
        limit = policy.hours if kind=='Backup' else policy.days
        units = schedules.INTERVALS if kind=='Backup' else drills.INTERVALS
        notes.append(f'{policy.name} · maximum interval {units[limit]} · target {policy.minimum}/75')
        target = min(limit,target)
        if kind=='Drill':
            reason = policies.readiness(history[-1] if history else None,policy,now if now is not None else time.time())
            if reason:
                notes.append(reason)
                target = min(target,current)
                if history:
                    target = min(target,7 if heavy else 1)
        if target<=current:
            notes = [n for n in notes if not n.startswith('At least eight clean passes')]
    if current==target:
        notes.append('Keep the current interval. No supported change is justified.')
    return target,tuple(notes)


def scan(directory,progress=lambda msg:None,cancel=None,*,sources=None):
    now = time.time()
    catalog = policies.load(directory)
    active = activity(directory,now,cancel)
    editing = performance.load(directory)=='Editing'
    rules = drills.rules(directory)
    by_id = {r.key:r for r in analytics.scan(directory,progress,cancel,now=now)}
    by_location = {(r.source,r.vault):r for r in by_id.values()}
    cache,rows = {},[]

    def inspect(kind,rule):
        checkpoint(cancel)
        drill = kind=='Drill'
        src = rule['source']
        vault = Path(rule['vault']) if drill else Path(rule['destination'])/backup.VAULT
        current = rule['days' if drill else 'hours']
        outlook = by_location.get((src,str(vault)))
        def plan(state,notes,target=current,free=None,needed=None):
            return Plan(kind,rule['id'],rule['generation'],src,str(vault),current,target,
                        rule['due'],state,notes,free,needed)

        if rule['paused']:
            return plan('Paused',('Resume manually after reviewing the last result.',))
        if drill and (not outlook or outlook.key!=rule['id']):
            return plan('Hold',('Drill enrollment changed. Refresh the report.',))
        if not drill and rule['status'] not in ('Snapshot verified','Unchanged · verified'):
            return plan('Hold',(rule['status'],'Check the last backup before retiming.'))
        if outlook and any(s in outlook.signals for s in ('Clock inconsistency','Unknown result','Incomplete drill')):
            return plan('Hold',outlook.signals)
        progress('Checking scheduled storage')
        expected = rule['vault_id' if drill else 'vault']
        if schedules.identity(backup.directory(vault))!=expected:
            raise ValueError
        if drill:
            folder = Path(rule['scratch'])
            if schedules.identity(backup.directory(folder))!=rule['scratch_id'] or any(folder.iterdir()):
                return plan('Hold',('Check scratch identity and remove any leftover private data manually.',))
        else:
            folder = vault
            if schedules.identity(backup.roots(Path(src),vault.parent))!=rule['identities']:
                raise ValueError
        if vault not in cache:
            grouped = {}
            for snapshot in backup_dashboard.scan(vault,progress,cancel).snapshots:
                grouped.setdefault(snapshot.source,[]).append(snapshot)
            cache[vault] = grouped
        matches = cache[vault].get(src,[])
        if '' in cache[vault]:
            return plan('Hold',('Unreadable snapshot index. Check the vault before changing timing.',))
        if not matches or matches[0].issue or not matches[0].created or matches[0].created.timestamp()>now+1:
            return plan('Hold',('Check the latest snapshot, clock and vault integrity before retiming.',))
        if not drill and not any(s.index.name==rule['filename'] and not s.issue for s in matches):
            return plan('Hold',('Scheduled snapshot unavailable. Review the backup schedule.',))
        free = shutil.disk_usage(folder).free
        needed = max(s.size for s in matches)+RESERVE
        if free<needed:
            return plan('Hold',('Insufficient free space for the storage estimate.',),free=free,needed=needed)
        target,notes = recommend(kind,current,active.get(src,Activity()),outlook,editing,catalog.get(src),now)
        state = 'Increase' if target<current else 'Reduce' if target>current else 'Keep'
        return plan(state,notes,target,free,needed)

    for kind,group in [('Drill',rules),('Backup',schedules.records(directory))]:
        for rule in group:
            if sources is not None and rule["source"] not in sources:
                continue
            try:
                rows.append(inspect(kind,rule))
            except (OSError,ValueError,OverflowError):
                drill = kind=='Drill'
                current = rule['days' if drill else 'hours']
                vault = rule['vault'] if drill else str(Path(rule['destination'])/backup.VAULT)
                rows.append(Plan(kind,rule['id'],rule['generation'],rule['source'],vault,current,current,
                                 rule['due'],'Hold',('Storage unavailable or identity changed. Reconnect and verify.',)))
    checkpoint(cancel)
    order = ('Increase','Hold','Reduce','Keep','Paused')
    return tuple(sorted(rows,key=lambda r:(order.index(r.state),r.source.casefold(),r.kind)))


def apply(directory,proposal,progress=lambda msg:None,cancel=None,*,approved=False):
    if approved is not True or not proposal.actionable:
        raise ValueError('Explicit approval of one interval change is required.')
    with drills.exclusive(directory):
        return _commit(directory,proposal,progress,cancel)


def _commit(directory,proposal,progress,cancel):
    fresh = scan(directory,progress,cancel)
    if proposal not in fresh:
        raise ValueError('Evidence or timing changed. Refresh and review the schedule again.')
    checkpoint(cancel)
    now = int(time.time())
    key = proposal.key,proposal.generation,proposal.current
    if proposal.kind=='Drill':
        with drills.database(directory) as db:
            result = db.execute("""UPDATE drills SET days=?,due=MIN(due,?),generation=generation+1
                WHERE id=? AND generation=? AND days=? AND paused=0""",
                (proposal.target,now+proposal.target*DAY,*key))
            if not result.rowcount:
                raise ValueError('Drill schedule changed. Refresh.')
    else:
        with schedules.database(directory) as db:
            result = db.execute("""UPDATE schedules SET hours=?,due=MIN(due,?),generation=?
                WHERE id=? AND generation=? AND hours=? AND paused=0""",
                (proposal.target,now+proposal.target*3600,uuid4().hex,*key))
            if not result.rowcount:
                raise ValueError('Backup schedule changed. Refresh.')
    return proposal
