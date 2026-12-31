"""Read-only, per-enrollment analysis of recent recovery drill receipts."""
from contextlib import closing
from dataclasses import dataclass
from math import isfinite
from pathlib import PureWindowsPath
import sqlite3
from statistics import median
import time

from duplicates import checkpoint
import recovery_drills as drills

WINDOW = 12
PRIORITIES = ('Act now','Review','Watch','Learning','Stable')
PASSED = ('Passed','Passed · review')
EXCLUDED = ('Stopped','Interrupted','Unfinished')
FAILURES = ('Failed','No verified copy','Check vault identity','Vault check failed',
            'Check scratch folder','Setup check failed','Check drill and cleanup')
LATEST = 'Latest verified'


@dataclass(frozen=True)
class Run:
    started: int
    status: str
    coverage: str | None
    score: int | None
    elapsed: float | None
    finding: str | None
    regressed: int

    @property
    def restored(self):
        return self.status in PASSED

    @property
    def current(self):
        return self.restored and self.coverage==LATEST


@dataclass(frozen=True)
class Outlook:
    key: int
    source: str
    vault: str
    priority: str
    action: str
    signals: tuple
    attempts: tuple
    runs: tuple
    sample: tuple
    forecast: float | None
    withheld: str
    duration: tuple
    scores: tuple

    @property
    def name(self):
        return PureWindowsPath(self.source).name or self.source

    @property
    def successes(self):
        return sum(r.current for r in self.runs)

    @property
    def ratio(self):
        return f'{self.successes}/{len(self.runs)}' if self.runs else '—'


def medians(values):
    """Chronological pairs of three-run medians, using the latest six observations."""
    return (median(values[-6:-3]),median(values[-3:])) if len(values)>=6 else ()


def analyze(rule,attempts,now):
    # Insertion order breaks ties and retains clock changes for review.
    attempts = tuple(attempts[-WINDOW:])
    runs = tuple(r for r in attempts if r.status in PASSED+FAILURES+('Review metadata',))
    latest = runs[-1] if runs else None
    times = medians([r.elapsed for r in runs if r.restored and r.elapsed is not None
                     and isfinite(r.elapsed) and r.elapsed>=0])
    scores = medians([r.score for r in runs if r.score is not None and 0<=r.score<=75])
    signals = []
    actions = []

    def flag(rank,reason,action):
        signals.append(reason)
        actions.append((rank,action))

    if latest and latest.status in FAILURES:
        if latest.status in ('Failed','No verified copy'):
            action = 'Preserve the original. Verify another snapshot or independent vault and repeat the restore.'
        else:
            action = 'Check the enrolled vault and scratch folder identities and inspect cleanup before retrying.'
        flag(0,latest.status,action)
    if attempts and attempts[-1].status in ('Interrupted','Unfinished'):
        flag(0,'Incomplete drill','Check for an active drill and private scratch files before resuming.')
    if latest and latest.restored and latest.coverage!=LATEST:
        flag(1,latest.coverage or 'Unknown coverage','Confirm the recovery date and verify a fresh backup of recent edits.')
    if latest and latest.status=='Review metadata':
        flag(1,'Metadata differs','Compare permissions and timestamps on a separate restore.')
    if latest and latest.finding in ('External inputs','Setup blocked'):
        flag(1,latest.finding,'Check access to linked packages and external repository data.')
    failed = sum(r.status in FAILURES for r in runs[-5:])
    if failed>=2:
        flag(1,f'{failed} failures in last {min(len(runs),5)} results','Compare repeated failures in drill history before relying on this copy.')
    if scores and scores[0]-scores[1]>=5:
        flag(1,'Evidence down 5+ points','Compare setup declarations and snapshot coverage across recent runs.')
    if len(runs)>=6 and sum(r.current for r in runs[-3:])<sum(r.current for r in runs[-6:-3]):
        flag(1,'Fewer latest-copy passes','Inspect recent failed attempts and fallback snapshots.')
    if latest and latest.regressed:
        flag(1,'Last drill declined','Open the drill receipt and compare its finding with the preceding result.')
    if times and times[1]-times[0]>=5 and times[1]>=1.25*times[0]:
        flag(2,'Longer drills','Check vault growth and storage performance. Timing includes verification and cleanup.')
    if latest and latest.status=='Passed · review':
        flag(2,'Passed with warnings','Inspect the setup and coverage warnings before switching machines.')

    withheld = ''
    interval = rule['days']*86400
    sample = tuple(r for r in runs if now-r.started<=WINDOW*interval)
    if any(r.started>now for r in attempts) or any(a.started>b.started for a,b in zip(attempts,attempts[1:])):
        withheld = 'Check the system clock and receipt dates.'
        flag(1,'Clock inconsistency',withheld)
    elif any(r.status not in PASSED+FAILURES+EXCLUDED+('Review metadata',) for r in attempts):
        withheld = 'Unrecognized receipt status. Review history.'
        flag(1,'Unknown result',withheld)
    elif rule['paused']:
        withheld = 'Schedule paused.'
        flag(2,'Paused','Check the schedule and private scratch folder before resuming.')
    elif attempts and attempts[-1].status in EXCLUDED:
        withheld = 'Last attempt did not complete.'
        flag(2,attempts[-1].status,'Complete another drill after checking scratch storage.')
    elif latest and now-latest.started>2*interval:
        withheld = 'Last result is over two intervals old.'
        flag(1,'Stale evidence','Queue a fresh drill and check storage availability.')
    elif len(sample)<5 or len({r.started//86400 for r in sample})<3:
        withheld = 'Need 5 results across 3 UTC dates in the last 12 schedule intervals.'
    elif not latest.current:
        withheld = 'Latest result did not verify a current restore.'
    forecast = None if withheld else (sum(r.current for r in sample)+1)/(len(sample)+2)
    if forecast is not None and forecast<.75:
        flag(2,'Low recent reliability','Review fallback use and repeat failures in the recent sample.')
    if actions:
        rank = min(a[0] for a in actions)
        action = next(a for n,a in actions if n==rank)
    elif withheld:
        rank,action = 3,'Collect more completed drills before judging reliability.'
    else:
        rank,action = 4,'Continue scheduled drills and periodically compare the live source.'
    return Outlook(rule['id'],rule['source'],rule['vault'],PRIORITIES[rank],action,tuple(signals),
                   attempts,runs,sample,forecast,withheld,times,scores)


def scan(directory,progress=lambda msg:None,cancel=None,*,now=None):
    checkpoint(cancel)
    path = directory/drills.DB
    if not path.is_file():
        return ()
    now = time.time() if now is None else now
    rows = []
    with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        for rule in db.execute('SELECT id,source,vault,days,paused FROM drills'):
            checkpoint(cancel)
            progress(f'Reading recovery history · {len(rows)+1}')
            recent = db.execute("""SELECT started,status,coverage,score,elapsed,finding,regressed
                    FROM trials WHERE drill=? ORDER BY id DESC LIMIT ?""",(rule['id'],WINDOW)).fetchall()
            rows.append(analyze(rule,[Run(*r) for r in reversed(recent)],now))
    checkpoint(cancel)
    return tuple(sorted(rows,key=lambda r:(PRIORITIES.index(r.priority),r.source.casefold(),r.key)))
