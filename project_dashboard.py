"""A single discovery snapshot with optional content and Git evidence."""
from collections import Counter
from dataclasses import dataclass

from development_discovery import discover, Project, Inventory
from duplicates import checkpoint
from github_reconciliation import reconcile, Finding
from project_intelligence import analyze, Profile


@dataclass(frozen=True)
class Options:
    archives: bool = False
    intelligence: bool = False
    git: bool = False
    live: bool = False


@dataclass(frozen=True)
class Entry:
    project: Project | None
    profile: Profile | None
    finding: Finding | None

    @property
    def title(self):
        return (self.project.path.name or str(self.project.path)) if self.project else self.finding.repo

    @property
    def activity(self):
        if self.profile:
            return self.profile.activity
        if not self.project or self.project.kind == 'ZIP candidate':
            return '—'
        return 'Unchecked'

    @property
    def changes(self):
        return bool(self.finding and self.finding.work == 'Changes')

    @property
    def related(self):
        return bool((self.profile and (self.profile.matches or self.profile.related))
                    or (self.finding and self.finding.copies > 1))

    @property
    def review(self):
        f, p = self.finding, self.profile
        if not self.project:
            return 'No checkout seen'
        if self.changes:
            return 'Local edits'
        if f and f.state in ('Ahead', 'Diverged', 'Branch absent'):
            return 'Check commits'
        if p and (p.warnings or p.activity in ('Incomplete', 'Future date')):
            return 'Check scan'
        if self.project.kind == 'ZIP candidate':
            return 'Archive'
        if self.project.kind == 'Component':
            return 'Nested'
        if f and (f.state != 'Same tip' or f.work != 'No changes seen'):
            return 'Check Git'
        if self.related:
            return 'Compare'
        if self.activity == 'Dormant':
            return 'Dormant'
        return 'Tips match' if f else 'Unchecked'

    def contains(self, term):
        if not term:
            return True
        p, f = self.project, self.finding
        if p and term in f'{p.path} {p.kind} {p.evidence} {p.languages}'.casefold():
            return True
        if f and term in f'{f.repo} {f.state} {f.work} {f.details}'.casefold():
            return True
        return bool(self.profile and any(term in dep.casefold() for dep in self.profile.dependencies))


@dataclass(frozen=True)
class Dashboard:
    inventory: Inventory
    settings: Options
    entries: tuple[Entry, ...]
    warning: str = ''

    @property
    def source(self):
        if self.warning:
            return 'GitHub unavailable · Git checks skipped'
        if self.settings.live:
            return 'GitHub snapshot · owned repositories'
        if self.settings.git:
            return 'Cached origin refs · may be stale'
        return 'Git unchecked'


def build(root, settings, progress=lambda message: None, cancel=None):
    if settings.live and not settings.git:
        raise ValueError('Enable trusted Git checks before using GitHub.')
    checkpoint(cancel)
    profiles = {}
    if settings.intelligence:
        report = analyze(root, progress, cancel, archives=settings.archives)
        inventory = report.inventory
        profiles = {p.path: p for p in report.profiles}
    else:
        inventory = discover(root, progress, cancel, archives=settings.archives)
    checkpoint(cancel)
    findings, warning = (), ''
    if settings.git:
        try:
            findings = reconcile(inventory, progress, cancel, live=settings.live)
        except ValueError:
            if not settings.live:
                raise
            warning = 'Check GitHub CLI sign-in or rerun with cached refs. Local discovery is still available.'
    by_path = {f.path: f for f in findings if f.path is not None}
    entries = []
    for p in inventory.projects:
        checkpoint(cancel)
        entries.append(Entry(p, profiles.get(p.path), by_path.get(p.path)))
    entries.extend(Entry(None, None, f) for f in findings if f.path is None)
    checkpoint(cancel)
    return Dashboard(inventory, settings, tuple(entries), warning)


def languages(entries):
    counts = Counter()
    for entry in entries:
        if entry.project and entry.project.kind != 'ZIP candidate':
            counts.update(dict(entry.project.languages))
    return counts


def matches(entry, group, language, term):
    if language and (not entry.project or entry.project.kind == 'ZIP candidate'
                     or not any(name == language for name, _ in entry.project.languages)):
        return False
    if group == 'Needs review':
        include = entry.review in ('Local edits', 'Check commits', 'Check Git', 'Check scan')
    elif group == 'Check commits':
        include = bool(entry.finding and entry.finding.state in ('Ahead', 'Diverged', 'Branch absent'))
    elif group == 'Related':
        include = entry.related
    elif group in ('Recent', 'Quiet', 'Dormant'):
        include = entry.activity == group
    elif group == 'No checkout seen':
        include = entry.project is None
    elif group == 'Local edits':
        include = entry.changes
    elif group == 'Coverage gaps':
        include = bool(entry.profile and (entry.profile.warnings or entry.activity == 'Incomplete'))
    elif group == 'No Git marker':
        include = bool(entry.project and entry.project.kind in ('Project', 'Loose source'))
    else:
        include = True
    return include and entry.contains(term)
