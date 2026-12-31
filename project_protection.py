"""Build manual checklists from a single risk snapshot. No filesystem or Git access."""
from dataclasses import dataclass

from project_risk import Assessment, BRANCHES


@dataclass(frozen=True)
class Step:
    phase: str
    task: str


def plan(item: Assessment) -> tuple[Step, ...]:
    reasons = {s.reason for s in item.signals}
    steps = []

    def add(phase, task):
        step = Step(phase, task)
        if step not in steps:
            steps.append(step)

    unavailable = any(r.startswith('Folder · ') for r in reasons)
    missing = 'Missing at last scan' in reasons
    remote = 'No checkout seen' in reasons
    archive = 'Archive unchecked' in reasons
    if unavailable:
        add('Locate', 'Confirm the original drive and folder are accessible. Refresh the registry before assuming a loss.')
    if missing or remote:
        for signal in item.signals:
            if signal.reason in ('Missing at last scan', 'No checkout seen'):
                add('Locate', signal.action)
        add('Recover', 'Look for independent backups and other worktrees. Restore a candidate into a separate empty folder. Never overwrite a possible original.')
        add('Verify', 'Compare expected files, assets and history with the recovered copy. Rescan the confirmed location and generate a new plan.')
    elif unavailable:
        add('Verify', 'Check the refreshed path and regenerate this plan before acting on historical evidence.')
    elif archive:
        add('Preserve', 'Keep the original ZIP intact. Copy it to independent private storage before testing it.')
        add('Verify', 'Test archive integrity and compare the file list with expected sources and assets. Inspect a trusted copy in an isolated folder without running its contents.')
    else:
        add('Prepare', 'Save open edits and pause writers. Confirm the project path and choose a fresh, private destination on independent storage.')
        if 'Nested component' in reasons or 'No Git marker' in reasons:
            add('Prepare', 'Identify the parent workspace and any external dependencies. Include them in the backup scope.')
        add('Preserve', 'Copy the working files, including untracked and ignored assets. Protect secrets in encrypted storage and keep them out of public repositories.')
        if 'Uncommitted changes' in reasons:
            add('Preserve', 'Record staged and unstaged differences and untracked paths. Compare these edits with the copy before changing branches.')
        if 'Detached or unborn' in reasons:
            add('Preserve', 'Record HEAD if it exists. Retain detached commits separately and keep files from an unborn branch even without a first commit.')
        if reasons.intersection(BRANCHES) or any(r.startswith('Cached · ') for r in reasons) or 'Different tip' in reasons:
            add('Preserve', 'Record local branch names and commit IDs. Retain both histories before any pull, reset or reconciliation.')
        add('Preserve', 'For Git workspaces, include the actual Git directory, refs, stashes, submodules and large-file objects. Check linked worktrees separately.')
        for signal in item.signals:
            if signal.reason not in ('Uncommitted changes', 'Detached or unborn', 'Same-name tips match',
                                     'Incomplete coverage') and not signal.reason.startswith('Pending · '):
                add('Review', signal.action)
        add('Verify', 'Restore into a separate empty folder. Compare file contents, ignored assets and expected Git refs against the source. Resolve any differences before cleanup.')
    for signal in item.signals:
        if signal.reason == 'Incomplete coverage' or signal.reason.startswith('Pending · '):
            add('Review', signal.action)
    return tuple(steps)
