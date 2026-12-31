"""Explain preflight evidence without running a compiler or reading other project trees."""
from collections import defaultdict
from dataclasses import dataclass, replace
import json
import platform
import re
import sqlite3

from duplicates import checkpoint
import migration_environment as setup


@dataclass(frozen=True)
class Finding:
    level: str
    scope: str
    title: str
    evidence: str
    advice: str
    rule: str = "manual"
    tool: str = ""


@dataclass(frozen=True)
class Context:
    digest: str
    root: object
    tools: frozenset
    executable: str = ''
    prepared: bool = False


@dataclass(frozen=True)
class Forecast:
    rows: tuple
    history: str
    digest: str = ''
    entry: str = ''
    executable: str = ''
    environment: str = ''
    protected: tuple = ()
    checked_pc: bool = False

    @property
    def summary(self):
        return ' · '.join(f'{sum(r.level==level for r in self.rows)} {name}'
                          for level,name in [('Conflict','conflicts'),('Review','to review'),('History','recurring')])

    def destination(self,checks):
        extra = [Finding('Conflict' if c.state=='Blocked' else 'Review','This PC',c.name,
                         f'Required {c.required} · Observed {c.observed}',c.advice,'runtime',{'Node.js':'Node','.NET SDK':'NuGet','Rust':'Cargo'}.get(c.name,c.name))
                 for c in checks if c.state!='Matched' and c.name not in ('Storage','Project portability')]
        base = [r for r in self.rows if not (r.rule=='runtime' and r.scope=='This PC')]
        return replace(self,rows=ordered([*base,*extra]),checked_pc=True)


def ordered(rows):
    return tuple(sorted(rows,key=lambda r:(('Conflict','Review','History').index(r.level),r.scope,r.title)))


class Inventory(setup.Inventory):
    """Collect scoped signals in the checked ZIP pass. Keep lock parsing separately bounded."""
    def __init__(self):
        super().__init__()
        self.tools = set()
        self.packages = set()
        self.npm = {}
        self.locked = {}
        self.remaining = setup.portability.TOTAL_LIMIT
        self.conflicts = set()
        self.python_versions = defaultdict(set)

    def inspect(self,relative,folder,size,load):
        parent,_,leaf = relative.rpartition('/')
        self.scope = parent or '.'
        leaf = leaf.casefold()
        for suffix,tool in (('.py','Python'),(('.js','.mjs','.cjs'),'Node'),('.csproj','NuGet'),('/cargo.toml','Cargo')):
            if ('/'+leaf).endswith(suffix):
                self.tools.add(tool)
        super().inspect(relative,folder,size,load)
        if leaf!='package-lock.json' or parent not in self.folders:
            return
        if not load or size>min(self.remaining,setup.portability.FILE_LIMIT):
            return
        self.remaining -= size
        try:
            obj = json.loads(load().decode('utf-8-sig'))
            packages = obj.get('packages')
            if obj.get('lockfileVersion') in (2,3) and isinstance(packages,dict):
                self.locked[self.scope] = {k:v.get('version') for k,v in packages.items()
                                           if isinstance(v,dict) and k.startswith('node_modules/')}
        except (ValueError,AttributeError,RecursionError,TypeError,OverflowError):
            pass

    def dependency(self,kind,name,constraint=''):
        super().dependency(kind,name,constraint)
        self.packages.add((self.scope,'Node' if kind=='npm' else kind))

    def parse(self,name,text):
        super().parse(name,text)
        if name.endswith('/package.json'):
            deps = json.loads(text).get('dependencies',{})
            self.npm[self.scope] = {k:setup.portability.version(v) for k,v in deps.items()}
        if name.endswith('/requirements.txt'):
            pins = {}
            for line in text.splitlines():
                m = re.fullmatch(r'([a-zA-Z0-9_.-]+)\s*==\s*([0-9]{1,6}(?:\.[0-9]{1,6}){0,2})',line.strip())
                if m:
                    key = re.sub('[-_.]+','-',m[1].lower())
                    value = setup.compatibility.release(m[2])
                    value += (0,)*(3-len(value))
                    if pins.setdefault(key,value)!=value:
                        self.conflicts.add(self.scope)
        for label in self.runtime:
            if label.startswith('Python '):
                self.python_versions[self.scope].add(label[7:])


def npm_check(inv,scope):
    locked = inv.locked.get(scope)
    required = inv.npm.get(scope,{})
    if locked is None:
        return 'Review','npm lock not verified','Expected a readable v2 or v3 lock within inspection limits.'
    mismatches = unresolved = 0
    for key,spec in required.items():
        actual = setup.portability.version(locked.get('node_modules/'+key))
        match = setup.validation.version_matches('npm',spec,actual) if spec and actual else None
        mismatches += match is False
        unresolved += match is None
    if mismatches or unresolved:
        return ('Conflict' if mismatches else 'Review','npm version drift' if mismatches else 'Check npm versions',
                f'{mismatches} incompatible and {unresolved} unverified direct requirements in package-lock.json.')


def recurring(directory,context,cancel,rows):
    import migration_knowledge as knowledge
    if directory is None:
        return 'Local history unavailable.'
    if not (directory/'migration-history.sqlite3').exists():
        return 'No local history yet. Only current checks are available.'
    try:
        catalog = knowledge.catalog(directory,cancel=cancel,forecast=context)
    except (OSError,sqlite3.Error,ValueError):
        return 'Local history unavailable. Review the migration history database.'
    issues = defaultdict(list)
    for item in catalog.rows:
        checkpoint(cancel)
        issues[item.issue].append(item)
    for issue,patterns in issues.items():
        count = len(set().union(*(p.archives for p in patterns)))
        if count<2:
            continue
        detail = [f'{count} distinct other ZIPs recorded this failure.']
        for p in patterns:
            if p.action:
                detail.append(f'{p.action} · {p.verdict} · {len(p.launched)} ZIPs passed launch')
        rows.append(Finding('History',issue.tool+' / '+issue.stage,issue.signal,'\n'.join(detail),
                            knowledge.diagnostics.ADVICE[issue.category][1],'history',issue.tool))
    scope = 'Same executable and package mode' if context.executable else 'Tool family only'
    return scope+' · At least two other ZIPs per signal'+(f' · {catalog.skipped} skipped records' if catalog.skipped else '')


def assess(inv,digest,root,directory=None,cancel=None,*,review=None):
    checkpoint(cancel)
    rows = []
    tools = set(inv.tools)
    active = (review.entry.rpartition('/')[0] or '.') if review else None
    steps = tuple(setup.components(inv,cancel))
    if review and review.kind in ('Python','Node'):
        # A src/ entry often inherits its nearest parent's manifest.
        scopes = {s.scope for s in steps if s.title.startswith(review.kind)}
        scopes.update(scope for scope,kind in inv.packages if kind==review.kind)
        if review.kind=='Python':
            scopes.update(inv.python_versions)
        while active!='.' and active not in scopes:
            active = active.rpartition('/')[0] or '.'
    for step in steps:
        tool = step.title.split()[0]
        tool = 'Node' if tool=='Node.js' else tool
        if tool not in ('Python','Node','Cargo','NuGet'):
            continue
        tools.add(tool)
        scope = step.scope
        if review and (scope!=active or tool!=review.kind):
            continue
        if step.state=='Hold':
            rows.append(Finding('Review' if inv.managers.get(scope.casefold(),('',))[0]=='Unknown' and tool=='Node'
                                else 'Conflict',scope,step.title,' · '.join(step.evidence),step.action,'manager',tool))
        elif step.state=='Review':
            rows.append(Finding('Review',scope,tool+' setup incomplete',' · '.join(step.evidence),
                                'Check workspace lockfiles before using a locked offline build.' if tool=='Cargo'
                                else step.action,'setup',tool))
        if tool=='Node' and 'package-lock.json' in inv.folders.get('' if scope=='.' else scope,set()):
            check = npm_check(inv,scope)
            if check:
                rows.append(Finding(check[0],scope,*check[1:],
                                    'Compare direct dependencies with the lock and verify workspace links and overrides.','lock',tool))
        if tool=='Python' and scope in inv.conflicts:
            rows.append(Finding('Conflict',scope,'Conflicting Python pins',
                                'requirements.txt pins the same distribution to different versions.',
                                'Reconcile exact pins in the source and rebuild the migration package.','pins',tool))
    if review:
        tools = {review.kind}
        if not review.fingerprint and (active,review.kind) in inv.packages:
            rows.append(Finding('Review',active,'No prepared dependencies',
                                'This component declares packages. The trial has no prepared package folder.',
                                'Verify which packages the entry uses and prepare matching offline dependencies.','packages',review.kind))
        if review.kind=='Python':
            actual = platform.python_version()
            for spec in sorted(inv.python_versions.get(active,())):
                match = setup.compatibility.satisfies('Python',spec,actual)
                if match is not True:
                    rows.append(Finding('Conflict' if match is False else 'Review',active,'Python runtime',
                                        f'Required {spec} · Running {actual}','Check the interpreter before compilation.','interpreter','Python'))
    if inv.gaps:
        rows.append(Finding('Review','ZIP','Partial inspection','\n'.join(sorted(inv.gaps)),
                            'Inspect unsupported declarations manually.','inspection'))
    ctx = Context(digest,root,frozenset(tools),review.tool_hash if review else '',bool(review and review.fingerprint))
    status = recurring(directory,ctx,cancel,rows)
    protected = (root,review.folder) if review and review.folder else (root,)
    return Forecast(ordered(rows),status,digest,review.entry if review else '',ctx.executable,
                    (review.fingerprint or '') if review else '',protected)
