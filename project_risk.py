"""Explain review priorities using only existing dashboard or registry evidence."""
from dataclasses import dataclass
from datetime import datetime

LEVELS = ('Protect first', 'Investigate', 'Verify', 'Tips aligned')
PROTECT, INVESTIGATE, VERIFY, ALIGNED = range(4)


@dataclass(frozen=True)
class Signal:
    level: int
    reason: str
    action: str


@dataclass(frozen=True)
class Assessment:
    name: str
    location: str
    evidence: str
    signals: tuple[Signal, ...]
    details: tuple[str, ...]

    @property
    def level(self):
        return self.signals[0].level

    def contains(self, term):
        return (not term or term in self.name.casefold() or term in self.location.casefold()
                or any(term in line.casefold() for line in self.details)
                or any(term in s.reason.casefold() for s in self.signals))


def ranked(rows):
    return sorted(rows, key=lambda r: (r.level, -sum(s.level == r.level for s in r.signals),
                                       r.name.casefold(), r.location))


def ordered(signals):
    return tuple(sorted(signals, key=lambda s: s.level))


NO_MARKER = Signal(INVESTIGATE, 'No Git marker',
                   'Check for a parent repository or an independent backup before moving files.')
GIT_UNKNOWN = Signal(VERIFY, 'Git unchecked',
                     'Use the dashboard Git checks on trusted folders to inspect local edits and branches.')
GAPS = Signal(VERIFY, 'Incomplete coverage',
              'Check skipped paths and scan a smaller accessible folder before drawing conclusions.')
NESTED = Signal(VERIFY, 'Nested component', 'Check whether the parent repository includes these files.')
BRANCHES = {
    'Diverged': 'Preserve the local branch before reconciling the two histories.',
    'Ahead': 'Verify whether the local commits exist on another branch or remote. Preserve them before cleanup.',
    'Branch absent': 'Check alternate branch names and remotes before treating this branch as published.',
}
OTHER = {
    'No remotes': (INVESTIGATE, 'Check for a separate backup of this local repository.'),
    'Detached or unborn': (INVESTIGATE, 'Inspect HEAD and preserve any work outside a named branch.'),
    'Review origin': (VERIFY, 'Check the configured remote host and repository name.'),
    'Outside inventory': (VERIFY, 'Check account access, organization ownership and repository renames.'),
    'GitHub check failed': (VERIFY, 'Check GitHub CLI access and retry the live comparison.'),
    'Git check failed': (VERIFY, 'Check the Git installation and checkout access. Retry on a trusted folder.'),
    'No cached ref': (VERIFY, 'Check the live repository. A missing local ref cannot establish remote absence.'),
    'Different tip': (INVESTIGATE, 'Inspect both histories. The direction of the difference is unknown.'),
    'Behind': (VERIFY, 'Review newer remote commits and preserve local work before updating.'),
}


def assess(entry, live, partial=False):
    project, f, profile = entry.project, entry.finding, entry.profile
    signals, details = [], []
    if project is None:
        signals.append(Signal(VERIFY, 'No checkout seen',
                              'Check other folders, drives and alternate origins for this GitHub repository.'))
    elif project.kind == 'ZIP candidate':
        signals.append(Signal(VERIFY, 'Archive unchecked', 'Review archive integrity and contents separately.'))
    elif project.kind == 'Component':
        signals.append(NESTED)
    elif project.kind in ('Loose source', 'Project'):
        signals.append(NO_MARKER)
    elif not f:
        signals.append(GIT_UNKNOWN)
    else:
        if f.work == 'Changes':
            signals.append(Signal(PROTECT, 'Uncommitted changes',
                                  'Review staged, modified and untracked files. Preserve wanted edits before cleanup.'))
        elif f.work != 'No changes seen':
            signals.append(Signal(VERIFY, 'Worktree unchecked', 'Check local Git status before relying on branch tips.'))
        for state in dict.fromkeys((f.state, *f.issues)):
            if state in BRANCHES:
                signals.append(Signal(PROTECT if live else INVESTIGATE,
                                      state if live else 'Cached · '+state, BRANCHES[state]))
            elif state in OTHER:
                level, action = OTHER[state]
                signals.append(Signal(level, state, action))
            elif state != 'Same tip':
                signals.append(GIT_UNKNOWN)
        if not live and f.repo:
            signals.append(Signal(VERIFY, 'Cached refs', 'Run the live comparison to check for stale branch tips.'))
        if f.copies > 1:
            details.append(f'{f.copies} paths share this origin. Check each worktree independently.')
    if partial or (profile and (profile.activity == 'Incomplete' or profile.warnings)):
        signals.append(GAPS)
    if profile:
        details.extend(sorted(profile.warnings))
        if profile.matches or profile.related:
            details.append('Similar source trees may omit assets, ignored files and Git history.')
    if f:
        if f.repo:
            details.append(f.repo)
        details.extend(f.details)
    if not signals:
        if live and f and f.repo and f.state == 'Same tip' and f.work == 'No changes seen':
            signals.append(Signal(ALIGNED, 'Same-name tips match',
                                  'Verify ignored files, assets, stashes, submodules and independent backups separately.'))
        else:
            signals.append(GIT_UNKNOWN)
    return Assessment(entry.title, str(project.path) if project else f.repo,
                      f.state if f else 'Discovery', ordered(signals), tuple(details))


def from_dashboard(dashboard, entries=None):
    inv = dashboard.inventory
    partial = inv.truncated or any(key not in ('Excluded', 'Unity output') for key, _ in inv.skipped)
    return ranked(assess(entry, dashboard.settings.live and not dashboard.warning, partial)
                  for entry in (dashboard.entries if entries is None else entries))


def from_registry(projects, paths, status, alerts):
    rows = []
    for p in projects:
        root = p['root']
        path = paths[root]/p['path']
        state = p['state']
        alert = alerts.get(p['id'])
        signals = []
        if state == 'Missing':
            signals.append(Signal(INVESTIGATE, 'Missing at last scan',
                                  'Check for moves, renames and changed project markers before assuming data loss.'))
        if status[root] != 'Complete':
            signals.append(Signal(VERIFY, 'Folder · '+status[root],
                                  'Reconnect the drive or resolve access issues, then refresh the tracked folder.'))
        if alert:
            signals.append(Signal(INVESTIGATE, 'Pending · '+alert['action'],
                                  'Review this recorded change and check backup coverage before marking it reviewed.'))
        if state != 'Missing':
            if p['kind'] in ('Loose source', 'Project'):
                signals.append(NO_MARKER)
            elif p['kind'] == 'Component':
                signals.append(NESTED)
            else:
                signals.append(GIT_UNKNOWN)
        seen = datetime.fromtimestamp(p['last_seen']/1e9).strftime('%Y-%m-%d %H:%M')
        rows.append(Assessment(path.name or str(path), str(path), state, ordered(signals),
                               (f'Last seen {seen} · {p["kind"]} · {p["files"]} source files',)))
    return ranked(rows)
