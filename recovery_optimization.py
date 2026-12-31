"""Policy-level timing analysis. Only explicit, unassigned copies can be saved."""
from collections import defaultdict
from dataclasses import astuple, dataclass, replace
import json

import adaptive_recovery as adaptive
import recovery_effectiveness as effectiveness
import recovery_policies as policies
from duplicates import checkpoint


@dataclass(frozen=True)
class Advice:
    kind: str
    limit: int
    suggested: int
    assessed: int
    cleared: int
    recurring: int
    persistent: int
    excluded: int
    reason: str


@dataclass(frozen=True)
class Group:
    policy: policies.Policy
    sources: tuple
    rules: tuple
    backup: Advice
    drill: Advice


@dataclass(frozen=True)
class Report:
    catalog: policies.Catalog
    groups: tuple


@dataclass(frozen=True)
class Impact:
    candidate: policies.Policy
    changes: tuple
    blocked: tuple
    extra_backups: float
    extra_drills: float
    relaxed: tuple


def _blocked(r):
    return r.state in ('Paused','Hold') or r.free is None or r.needed is None or r.free<r.needed


def _advise(policy,sources,rules,outcomes,kind):
    backup = kind=='Backup'
    limit = policy.hours if backup else policy.days
    units = adaptive.schedules.INTERVALS if backup else adaptive.drills.INTERVALS
    relevant = [r for r in rules if r.kind==kind]
    history = [o for o in outcomes if o.receipt.kind==kind]
    matched = [o for o in history if o.finding and tuple(json.loads(o.finding.profile))==astuple(policy)]
    cleared,assessed,_ = effectiveness.metrics(matched)
    recurring = sum(o.state=='Recurring' for o in matched)
    persistent = sum(o.state=='Still open' for o in matched)
    excluded = len(history)-assessed
    latest = {}
    for o in sorted(history,key=lambda o:o.receipt.stamp):
        if o.finding is None or tuple(json.loads(o.finding.profile))==astuple(policy):
            latest[o.receipt.source] = o
    suggested = limit
    tighter = max((n for n in units if n<limit),default=None)
    support = {r.source for r in relevant if r.state=='Increase' and r.target<limit}
    if any(o.state in ('Recurring','Still open') for o in latest.values()):
        reason = 'Review repeated gaps, capacity and manual schedule edits before changing the policy.'
    elif set(sources)!={r.source for r in relevant} or any(_blocked(r) for r in relevant):
        reason = 'Resolve missing, paused or blocked schedules first.'
    elif any(r.current>limit for r in relevant):
        reason = 'Bring existing schedules within the current limit first.'
    elif any(o.state in ('Pending','Rolled back') for o in latest.values()):
        reason = 'Review pending checks or rollbacks before tightening this limit.'
    elif tighter and len(support)>=2 and len(support)*2>len(sources):
        suggested = tighter
        reason = f'{len(support)} of {len(sources)} projects have adaptive recommendations for faster checks.'
    elif not assessed:
        reason = 'Limited evidence. Keep the current limit and collect follow-up checks.'
    else:
        reason = 'Keep this limit. No majority supports a shorter interval.'
    return Advice(kind,limit,suggested,assessed,cleared,recurring,persistent,excluded,reason)


def analyze(catalog,rules,outcomes,cancel=None):
    members,scheduled,history = defaultdict(list),defaultdict(list),defaultdict(list)
    for source,name in catalog.assignments.items():
        members[name].append(source)
    for r in rules:
        scheduled[catalog.assignments.get(r.source)].append(r)
    for o in outcomes:
        checkpoint(cancel)
        if catalog.assignments.get(o.receipt.source)==o.receipt.policy:
            history[o.receipt.policy].append(o)
    groups = []
    for policy in catalog.policies:
        checkpoint(cancel)
        name = policy.name
        if not members[name]:
            continue
        sources = tuple(sorted(members[name]))
        rows = tuple(sorted(scheduled[name],key=lambda r:(r.source,r.kind,r.vault)))
        advice = [_advise(policy,sources,rows,history[name],kind) for kind in ('Backup','Drill')]
        groups.append(Group(policy,sources,rows,*advice))
    groups.sort(key=lambda g:-sum(a.recurring+a.persistent for a in (g.backup,g.drill)))
    return Report(catalog,tuple(groups))


def scan(directory,progress=lambda msg:None,cancel=None):
    checkpoint(cancel)
    catalog = policies.load(directory)
    if not catalog.assignments:
        return Report(catalog,())
    outcomes = effectiveness.scan(directory,progress,cancel)
    rules = adaptive.scan(directory,progress,cancel,sources=set(catalog.assignments))
    if catalog!=policies.load(directory):
        raise ValueError('Assignments changed. Refresh the analysis.')
    return analyze(catalog,rules,outcomes,cancel)


def simulate(group,hours,days):
    candidate = replace(group.policy,hours=hours,days=days)
    changes,blocked,relaxed = [],[],[]
    extra = {'Backup':0.,'Drill':0.}
    seen = set()
    for r in group.rules:
        seen.add((r.source,r.kind))
        limit = hours if r.kind=='Backup' else days
        if _blocked(r):
            blocked.append((r.source,r.kind,r.vault,r.state))
        elif r.current>limit:
            changes.append((r,limit))
            period = 720 if r.kind=='Backup' else 30
            extra[r.kind] += period/limit-period/r.current
    for source in group.sources:
        for kind in extra:
            if (source,kind) not in seen:
                blocked.append((source,kind,'','Missing'))
    if hours>group.policy.hours:
        relaxed.append('Backup')
    if days>group.policy.days:
        relaxed.append('Drill')
    return Impact(candidate,tuple(changes),tuple(blocked),extra['Backup'],extra['Drill'],tuple(relaxed))


def save_copy(directory,report,group,hours,days,name,*,confirmed=False):
    if confirmed is not True or group not in report.groups or group.policy not in report.catalog.policies:
        raise ValueError('Review a current policy first.')
    candidate = replace(group.policy,hours=hours,days=days,name=name)
    if any(p.name.casefold()==name.casefold() for p in report.catalog.policies):
        raise ValueError('Choose a unique name for the copy.')
    policies.save(directory,report.catalog,profile=candidate,approved=True)
    return candidate
