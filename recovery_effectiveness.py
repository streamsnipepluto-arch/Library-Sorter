"""Read-only follow-up of project-level interval gaps after schedule changes."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from statistics import median
import sqlite3
import time

from duplicates import checkpoint
import recovery_drift as drift
import recovery_execution as execution

GUIDANCE = {
    'Cleared':'Keep the interval and confirm that scheduled work produces fresh evidence.',
    'Recurring':'Review manual schedule changes, vault coverage and available capacity before revising the policy.',
    'Still open':'Review all schedules for this project, including other vaults. Check interval limits again.',
    'Pending':'Run Compliance to capture a complete follow-up observation.',
    'Rolled back':'Review the rollback receipt and recheck protection before changing timing again.',
    'Policy changed':'Review the replacement policy and establish a new baseline.',
    'Unassigned':'Check whether this project should still have a policy.',
    'Unknown':'Evidence is missing or ambiguous. Review receipts and run Compliance.',
    'Superseded':'Follow the later change for this same project finding.',
}


@dataclass(frozen=True)
class Outcome:
    receipt: execution.Receipt
    state: str
    finding: drift.Finding | None = None
    recurrence: int | None = None
    rollback: execution.Receipt | None = None

    @property
    def elapsed(self):
        if self.state in ('Cleared','Recurring'):
            return self.finding.ended-self.receipt.stamp//10**9

    @property
    def guidance(self):
        return GUIDANCE[self.state]


def metrics(rows):
    delays = [r.elapsed for r in rows if r.elapsed is not None]
    assessed = len(delays)+sum(r.state=='Still open' for r in rows)
    cleared = sum(r.state=='Cleared' for r in rows)
    return cleared,assessed,median(delays) if delays else None


def _read(directory,filename):
    return sqlite3.connect((directory/filename).absolute().as_uri()+'?mode=ro',uri=True,timeout=1)


def _receipts(directory,cancel):
    items,baselines = [],{}
    for kind,(filename,*_) in execution.KINDS.items():
        if not (directory/filename).is_file():
            continue
        with closing(_read(directory,filename)) as db:
            db.execute('BEGIN')
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'policy_receipts' in tables:
                for row in db.execute('SELECT * FROM policy_receipts'):
                    checkpoint(cancel)
                    item = execution.Receipt(*row)
                    if item.kind!=kind:
                        raise ValueError('Receipt type does not match the schedule database.')
                    items.append(item)
            if 'policy_baselines' in tables:
                for token,*values in db.execute('SELECT token,episode,first,profile,checks FROM policy_baselines'):
                    baselines[token] = tuple(values)
    return items,baselines


def analyze(items,baselines,findings,now,cancel=None):
    groups = defaultdict(list)
    for f in findings:
        groups[f.source,f.code,f.policy].append(f)
    undos = {r.undo_of:r for r in items if r.undo_of}
    outcomes,seen = [],set()
    for r in sorted(items,key=lambda i:i.stamp,reverse=True):
        checkpoint(cancel)
        if r.undo_of:
            continue
        if r.token in undos:
            outcomes.append(Outcome(r,'Rolled back',rollback=undos[r.token]))
            continue
        stamp = r.stamp//10**9
        group = groups[r.source,r.kind+' interval too long',r.policy]
        baseline = baselines.get(r.token)
        if baseline:
            episode,first,profile,checks = baseline
            matches = [f for f in group if (f.episode,f.first,f.profile)==(episode,first,profile)
                       and f.checks>=checks]
        else:
            # Legacy records lack episode IDs. Never assume ordering within one second.
            matches = [f for f in group if f.first<=stamp and (f.ended is None or f.ended>=stamp)]
        if len(matches)!=1 or stamp>now:
            outcomes.append(Outcome(r,'Unknown'))
            continue
        f, = matches
        key = (f.source,f.code,f.episode)
        again = None
        if (not 0<=f.first<=stamp or not f.first<=f.last<=now or
                (f.ended is not None and not max(f.last,stamp)<=f.ended<=now) or
                (not baseline and stamp in (f.first,f.ended))):
            state = 'Unknown'
        elif key in seen:
            state = 'Superseded'
        elif f.ended is None:
            observed = f.checks>checks if baseline else f.last>stamp
            state = 'Still open' if observed else 'Pending'
        elif f.outcome=='Cleared':
            again = min((g.first for g in group if g.profile==f.profile and g.episode>f.episode
                         and f.ended<=g.first<=now),default=None)
            state = 'Recurring' if again is not None else 'Cleared'
        elif f.outcome in ('Policy changed','Unassigned'):
            state = f.outcome
        else:
            state = 'Unknown'
        if state!='Unknown':
            seen.add(key)
        outcomes.append(Outcome(r,state,f,again))
    return tuple(outcomes)


def scan(directory,progress=lambda msg:None,cancel=None):
    checkpoint(cancel)
    if not any((directory/meta[0]).is_file() for meta in execution.KINDS.values()):
        return ()
    with drift.policies.exclusive(directory):
        progress('Reading schedule changes and rollback receipts')
        items,baselines = _receipts(directory,cancel)
        findings = []
        if items and (directory/drift.DB).is_file():
            with closing(_read(directory,drift.DB)) as db:
                for row in db.execute('SELECT *,rowid FROM findings'):
                    checkpoint(cancel)
                    findings.append(drift.Finding(*row))
        return analyze(items,baselines,findings,int(time.time()),cancel)
