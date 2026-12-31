"""Local destination preflight. Resolve a fixed tool list before asking for consent."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

from duplicates import checkpoint, size_text
import project_backup as backup

TOOLS = {'Python': ('python', 'python3'), 'Node.js': ('node',), 'Git': ('git',),
         'Git LFS': ('git-lfs',), 'Rust': ('rustc',), 'Cargo': ('cargo',),
         '.NET SDK': ('dotnet',), 'Docker': ('docker',), 'CMake': ('cmake',)}
MATCH, REVIEW, BLOCK = 'Matched', 'Review', 'Blocked'


@dataclass(frozen=True)
class Check:
    name: str
    required: str
    observed: str
    state: str
    advice: str


@dataclass(frozen=True)
class Result:
    folder: Path
    required: int | None
    free: int
    checks: tuple

    @property
    def status(self):
        states = {c.state for c in self.checks}
        return 'Resolve first' if BLOCK in states else 'Review required' if REVIEW in states else 'Ready for trial'


def requirements(report):
    requested = set()
    for label in report.runtime:
        if label.startswith('.NET target '):
            requested.add(('.NET SDK', ''))
            requested.add(('Target framework', label.split()[-1]))
        elif label == '.NET':
            requested.add(('.NET SDK', ''))
        elif label == 'Container build tools':
            requested.add(('Docker', ''))
        elif label == 'CMake and a compatible compiler':
            requested.update([('CMake', ''), ('C++ compiler', '')])
        else:
            for name in ('Node.js', 'Python', 'Rust', 'Unity', '.NET SDK'):
                if label == name or label.startswith(name+' '):
                    requested.add((name, label[len(name):].strip()))
                    if name == 'Rust':
                        requested.add(('Cargo', ''))
                    break
            else:
                requested.add(('Other toolchain', label))
    if report.git:
        requested.add(('Git', ''))
    if 'Git LFS rules' in report.git:
        requested.add(('Git LFS', ''))
    return sorted(requested)


def release(value):
    return tuple(map(int, value.split('.')))


def satisfies(tool, spec, observed):
    """True/False for supported constraints, None when interpretation needs a person."""
    number = r'[0-9]{1,6}(?:\.[0-9]{1,6}){0,2}'
    if not re.fullmatch(number, observed):
        return None
    if not spec:
        return True
    actual = release(observed)
    if '||' in spec or '|' in spec or '^' in spec or '~' in spec:
        return None
    for term in re.split(r'\s*,\s*|\s+(?=[<>!=])', spec.strip()):
        match = re.fullmatch(r'(>=|<=|==|!=|>|<|=)?\s*[vV]?('+number+')', term)
        if not match:
            return None
        op, expected = match[1], release(match[2])
        if not op:
            if tool == 'Rust':
                op = '>='
            elif actual[:len(expected)] != expected:
                return False
            else:
                continue
        if tool == 'Node.js' and len(expected) < 3 and op not in ('>=','<'):
            return None
        a, b = (x + (0,)*(3-len(x)) for x in (actual, expected))
        if not {'==': a == b, '=': a == b, '!=': a != b, '<': a < b,
                '>': a > b, '<=': a <= b, '>=': a >= b}[op]:
            return False
    return True


def resolve(report, folder):
    """Ignore CWD, relative search entries, shell wrappers and project-local binaries."""
    found = {}
    excluded = [p for p in (Path(folder).resolve(), Path.cwd().resolve()) if p.name]
    if report.snapshot_bytes is None:
        excluded.append(Path(report.source).resolve())
    for name, _ in requirements(report):
        if name not in TOOLS or name in found:
            continue
        for raw in os.get_exec_path():
            base = Path(raw.strip('"'))
            if not base.is_absolute() or str(base).startswith(('\\\\','//')):
                continue
            for command in TOOLS[name]:
                candidate = base/(command + ('.exe' if os.name == 'nt' else ''))
                try:
                    if not candidate.is_file() or not os.access(candidate, os.X_OK):
                        continue
                    path = candidate.resolve(strict=True)
                    if (str(path).startswith(('\\\\','//')) or backup.VAULT.casefold() in
                            (part.casefold() for part in path.parts) or
                            any(path.is_relative_to(p) or candidate.is_relative_to(p) for p in excluded)
                            or (os.name == 'nt' and path.suffix.lower() != '.exe')):
                        continue
                    info = backup.checked(path, False)
                    found[name] = (path, info)
                    break
                except (OSError, RuntimeError, ValueError):
                    continue
            if name in found:
                break
    return found


def probe(name, entry):
    path, before = entry
    args = ['-I', '-S', '--version'] if name == 'Python' else ['--version']
    env = {k:v for k,v in os.environ.items() if k.upper() in
           ('SYSTEMROOT','WINDIR','TEMP','TMP','HOME','USERPROFILE','PROGRAMFILES','LOCALAPPDATA')}
    env.update(DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
               RUSTUP_AUTO_INSTALL='0')
    try:
        after = backup.checked(path, False)
        if (not os.path.samestat(before, after) or before.st_mtime_ns != after.st_mtime_ns
                or before.st_size != after.st_size):
            return ''
        with tempfile.TemporaryDirectory() as work:
            run = subprocess.run([str(path), *args], cwd=work, env=env, timeout=5,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if run.returncode:
            return ''
        line = run.stdout[:512].decode('ascii','replace').strip().partition('\n')[0]
        match = re.search(r'(?<![\d.])([0-9]{1,6}\.[0-9]{1,6}(?:\.[0-9]{1,6})?)(?=$|[\s,]|\.windows\.)', line)
        return match[1] if match else ''
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return ''


def footprint(source, cancel):
    """Count logical bytes including generated files and Git objects without opening file contents."""
    stack = [source]
    remaining = backup.LIMIT
    try:
        device = source.lstat().st_dev
        total = 0
        while stack:
            folder = stack.pop()
            backup.directory(folder)
            with os.scandir(folder) as entries:
                for entry in entries:
                    checkpoint(cancel)
                    remaining -= 1
                    if remaining < 0 or entry.name.casefold() == backup.VAULT.casefold():
                        return None
                    path = Path(entry.path)
                    directory = stat.S_ISDIR(path.lstat().st_mode)
                    info = backup.checked(path, directory)
                    if info.st_dev != device:
                        return None
                    if directory:
                        stack.append(path)
                    else:
                        total += info.st_size
        return total
    except (OSError, ValueError):
        return None


def check_tools(report, approved, progress=lambda msg: None, cancel=None):
    """Only query approved tools. Disk space and portability findings are separate."""
    checks = []
    versions = {}
    for tool, spec in requirements(report):
        checkpoint(cancel)
        if tool not in TOOLS:
            checks.append(Check(tool, spec or 'Required', 'Manual', REVIEW,
                                'Confirm the editor, build target or compiler on this PC.'))
            continue
        if tool not in approved:
            checks.append(Check(tool, spec or 'Required', 'Not detected', REVIEW,
                                'Check PATH or install the required tool, then run this check again.'))
            continue
        if tool not in versions:
            progress('Checking '+tool)
            versions[tool] = probe(tool, approved[tool])
        value = versions[tool]
        verdict = satisfies(tool, spec, value)
        if verdict is None:
            state, advice = REVIEW, 'Confirm the version and constraint manually.'
        elif not verdict:
            state, advice = BLOCK, 'Select a compatible runtime or SDK and recheck.'
        else:
            state, advice = MATCH, 'Version check passed. Confirm package and build support in a trial.'
        checks.append(Check(tool, spec or 'Required', value or 'Unknown', state, advice))
    return tuple(checks)


def assess(report, folder, approved, progress=lambda msg: None, cancel=None):
    folder = Path(folder)
    checkpoint(cancel)
    identity = backup.directory(folder)
    if any(p.casefold() == backup.VAULT.casefold() for p in folder.parts):
        raise ValueError('Choose a destination outside the backup vault.')
    needed = report.snapshot_bytes
    if needed is None:
        source = Path(report.source)
        if folder.is_relative_to(source):
            raise ValueError('Choose a destination outside the project.')
        backup.directory(source)
        progress('Measuring project files')
        needed = footprint(source, cancel)
    checks = []
    if report.blockers or report.review or report.gaps or not report.runtime:
        checks.append(Check('Project portability', 'Ready for trial', report.status,
                            BLOCK if report.blockers else REVIEW, 'Return to Portability and review outstanding checks.'))
    checks.extend(check_tools(report, approved, progress, cancel))
    checkpoint(cancel)
    free = shutil.disk_usage(folder).free
    if identity != backup.directory(folder):
        raise ValueError('Destination changed during preflight.')
    state = REVIEW if needed is None else BLOCK if free < needed else MATCH
    advice = ('Free at least '+size_text(needed-free)+' more for project files alone.' if state == BLOCK else
              'Measure the full source manually. Linked or inaccessible files may be present.' if state == REVIEW else
              'Logical file bytes only. Allow additional room for allocation, dependencies and builds.')
    checks.insert(0, Check('Storage', size_text(needed) if needed is not None else 'Unknown',
                           size_text(free)+' free', state, advice))
    return Result(folder, needed, free, tuple(checks))
