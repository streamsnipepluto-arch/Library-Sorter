"""Aggregate local, non-executable repair evidence without reading project trees."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import json
import re

from duplicates import checkpoint
import migration_build_history as history
import migration_diagnostics as diagnostics

STAGES = {'Python':('Compile','Launch'),'Node':('Syntax','Launch'),
          'Cargo':('Build','Launch'),'NuGet':('Restore','Build','Launch')}
ACTIONS = {'Corrected source file':('syntax','compiler','imports','packages','modules'),
           'Prepared dependencies':('imports','packages','feed')}
FULL = 'All checks passed'
PARTIAL = 'Build checks passed'
FAILED = ('Later failure','Regression','Still failing')


@dataclass(frozen=True)
class Issue:
    tool: str
    stage: str
    category: str
    signal: str

    def validate(self):
        if self.stage not in STAGES[self.tool] or not any(
                (label,key)==(self.signal,self.category) for _,label,key in diagnostics.RULES[self.tool]):
            raise ValueError('Not a recognized failure signature.')


def identify(result):
    problem = result.repair
    if not problem or problem.category in ('unknown','timeout'):
        return None
    return Issue(result.review.kind,problem.stage,problem.category,problem.signal)


def remember(directory,result):
    issue = identify(result)
    if not issue:
        return False
    issue.validate()
    key = history.tracked(directory,result.report)
    if not key:
        return False
    with history.history.database(directory) as db:
        db.execute('INSERT OR REPLACE INTO build_signals VALUES(?,?,?,?,?,?,?,?)',
                   (key,issue.tool,issue.stage,issue.category,issue.signal,result.review.tool_hash,
                    int(bool(result.review.fingerprint)),history.now()))
    return True


@dataclass
class Pattern:
    issue: Issue
    action: str
    context: str
    archives: set = field(default_factory=set,repr=False)
    launched: set = field(default_factory=set,repr=False)
    counts: Counter = field(default_factory=Counter)
    last: str = ''

    @property
    def failures(self):
        return sum(self.counts[k] for k in FAILED)

    @property
    def verdict(self):
        if not self.action:
            return 'Observed only'
        if self.failures:
            return 'Mixed results' if self.counts[FULL]+self.counts[PARTIAL] else 'No pass'
        if self.counts[FULL]:
            return 'Launch passed'
        return 'Build only'

    def add(self,digest,outcome,stamp):
        self.archives.add(digest)
        self.last = max(self.last,stamp[:10])
        if outcome:
            self.counts[outcome] += 1
            if outcome==FULL:
                self.launched.add(digest)


@dataclass(frozen=True)
class Catalog:
    rows: tuple
    skipped: int
    scoped: bool


def validate_run(data,issue,digest,outcome):
    """Reject inconsistent summaries rather than counting a claimed success."""
    before,after = data['before'],data['after']
    steps = STAGES[issue.tool]
    positions = []
    for report in (before,after):
        records = report['steps']
        if (report['package_sha256']!=digest or report['tool']!=issue.tool or
                report['entry']!=before['entry'] or report['tool_sha256']!=before['tool_sha256']
                or tuple(s['name'] for s in records)!=steps):
            raise ValueError
        i = next((i for i,s in enumerate(records) if s['state']!='Passed'),len(steps))
        if (any(s['code']!=0 for s in records[:i]) or
                any(s['state']!='Not run' for s in records[i+1:])):
            raise ValueError
        positions.append(i)
    old,new = positions
    if (old!=steps.index(issue.stage) or before['steps'][old]['state']!='Failed'
            or issue.category not in ACTIONS[data['action']]):
        raise ValueError
    if new==len(steps):
        expected = FULL
    elif records[new]['state']=='Not run':
        if new<=old or steps[new]!='Launch':
            raise ValueError
        expected = PARTIAL
    elif records[new]['state'] in ('Failed','Timed out'):
        expected = 'Later failure' if new>old else 'Regression' if new<old else 'Still failing'
    else:
        raise ValueError
    if outcome!=expected or data['outcome']!=expected:
        raise ValueError


def catalog(directory,current=None,cancel=None,*,forecast=None):
    wanted = identify(current) if current else None
    scoped = current is not None
    if (scoped and not wanted) or not (directory/'migration-history.sqlite3').exists():
        return Catalog((),0,scoped)
    groups = {}
    observed = {}
    tried = defaultdict(set)
    skipped = 0

    def context(issue,executable,prepared):
        issue.validate()
        if not re.fullmatch('[a-f0-9]{64}',executable) or prepared not in (0,1):
            raise ValueError
        if forecast:
            if issue.tool not in forecast.tools:
                return None
            if forecast.executable and (executable!=forecast.executable or bool(prepared)!=forecast.prepared):
                return None
            return 'Preflight'
        if not scoped:
            return 'All executable fingerprints'
        if issue!=wanted:
            return None
        if executable!=current.review.tool_hash:
            return 'Different executable'
        if bool(prepared)!=bool(current.review.fingerprint):
            return 'Different package setup'
        return 'Same executable and setup mode'

    with history.history.database(directory) as db:
        db.execute('BEGIN')
        exclude = ''
        params = ()
        if scoped or forecast:
            exclude = ' AND c.digest<>? AND c.root<>? COLLATE NOCASE'
            source = forecast or current.report
            params = (source.digest,str(source.root))
        for digest,tool,stage,category,signal,exe,prepared,seen in db.execute(
                """SELECT c.digest,s.tool,s.stage,s.category,s.signal,s.executable,s.prepared,s.seen
                   FROM build_signals s JOIN copies c ON c.id=s.copy WHERE 1"""+exclude,params):
            checkpoint(cancel)
            try:
                issue = Issue(tool,stage,category,signal)
                mode = context(issue,exe,prepared)
                if mode:
                    observed[issue,mode,digest] = max(observed.get((issue,mode,digest),''),seen)
            except (TypeError,KeyError,ValueError):
                skipped += 1
        for digest,outcome,stamp,raw in db.execute(
                """SELECT c.digest,t.outcome,t.finished,
                   CASE WHEN length(t.evidence)<=131072 THEN t.evidence END
                   FROM build_trials t JOIN copies c ON c.id=t.copy
                   WHERE t.finished IS NOT NULL AND t.outcome NOT IN ('Cancelled','Stopped')"""+exclude,params):
            checkpoint(cancel)
            try:
                data = json.loads(raw)
                before = data['before']
                failure = before['repair_plan']
                issue = Issue(before['tool'],failure['stage'],failure['category'],failure['signal'])
                mode = context(issue,before['tool_sha256'],bool(before['environment_sha256']))
                if not mode:
                    continue
                validate_run(data,issue,digest,outcome)
                key = issue,data['action'],mode
                groups.setdefault(key,Pattern(*key)).add(digest,outcome,stamp)
                tried[issue,mode].add(digest)
            except (TypeError,KeyError,ValueError,RecursionError,IndexError):
                skipped += 1
    for (issue,mode,digest),stamp in observed.items():
        if digest not in tried[issue,mode]:
            key = issue,'',mode
            groups.setdefault(key,Pattern(*key)).add(digest,None,stamp)

    def rank(p):
        match = {'Different executable':2,'Different package setup':1}.get(p.context,0)
        return (match,-len(p.launched),-len(p.archives),p.failures,p.issue.tool,p.issue.signal,p.action)
    return Catalog(tuple(sorted(groups.values(),key=rank)),skipped,scoped)
