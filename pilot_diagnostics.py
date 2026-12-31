"""Local explanations for development pilot observations. No writes or Git operations."""
from collections import Counter
import os
from pathlib import Path

from duplicates import checkpoint
import sorter as fs


def source_hint(folder, cancel):
    """Only classify immediate names. Never open an archive or follow links."""
    metadata = True
    archive = seen = False
    try:
        fs.ensure(folder)
        with os.scandir(folder) as entries:
            for index, entry in enumerate(entries):
                checkpoint(cancel)
                if index>=512:
                    return 'Unclassified'
                name = entry.name.casefold()
                if name=='.git':
                    continue
                seen = True
                if not entry.is_file(follow_symlinks=False) or fs.unsafe(entry.stat(follow_symlinks=False)):
                    return 'Unclassified'
                if name.endswith(('.zip','.tar','.tar.gz','.rar','.7z')):
                    archive = True
                elif name not in ('.gitignore','.gitattributes','readme','readme.md','license','license.md'):
                    metadata = False
    except (ValueError,OSError):
        return 'Unclassified'
    if not seen:
        return 'Empty checkout'
    if not metadata:
        return 'Unclassified'
    return 'Archive present' if archive else 'Metadata only'


GUIDE = {
    'Archive present': 'Only archives and optional metadata are visible. Verify the package independently and scan the working source folder. Archives stayed closed.',
    'Metadata only': 'Only documentation or Git metadata is visible. Check the branch and locate the working source before relying on this checkout.',
    'Empty checkout': 'No entries beyond Git metadata. Check for an initial commit or locate another checkout.',
    'Unclassified': 'Check unsupported file types, excluded folders and nested projects. Rescan the exact source folder.',
    'Inventory mismatch': 'Pause writes and retry. Check read permissions and coverage if the two scans still disagree.',
    'Check scan': 'Inspect warnings in Project intelligence. Narrow the scan and check dates, permissions and file limits.',
    'No independent Git marker': 'Check the parent repository or verify a separate backup of this local project.',
    'Check Git refs': 'Compare the current branch with its origin. Cached refs can be stale. Preserve local commits before changing branches.',
    'Check working tree': 'Review local edits and untracked files. Save a verified copy before syncing.',
    'Missing on rescan': 'Previously detected here. Check drive availability, renames and exclusions before accepting the new inventory.',
    'Missing expected project': 'Check that this relative folder exists and has a supported marker. Inspect nested, ignored and loose sources.',
    'Second pass only': 'Appeared only on the second pass. Pause active writes and repeat both scans.',
    'No candidates': 'Choose a narrower folder containing a known repository or supported project files.',
    'Incomplete inventory': 'Inspect excluded or inaccessible folders, then retry a smaller scan.',
    'GitHub unavailable': 'Verify GitHub CLI access and retry the live check. Existing branch coverage is unknown.',
    'Volume changed': 'The restore used the same volume this time. Check the destination drive before repeating.',
    'Trial failed': 'Check free space, volume availability and scratch permissions. Retry with disposable data before trusting recovery.',
}


def guidance(row):
    tips = []
    for issue in row.issues:
        if issue=='No recognized source':
            tips.append(GUIDE[row.hint])
        elif issue=='Check Git refs' and row.git=='Detached or unborn':
            tips.append('Check for a detached HEAD or a branch without commits.')
        elif issue=='Check working tree' and row.work!='Changes':
            tips.append('Working tree status unavailable. Check Git access before retrying.')
        else:
            tips.append(GUIDE[issue])
    return ' '.join(tips) or 'No issues detected by the selected checks.'


def expected_paths(paths):
    result = set()
    for path in paths:
        p = Path(path)
        if not str(path).strip() or p.anchor or '..' in p.parts:
            raise ValueError('Expected project paths must be relative to the selected folder.')
        result.add(str(p))
    return tuple(sorted(result))


def compare(before, after, complete):
    """Compare within one session. Loss of a project must never count as resolution."""
    old = {Path(r.path):r for r in before}
    changes = Counter()
    for row in after:
        previous = old.get(Path(row.path))
        if not previous:
            changes['new projects'] += 1
            continue
        if row.kind=='Missing':
            changes['unverified projects'] += 1
            continue
        prior, current = set(previous.issues),set(row.issues)
        changes['remaining'] += len(prior & current)
        changes['new issues'] += len(current-prior)
        if complete and previous.kind in ('Missing',row.kind) and 'Inventory mismatch' not in current and 'Check scan' not in current:
            changes['cleared'] += len(prior-current)
        else:
            changes['unverified'] += len(prior-current)
    return dict(changes)
