"""Read-only publication evidence for one explicitly approved GitHub origin."""
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re

from duplicates import checkpoint
import github_reconciliation as gh
import project_backup as backup
import worktree_review as git

UNKNOWN = 'Unknown'
PUBLISHED = 'Fully published'
LOCAL = 'Local only'
LIMIT = 50000


@dataclass(frozen=True)
class Entry:
    path: Path | None
    branch: str
    head: str
    relation: str
    coverage: str
    witness: str
    remote: str
    changes: int | None
    ignored: int
    evidence: tuple
    unpublished: int | None = None

    @property
    def state(self):
        if self.path and self.changes is None:
            return UNKNOWN
        if self.changes:
            return 'Local changes'
        if self.relation in ('Ahead of GitHub','Diverged'):
            return self.relation
        return self.coverage


@dataclass(frozen=True)
class Report:
    repo: str
    utc: str
    entries: tuple
    remote_count: int | None
    remote_only: tuple
    stashes: int | None
    notes: tuple


def validate(group):
    directory = git.common(group.host)
    if directory!=group.host/'.git' or backup.directory(directory)!=group.identity:
        raise ValueError('Repository identity changed. Rescan Git worktrees.')
    if not group.origin or gh.identity(git.run(group.host,'remote','get-url','origin'))!=group.origin:
        raise ValueError('Select a GitHub.com origin and rescan before approval.')
    branches = git.run(group.host,'for-each-ref','--format=%(refname:strip=2)%09%(objectname)','refs/heads')
    actual = dict(line.split('\t') for line in branches.splitlines())
    records = git.registrations(group.host)
    seen = [(Path(r['worktree']),r.get('branch','').removeprefix('refs/heads/'),r.get('HEAD','')) for r in records]
    if actual!={b.name:b.tip for b in group.branches} or seen!=[(r.path,r.branch,r.head) for r in group.rows]:
        raise ValueError('Local branches or registrations changed. Rescan Git worktrees.')


def live(repo,cancel):
    checkpoint(cancel)
    try:
        refs = gh.tips(repo)
        if any(not name or not re.fullmatch('[a-f0-9]{40}',sha) or sha=='0'*40 for name,sha in refs.items()):
            return None
        return refs
    except gh.Unavailable:
        return None


def history(host,refs,targets,cancel,notes):
    """Propagate one live branch witness down the local commit DAG in child-first order."""
    witnesses = {sha:name for name,sha in sorted(refs.items())}
    complete = True
    try:
        if (git.run(host,'rev-parse','--is-shallow-repository')!='false' or
                os.path.lexists(host/'.git/info/grafts')):
            raise ValueError
        known = []
        for sha in tuple(witnesses):
            checkpoint(cancel)
            try:
                if sha in targets or git.run(host,'cat-file','-t',sha)=='commit':
                    known.append(sha)
                else:
                    complete = False
            except ValueError:
                complete = False
        if not complete:
            notes.append('Some live tips are unavailable locally. Refresh Git history separately and rescan.')
        verified = set(known)
        for i in range(0,len(known),100):
            checkpoint(cancel)
            if targets.issubset(witnesses):
                break
            lines = git.run(host,'rev-list','--topo-order','--parents',f'--max-count={LIMIT+1}',
                            *known[i:i+100],'--').splitlines()
            if len(lines)>LIMIT:
                complete = False
                notes.append('History limit reached. Unproven coverage stays unknown.')
            for line in lines[:LIMIT]:
                checkpoint(cancel)
                child,*parents = line.split()
                for parent in parents:
                    witnesses.setdefault(parent,witnesses[child])
        return witnesses,verified,complete
    except (ValueError,KeyError):
        notes.append('Incomplete or altered history. Only exact live tips are accepted.')
        return {sha:name for name,sha in refs.items()},set(),False


def files(group,row):
    if not row.identity or backup.directory(row.path)!=row.identity or git.common(row.path)!=group.host/'.git':
        raise ValueError
    if git.run(row.path,'rev-parse','HEAD')!=row.head or git.run(row.path,'branch','--show-current')!=row.branch:
        raise ValueError
    raw = git.run(row.path,'status','--porcelain=v1','-z','--no-renames','--untracked-files=all',
                  '--ignored=matching','--ignore-submodules=none')
    paths = [p for p in raw.split('\0') if p]
    edits = [p for p in paths if not p.startswith('!! ')]
    ignored = [p for p in paths if p.startswith('!! ')]
    flags = git.run(row.path,'ls-files','-v','-z')
    hidden = [p for p in flags.split('\0') if p and (p[0].islower() or p[0]=='S')]
    lines = []
    for title,items in [('Changed and untracked paths',edits),('Ignored files or directories',ignored),
                        ('Hidden index entries',hidden)]:
        if items:
            lines.append(f'{title} · {len(items):,} (first 100)')
            lines.extend(p.replace('\r','\\r').replace('\n','\\n') for p in items[:100])
    return None if hidden else len(edits),len(ignored),lines


def audit(group,progress=lambda msg:None,cancel=None):
    checkpoint(cancel)
    validate(group)
    host = group.host
    notes = []
    progress('Reading live GitHub branches · '+group.origin)
    refs = live(group.origin,cancel)
    targets = {b.tip for b in group.branches}|{r.head for r in group.rows}
    witnesses,known,complete = history(host,refs,targets,cancel,notes) if refs is not None else ({},set(),False)
    try:
        stashes = len(git.run(host,'stash','list','--format=%H').splitlines())
    except ValueError:
        stashes = None
    checked_out = {r.branch for r in group.rows}
    work = [(r.branch,r.head,r) for r in group.rows]
    work.extend((b.name,b.tip,None) for b in group.branches if b.name not in checked_out)
    local = []
    for i,(name,head,row) in enumerate(work):
        checkpoint(cancel)
        progress(f'Checking publication · {i+1}/{len(work)}')
        changes,ignored,lines = None,0,[]
        if row:
            try:
                changes,ignored,lines = files(group,row)
            except (ValueError,OSError):
                lines = ['Checkout unavailable, changed or outside review scope. Rescan.']
        local.append((name,head,row,changes,ignored,lines))
    if refs is not None and live(group.origin,cancel)!=refs:
        refs = None
        notes.append('GitHub inventory changed or could not be rechecked. Retry the audit.')
    if refs is None:
        witnesses,known,complete = {},set(),False
        notes.append('Live check unavailable. Check GitHub CLI, gh auth status, repository access and network.')
    if len(known)>500:
        notes.append('Over 500 unique live tips. Per-head unpublished counts omitted.')
    # Counts overlap across branches. Never sum them as unique lost commits.
    counts_by_head = {}
    entries = []
    for name,head,row,changes,ignored,lines in local:
        checkpoint(cancel)
        other = (refs or {}).get(name,'')
        valid = bool(re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40)
        witness = witnesses.get(head,'') if valid else ''
        coverage = PUBLISHED if witness else LOCAL if complete and valid else UNKNOWN
        relation = UNKNOWN
        if refs is not None and valid:
            if not name:
                relation = 'Detached'
            elif not other:
                relation = 'Branch absent'
            elif head==other:
                relation,witness = 'Same tip',name
            elif other in known:
                try:
                    counts = git.run(host,'rev-list','--left-right','--count',head+'...'+other,'--')
                    ahead,behind = map(int,counts.split())
                    relation = 'Diverged' if ahead and behind else 'Ahead of GitHub' if ahead else 'Behind'
                    lines.insert(0,f'Same-name branch · {ahead} ahead · {behind} behind')
                    if not ahead:
                        coverage,witness = PUBLISHED,name
                except ValueError:
                    pass
        unpublished = 0 if witness else None
        if coverage==LOCAL and len(known)<=500:
            if head not in counts_by_head:
                try:
                    counts_by_head[head] = int(git.run(host,'rev-list','--count',head,'--not',*sorted(known),'--'))
                except ValueError:
                    counts_by_head[head] = None
            unpublished = counts_by_head[head]
            if not unpublished:
                coverage,unpublished = UNKNOWN,None
        entries.append(Entry(row.path if row else None,name,head,relation,coverage,witness,other,
                             changes,ignored,tuple(lines),unpublished))
    validate(group)
    checkpoint(cancel)
    extra = tuple(sorted(set(refs or {})-{b.name for b in group.branches}))
    return Report(group.origin,datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
                  tuple(entries),len(refs) if refs is not None else None,extra,stashes,tuple(dict.fromkeys(notes)))
