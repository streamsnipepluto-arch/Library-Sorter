"""Advisory migration repair plans. Never modify a project or run remediation commands."""
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from duplicates import checkpoint, size_text
import destination_compatibility as compatibility
from migration_validation import Report
import project_backup as backup
import project_portability as portability


@dataclass(frozen=True)
class Step:
    priority: str
    title: str
    proposal: str
    impact: str
    verify: str
    evidence: tuple


@dataclass(frozen=True)
class Plan:
    report: Report
    created: str
    steps: tuple
    tools: tuple | None

    @property
    def status(self):
        if any(s.priority == 'Hold' for s in self.steps):
            return 'Resolve blockers'
        if any(s.priority == 'Repair' for s in self.steps):
            return 'Repairs proposed'
        return 'Review before cutover'

    def document(self):
        return dict(schema=1, mode='planning only', created_utc=self.created,
                    validated_utc=self.report.checked, package_sha256=self.report.digest,
                    integrity=self.report.integrity, status=self.status,
                    expected=self.report.expected, matched=self.report.matched,
                    tools=None if self.tools is None else [asdict(c) for c in self.tools],
                    steps=[asdict(s) for s in self.steps], changes_applied=False, build_tested=False)


def build(report, tools=None, cancel=None):
    """Group related findings in dependency order. A clean reference is proposed at most once."""
    groups = defaultdict(list)
    steps = []
    declarations = report.declarations
    for f in report.issues:
        checkpoint(cancel)
        state = f.state if f.state in ('Missing','Changed','Conflict','Extra') else 'Unchecked'
        groups[state].append(f'{f.name}  ·  {f.detail}')
    for f in report.dependencies:
        checkpoint(cancel)
        if f.state != 'Detected':
            state = f.state if f.state in ('Not detected','Mismatch') else 'Manual'
            groups[state].append(f'{f.name}  ·  {f.detail}')
    for item in declarations.review:
        if item == portability.SECRET:
            groups['Private'].append(item)
        elif 'git' in item.lower() or 'submodule' in item.lower() or item == portability.EXTERNAL:
            groups['External'].append(item)
        else:
            groups['Config'].append(item)
    checks = {(c.name,c.required):c for c in tools or ()}
    for name, spec in compatibility.requirements(declarations):
        checkpoint(cancel)
        check = checks.get((name,spec or 'Required'))
        requirement = (name+' '+spec).strip()
        if check is None:
            groups['Runtime'].append(requirement+'  ·  Unchecked')
        elif check.state != compatibility.MATCH:
            key = 'Incompatible' if check.state == compatibility.BLOCK else 'Runtime'
            groups[key].append(requirement+'  ·  '+check.observed)

    def add(priority,title,proposal,impact,verify,items):
        if items:
            steps.append(Step(priority,title,proposal,impact,verify,tuple(items)))

    if report.matched < report.expected and not any(groups[k] for k in ('Missing','Changed','Conflict','Unchecked')):
        groups['Unchecked'].append('File count differs without per-file evidence.')
    add('Hold','Complete the file check',
        'Pause writers, inspect inaccessible paths and verify the project location. Leave linked targets alone.',
        'Unknown files may contain local work. Treating them as missing could cause data loss.',
        'Run Validate copy again and resolve every unchecked entry.',groups['Unchecked'])
    add('Hold','Resolve path conflicts',
        'Inspect each occupied path and back up both versions. Choose a separate destination for comparison.',
        'Replacing a folder with a file can destroy a whole subtree.',
        'Confirm the intended file and directory layout before merging anything.',groups['Conflict'])
    add('Hold','Resolve portability blockers',
        'Inspect the listed restrictions on the original PC. Secure external stores and correct path conflicts in a working copy.',
        'Renaming paths can break references. Keep the original and its history intact.',
        'Rebuild and review a new package if source paths changed.',declarations.blockers)
    add('Hold','Complete environment discovery',
        'Read the unresolved declarations in the original project and document the required tools and versions.',
        'An incomplete inventory can lead to an incompatible environment.',
        'Confirm the missing requirements independently before choosing tools.',declarations.gaps)
    add('Review','Preserve local additions',
        'Inspect additional files and folders. Save unique work separately and identify generated output.',
        'Extra folders may include private settings or new source. Leave them in place.',
        'Account for each addition before comparing with a clean import.',groups['Extra'])
    add('Review','Protect local edits',
        'Save a separate copy of changed files before comparing them with the package.',
        'A checksum difference may represent intentional work. Overwriting it would discard edits.',
        'Confirm the preserved copies are readable and record which edits to keep.',groups['Changed'])
    if groups['Changed'] or groups['Missing'] or groups['Conflict']:
        size = declarations.snapshot_bytes
        space = ('Allow at least '+size_text(size)+' plus filesystem overhead.' if size is not None
                 else 'Check free space before importing.')
        add('Repair','Create a clean reference copy',
            'Use Import ZIP with the same trusted package and a new folder. Compare the two trees before merging.',
            space+' The current project stays in place.',
            'Validate the new copy against the same ZIP and confirm all packaged files match.',
            [f'{k}  ·  {len(groups[k]):,}' for k in ('Missing','Changed','Conflict') if groups[k]])
    add('Repair','Recover missing files',
        'After comparing the clean copy, recover only confirmed omissions into a separate working copy.',
        'A missing file may have been moved or deliberately removed. Check intent before restoring it.',
        'Recheck relative paths and hashes. Document intentional differences.',groups['Missing'])
    add('Repair','Reconcile changed files',
        'Diff preserved edits against the clean copy. Merge reviewed changes into a separate working copy.',
        'Merging can change behavior. Keep both versions until tests pass.',
        'Review the final diff and test affected features.',groups['Changed'])
    add('Review','Confirm runtime requirements',
        'Use Check tools or confirm versions in the intended environment. Check PATH and editor settings.',
        'An undetected tool may be installed elsewhere. Avoid changing system defaults.',
        'Record the selected versions and resolve unsupported ranges manually.',groups['Runtime'])
    add('Repair','Select compatible runtimes',
        'Choose a compatible project-local runtime or side-by-side SDK before restoring packages.',
        'Changing a global runtime can affect other projects. Keep the previous version available.',
        'Repeat Check tools and confirm the active project environment uses the required version.',groups['Incompatible'])
    add('Review','Reconnect external resources',
        'Confirm repository history, remote access and external assets with the original project owner.',
        'The ZIP omits version history. A fresh repository could obscure unpushed work.',
        'Check the intended revision, submodules and asset availability independently.',groups['External'])
    add('Review','Restore private configuration separately',
        'Identify required setting names and use protected local storage for their values.',
        'Copying credentials into a project or report can expose them.',
        'Verify access without logging secret values.',groups['Private'])
    add('Review','Review project configuration',
        'Compare these declarations with the original environment before installing dependencies.',
        'Local paths, platform requirements and lockfile choices can affect reproducibility.',
        'Document the chosen settings and verify them in an isolated build.',groups['Config'])
    add('Review','Locate dependency environments',
        'Check the active virtual environment, workspace and external package stores before installing anything.',
        'Local metadata checks cannot establish whether an external or optional dependency is missing.',
        'Confirm required packages in the intended environment and rerun validation.',groups['Not detected'])
    add('Repair','Align dependency versions',
        'Compare the declaration and lockfile. Recreate the intended versions in an isolated environment after reviewing scripts.',
        'Installing packages may run scripts or change transitive dependencies. Preserve the current environment.',
        'Validate versions again and test the affected code.',groups['Mismatch'])
    add('Review','Verify ambiguous dependencies',
        'Inspect the relevant package manager metadata, platform rules and optional dependency groups.',
        'The observed metadata cannot establish compatibility.',
        'Record resolved versions and confirm the build uses them.',groups['Manual'])
    add('Verify','Revalidate and test the working copy',
        'Validate against the original package. Review trusted scripts before a separate build, test and launch.',
        'File checks cannot prove runtime behavior. Keep the original and backup until acceptance.',
        'Record intentional differences, test results and the rollback location before cutover.',
        [f'{report.matched:,} of {report.expected:,} packaged files matched','Build and launch unverified'])
    checkpoint(cancel)
    return Plan(report,datetime.now(timezone.utc).isoformat(timespec='seconds'),tuple(steps),tools)


def save(plan, folder):
    folder = Path(folder)
    backup.directory(folder)
    if folder.is_relative_to(plan.report.root) or any(p.casefold()==backup.VAULT.casefold() for p in folder.parts):
        raise ValueError('Save outside the project and vault.')
    target = folder/f'Migration-repair-{uuid4().hex}.json'
    with target.open('x',encoding='utf8') as stream:
        json.dump(plan.document(),stream,indent=2)
    return target
