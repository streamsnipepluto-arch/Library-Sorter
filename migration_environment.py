"""Reconstruct a setup checklist from checked package declarations, never project commands."""
from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import re
from uuid import uuid4

import destination_compatibility as compatibility
from duplicates import checkpoint
import migration_validation as validation
import project_backup as backup
import project_portability as portability


NODE = {'package-lock.json':'npm','npm-shrinkwrap.json':'npm','pnpm-lock.yaml':'pnpm',
        'yarn.lock':'yarn','bun.lock':'bun','bun.lockb':'bun'}
PYTHON = {'poetry.lock':'Poetry','uv.lock':'uv','pipfile.lock':'Pipenv'}
LIMIT = 500


@dataclass(frozen=True)
class Step:
    title: str
    scope: str
    state: str
    action: str
    evidence: tuple


@dataclass(frozen=True)
class Plan:
    report: validation.Report
    steps: tuple

    @property
    def holds(self):
        return sum(s.state=='Hold' for s in self.steps)

    def document(self):
        return dict(schema=1, package_sha256=self.report.digest, checked_utc=self.report.checked,
                    integrity=self.report.integrity, steps=[asdict(s) for s in self.steps],
                    dependencies=[asdict(d) for d in self.report.dependencies],
                    dependency_scope='Root metadata only. Verify nested projects separately.',
                    changes_applied=False, build_tested=False)


class Inventory(portability.Inventory):
    """Capture adjacent evidence during the existing bounded ZIP inspection."""
    def __init__(self):
        super().__init__()
        self.folders = {}
        self.managers = {}
        self.locations = {}
        self.requirements = None

    def inspect(self,relative,folder,size,load):
        parent,_,leaf = relative.rpartition('/')
        leaf = leaf.casefold()
        if (leaf in portability.MANIFESTS or leaf in portability.LOCKS or leaf.endswith('.csproj')
                or leaf in ('pipfile','bun.lockb','cmakelists.txt','dockerfile')
                or ('/'+relative.casefold()).endswith(('/packages/manifest.json','/projectsettings/projectversion.txt'))):
            if parent in self.folders or len(self.folders)<LIMIT:
                self.folders.setdefault(parent,set()).add('.csproj' if leaf.endswith('.csproj') else leaf)
            else:
                self.gaps.add('Environment folder limit reached. Review remaining components manually.')
        # Track even repeated declarations without reparsing file contents.
        combined = self.runtime
        self.runtime = set()
        try:
            super().inspect(relative,folder,size,load)
            if parent in self.folders:
                for label in self.runtime:
                    self.locations.setdefault(label,set()).add(parent or '.')
        finally:
            combined.update(self.runtime)
            self.runtime = combined

    def parse(self,name,text):
        if self.requirements is not None and name.endswith('/requirements.txt'):
            self.requirements[name[1:]] = text
        if name.endswith('/package.json'):
            obj = json.loads(text)
            if isinstance(obj,dict) and 'packageManager' in obj and len(self.managers)<LIMIT:
                raw = obj['packageManager']
                match = isinstance(raw,str) and re.fullmatch(
                    r'(npm|pnpm|yarn|bun)@([0-9]{1,6}(?:\.[0-9]{1,6}){2})(?:\+sha[0-9]+\.[a-fA-F0-9]+)?',raw)
                self.managers[name[1:].rpartition('/')[0]] = (match[1],match[2]) if match else ('Unknown','')
        super().parse(name,text)


def manager_step(folder,names,locks,pin=None):
    node = locks is NODE
    title = 'Node.js' if node else 'Python'
    found = sorted(names.intersection(locks))
    managers = {locks[name] for name in found}
    evidence = list(found)
    if pin:
        managers.add(pin[0])
        evidence.append('packageManager · '+' '.join(pin).strip())
    if len(managers)>1 or 'Unknown' in managers:
        return Step(title+' manager',folder,'Hold',
                    'Resolve conflicting or unsupported package manager declarations with the source project.',tuple(evidence))
    manager = next(iter(managers),None)
    if not manager:
        manager = 'pip' if not node and 'requirements.txt' in names else 'Unconfirmed'
    manifests = {'package.json'} if node else {'pyproject.toml','requirements.txt','pipfile'}
    evidence.extend(sorted(names.intersection(manifests)))
    paired = {'Poetry':{'pyproject.toml'},'uv':{'pyproject.toml'},'Pipenv':{'pipfile'}}.get(manager,manifests)
    if not found or not names.intersection(paired):
        state = 'Review'
        action = 'Check parent workspace files and confirm the original manager and versions before restoring packages.'
    else:
        state = 'Prepare'
        action = f'Use {manager} with the reviewed lockfile in a separate working copy. Preserve the lockfile and verify resolved versions.'
    if not node:
        action = 'Create a fresh isolated Python environment. '+action
    return Step(title+' · '+manager,folder,state,action,tuple(evidence))


def components(inventory,cancel):
    for parent,names in sorted(inventory.folders.items()):
        checkpoint(cancel)
        folder = parent or '.'
        if names.intersection(NODE) or 'package.json' in names:
            yield manager_step(folder,names,NODE,inventory.managers.get(parent.casefold()))
        if names.intersection(PYTHON) or names.intersection({'requirements.txt','pyproject.toml','pipfile'}):
            yield manager_step(folder,names,PYTHON)
        for marker,lock,title,action in (
            ('cargo.toml','cargo.lock','Cargo','Restore the Rust workspace with Cargo and review build scripts.'),
            ('.csproj','packages.lock.json','NuGet','Check SDK workloads, package sources and the target framework before restore.'),
            ('manifest.json','packages-lock.json','Unity packages','Match the Unity editor release and review local assets and package sources.'),
            ('cmakelists.txt','','CMake','Select a compatible compiler and configure a fresh out-of-tree build.'),
            ('dockerfile','','Docker','Review base images, scripts and required services before building locally.')):
            if marker in names:
                evidence = (marker,lock) if lock in names else (marker,)
                yield Step(title,folder,'Prepare' if lock in names else 'Review',action,evidence)


def build(previous,progress=lambda msg:None,cancel=None,*,approved=None,inventory=None):
    if inventory is None:
        inventory = Inventory()
    report = validation.validate(previous.archive,previous.root,progress,cancel,
                                 fingerprint=previous.digest,inventory=inventory)
    if report.identity!=previous.identity:
        raise ValueError('Destination was replaced. Validate the new folder first.')
    info = report.declarations
    steps = []
    if report.interrupted or report.issues or report.matched!=report.expected:
        steps.append(Step('Protect the restored copy','.','Hold',
                          'Review recovery, edits and additions before rebuilding. Preserve local work.',
                          (report.integrity,f'{len(report.interrupted)} recovery candidates')))
    if info.blockers or info.gaps:
        steps.append(Step('Complete discovery','.','Hold','Resolve gaps against the source project.',info.blockers+info.gaps))
    if info.review or info.git:
        steps.append(Step('External requirements','.','Review',
                          'Confirm private settings, repository access and external dependencies independently.',info.review+info.git))
    sources = {}
    for label,folders in inventory.locations.items():
        checkpoint(cancel)
        for key in compatibility.requirements(replace(info,runtime=(label,),git=())):
            sources.setdefault(key,set()).update(folders)
    checks = () if approved is None else compatibility.check_tools(info,approved,progress,cancel)
    indexed = {(c.name,c.required):c for c in checks}
    for tool,spec in compatibility.requirements(info):
        checkpoint(cancel)
        check = indexed.get((tool,spec or 'Required'))
        state = 'Unchecked'
        if check:
            state = 'Hold' if check.state==compatibility.BLOCK else check.state
        evidence = (spec or 'Version unspecified',check.observed if check else 'No version check run')
        folders = sorted(sources.get((tool,spec),()))
        if folders:
            evidence += ('Declared in '+', '.join(folders),)
        scope = folders[0] if len(folders)==1 else '.'
        steps.append(Step(tool,scope,state,check.advice if check else
                          'Check this PC or confirm the tool and version manually.',evidence))
    steps.extend(components(inventory,cancel))
    if any(s.scope!='.' for s in steps):
        steps.append(Step('Component versions','.','Review',
                          'Tool checks combine declarations across folders. Use separate environments where versions differ.',
                          ('Check each component against its own manifest before sharing runtimes.',)))
    if report.dependencies:
        steps.append(Step('Dependency evidence','.','Review',
                          'Root metadata only. Check nested components and external environments separately.',
                          tuple(f'{d.name} · {d.state} · {d.detail}' for d in report.dependencies)))
    steps.append(Step('Build and launch','.','Manual',
                      'After resolving holds, review scripts and restore private settings securely. Build, test and launch in a separate working copy.',
                      ('No installation, build or launch performed.',)))
    checkpoint(cancel)
    return Plan(report,tuple(steps))


def save(plan,folder):
    folder = Path(folder)
    backup.directory(folder)
    if folder.is_relative_to(plan.report.root) or any(p.casefold()==backup.VAULT.casefold() for p in folder.parts):
        raise ValueError('Save outside the project and vault.')
    path = folder/f'Environment-{uuid4().hex}.json'
    backup.write_file(path,lambda out:out.write(json.dumps(plan.document(),indent=2).encode()))
    return path
