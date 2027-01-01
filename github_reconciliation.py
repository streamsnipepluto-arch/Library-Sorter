"""Compare trusted checkouts with cached Git refs or an opt-in GitHub inventory."""
from collections import Counter
from dataclasses import dataclass, replace
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess

from duplicates import checkpoint
import sorter as fs


@dataclass(frozen=True)
class Finding:
    path: Path | None
    repo: str
    state: str
    work: str = 'Unchecked'
    details: tuple[str, ...] = ()
    copies: int = 0
    issues: tuple[str, ...] = ()


def identity(url):
    # Never display a raw remote. It can contain credentials or local paths.
    m = re.fullmatch(r'(?:https://(?:[^/@\s]+@)?github\.com/|git@github\.com:|'
                     r'ssh://git@github\.com(?::22)?/)([a-z0-9-]+/[a-z0-9_.-]+?)(?:\.git)?/?',
                     url, re.I | re.ASCII)
    if m and m[1].split('/')[1] not in ('.', '..'):
        return m[1].lower()
    return ''


class Unavailable(Exception):
    pass


def run(tool, args):
    exe = shutil.which(tool + ('.exe' if os.name == 'nt' else ''))
    if not exe:
        raise Unavailable
    env = os.environ.copy()
    if tool == 'git':
        env = {k: v for k, v in env.items() if not k.upper().startswith(('GIT_', 'GH_', 'GITHUB_'))}
        env.update(GIT_ALLOW_PROTOCOL='', GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0',
                   GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1')
    else:
        env.update(GH_PROMPT_DISABLED='1', GH_NO_UPDATE_NOTIFIER='1')
    try:
        result = subprocess.run([exe, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env=env, timeout=30,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            raise Unavailable
        return result.stdout.decode('utf-8').rstrip('\r\n')
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        raise Unavailable from None


def api(endpoint, query):
    return run('gh', ['api', '--hostname', 'github.com', '--paginate', endpoint,
                      '--jq', query]).splitlines()


def owned():
    names = api('user/repos?affiliation=owner&per_page=100', '.[].full_name')
    if any(not re.fullmatch(r'[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+', n) for n in names):
        raise Unavailable
    return {n.lower() for n in names}


def tips(repo):
    lines = api(f'repos/{repo}/branches?per_page=100', '.[] | [.name, .commit.sha] | @tsv')
    refs = {}
    for line in lines:
        name, _, sha = line.partition('\t')
        if not name or name in refs or not re.fullmatch('[0-9a-f]{40}', sha):
            raise Unavailable
        refs[name] = sha
    return refs


def inspect(path, names, cache, cancel):
    fs.ensure(path)
    marker = (path/'.git').lstat()
    if (not (stat.S_ISDIR(marker.st_mode) or stat.S_ISREG(marker.st_mode))
            or getattr(marker, 'st_file_attributes', 0) & 0x445404):
        raise Unavailable

    def git(*args):
        checkpoint(cancel)
        return run('git', ['-C', str(path), '-c', 'core.fsmonitor=false',
                           '-c', 'core.untrackedCache=false', *args])

    if Path(git('rev-parse', '--show-toplevel')) != path:
        raise Unavailable
    remotes = git('remote').splitlines()
    repo = identity(git('remote', 'get-url', 'origin')) if 'origin' in remotes else ''
    try:
        changes = git('status', '--porcelain=v1', '--no-renames', '--ignore-submodules=all',
                      '--untracked-files=normal')
        work = 'Changes' if changes else 'No changes seen'
    except Unavailable:
        work = 'Check failed'
    if not repo:
        return Finding(path, '', 'Review origin' if remotes else 'No remotes', work)
    if names is not None and repo not in names:
        return Finding(path, repo, 'Outside inventory', work)
    if names is not None:
        if repo not in cache:
            checkpoint(cancel)
            try:
                cache[repo] = tips(repo)
            except Unavailable:
                cache[repo] = None
        refs = cache[repo]
        if refs is None:
            return Finding(path, repo, 'GitHub check failed', work)
    else:
        refs = {}
    branches = {}
    lines = git('for-each-ref', '--format=%(refname) %(objectname)', 'refs/heads',
                'refs/remotes/origin')
    for line in lines.splitlines():
        ref, sha = line.split(' ')
        if ref.startswith('refs/heads/'):
            branches[ref[11:]] = sha
        elif names is None and ref != 'refs/remotes/origin/HEAD':
            refs[ref.removeprefix('refs/remotes/origin/')] = sha
    head = git('branch', '--show-current')
    details = []
    issues = set()
    if head not in branches:
        details.append(f'{head or "HEAD"} · {"Unborn branch" if head else "Detached HEAD"}')
        issues.add('Detached or unborn')
    shallow = git('rev-parse', '--is-shallow-repository') == 'true'
    for branch, sha in branches.items():
        other = refs.get(branch)
        if not other:
            state = 'Branch absent' if names is not None else 'No cached ref'
        elif sha == other:
            state = 'Same tip'
        elif shallow:
            state = 'Different tip'
        else:
            try:
                ahead, behind = map(int, git('rev-list', '--left-right', '--count',
                                             sha+'...'+other).split())
                state = 'Diverged' if ahead and behind else ('Ahead' if ahead else 'Behind')
                details.append(f'{branch} · {state} · {ahead} ahead, {behind} behind')
            except (Unavailable, ValueError):
                state = 'Different tip'
            else:
                issues.add(state)
                continue
        details.append(f'{branch} · {state}')
        if state != 'Same tip':
            issues.add(state)
    priority = ['Detached or unborn', 'Diverged', 'Ahead', 'Branch absent', 'No cached ref', 'Different tip', 'Behind']
    state = next((s for s in priority if s in issues), 'Same tip')
    return Finding(path, repo, state, work, tuple(details),
                   issues=tuple(s for s in priority if s in issues))


def reconcile(inventory, progress=lambda message: None, cancel=None, *, live=False):
    checkpoint(cancel)
    try:
        names = owned() if live else None
    except Unavailable:
        raise ValueError('Cannot list owned repositories. Check GitHub CLI authentication or try cached refs.') from None
    cache, rows = {}, []
    for i, project in enumerate(inventory.projects, 1):
        checkpoint(cancel)
        if i == 1 or i % 100 == 0 or project.kind == 'Git marker':
            progress(f'GitHub reconciliation · {i:,} of {len(inventory.projects):,}')
        if project.kind != 'Git marker':
            state = {'Component': 'Nested component', 'ZIP candidate': 'ZIP unchecked'}.get(
                project.kind, 'No Git marker')
            rows.append(Finding(project.path, '', state))
            continue
        try:
            rows.append(inspect(project.path, names, cache, cancel))
        except (OSError, ValueError, Unavailable):
            rows.append(Finding(project.path, '', 'Git check failed'))
    checkpoint(cancel)
    counts = Counter(r.repo for r in rows if r.repo)
    for name in sorted((names or set()).difference(counts)):
        rows.append(Finding(None, name, 'No checkout seen'))
    return tuple(replace(r, copies=counts[r.repo]) for r in rows)
