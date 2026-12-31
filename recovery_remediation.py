"""Local plan reviews only. No project writes, enrollment, restores or schedule changes."""
from contextlib import closing
from dataclasses import dataclass, replace
import json
import sqlite3
import time

import adaptive_recovery as adaptive
import recovery_drift as drift
import recovery_policies as policies
from duplicates import checkpoint

DB = 'recovery-plan-reviews.sqlite3'


@dataclass(frozen=True)
class Plan:
    source: str
    policy: policies.Policy
    priority: str
    gaps: tuple
    steps: tuple
    holds: tuple
    storage: tuple
    approved: bool = False

    @property
    def state(self):
        if self.holds:
            return 'Blocked'
        return 'Approved' if self.approved else 'Pending'

    def signature(self):
        # Free bytes fluctuate during a review. Crossing the limit changes the hold.
        return json.dumps([self.source,vars(self.policy),self.priority,self.gaps,self.steps,self.holds,
                           [vars(r) | {'free':None} for r in self.storage]],sort_keys=True)


def build(findings,storage):
    first = findings[0]
    policy = policies.Policy(*json.loads(first.profile))
    codes = {f.code for f in findings}
    gaps = tuple(sorted((f.code,f.detail,f.first,f.episode) for f in findings))
    steps,holds = [],[]
    for kind,limit,units in [('Backup',policy.hours,adaptive.schedules.INTERVALS),
                             ('Drill',policy.days,adaptive.drills.INTERVALS)]:
        rules = [r for r in storage if r.kind==kind]
        missing = 'No backup schedule' if kind=='Backup' else 'No recovery drill'
        mismatch = kind=='Drill' and 'Backup vault has no matching drill' in codes
        if missing in codes or mismatch or not rules:
            holds.append(f'{kind} · Select and verify storage before enrollment.')
            steps.append(('Choose a destination and enroll backups' if kind=='Backup' else
                          'Enroll a drill for the backup vault with empty private scratch space')
                         +f' · {units[limit]} or faster.')
        for rule in rules:
            if rule.state in ('Hold','Paused') or rule.needed is None or rule.free is None:
                reason = ' '.join(rule.reasons) if rule.state in ('Hold','Paused') else 'Verify available space.'
                holds.append(f'{kind} · {rule.vault} · {reason}')
                steps.append(f'Review {kind.lower()} prerequisites for {rule.vault} before continuing.')
            if rule.current>limit:
                target = min(limit,rule.target)
                steps.append(f'{kind} · {rule.interval(rule.current)} → {rule.interval(target)}'
                             +f' via Adaptive scheduling · {rule.vault}')
        if kind=='Backup':
            if 'Check backup result' in codes or 'Backup verification overdue' in codes:
                steps.append('Review the last backup result and verify a fresh snapshot.')
            steps.append('Confirm a verified snapshot exists before running any drill.')
        else:
            if 'Low readiness' in codes:
                steps.append('Review the readiness assessment and correct the failed checks.')
            steps.append(f'Run a recovery drill for each enrolled vault. Require a pass at {policy.minimum}/75 or higher.')
    steps.append('Run Compliance again and review any remaining findings.')
    return Plan(first.source,policy,first.priority,gaps,tuple(steps),tuple(holds),tuple(storage))


def _scan(directory,progress,cancel):
    report = policies.scan(directory,progress,cancel)
    if report.warnings:
        raise ValueError('Cannot plan with incomplete coverage. '+' '.join(report.warnings))
    check = drift.record(directory,report,int(time.time()),cancel)
    grouped = {}
    for finding in check.active:
        grouped.setdefault(finding.source,[]).append(finding)
    if not grouped:
        return ()
    storage = {src:[] for src in grouped}
    for row in adaptive.scan(directory,progress,cancel,sources=set(grouped)):
        storage[row.source].append(row)
    plans = []
    for src,findings in grouped.items():
        checkpoint(cancel)
        plans.append(build(findings,sorted(storage[src],key=lambda r:(r.kind,r.vault,r.key))))
    return tuple(plans)


def scan(directory,progress=lambda msg:None,cancel=None):
    with policies.exclusive(directory):
        plans = _scan(directory,progress,cancel)
        path = directory/DB
        if not path.exists():
            return plans
        with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True)) as db:
            reviews = dict(db.execute('SELECT source,signature FROM reviews'))
        return tuple(replace(p,approved=not p.holds and reviews.get(p.source)==p.signature()) for p in plans)


def review(directory,plan,decision,progress=lambda msg:None,cancel=None,*,confirmed=False):
    if confirmed is not True or type(decision) is not bool or plan.holds or decision==plan.approved:
        raise ValueError('Confirm an available review action.')
    with policies.exclusive(directory):
        fresh = next((p for p in _scan(directory,progress,cancel) if p.source==plan.source),None)
        if not fresh or fresh.holds or fresh.signature()!=plan.signature():
            raise ValueError('Plan changed. Refresh and review the current findings.')
        checkpoint(cancel)
        with closing(sqlite3.connect(directory/DB)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS reviews(source TEXT PRIMARY KEY, signature TEXT, reviewed INTEGER)')
            row = db.execute('SELECT signature FROM reviews WHERE source=?',(plan.source,)).fetchone()
            if bool(row and row[0]==fresh.signature())!=plan.approved:
                raise ValueError('Review changed. Refresh the plan.')
            if decision:
                db.execute('INSERT OR REPLACE INTO reviews VALUES(?,?,?)',(plan.source,fresh.signature(),int(time.time())))
            else:
                db.execute('DELETE FROM reviews WHERE source=?',(plan.source,))
            checkpoint(cancel)
    return replace(fresh,approved=decision)
