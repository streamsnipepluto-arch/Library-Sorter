"""Bounded, transient compiler output. Only fixed labels and advice leave this module."""
from dataclasses import dataclass
import os
import re

WINDOW = 32768


class Sample:
    def __init__(self):
        self.head = bytearray()
        self.tail = bytearray()
        self.truncated = False

    def add(self,block):
        n = min(WINDOW-len(self.head),len(block))
        self.head.extend(block[:n])
        self.tail.extend(block[n:])
        if len(self.tail)>WINDOW:
            self.truncated = True
            del self.tail[:-WINDOW]

    def lines(self):
        data = self.head+(b'\n' if self.truncated else b'')+self.tail
        return re.sub(rb'\x1b\[[0-9;]*m',b'',data).decode('utf8','replace')


def drain(pipe,sample):
    """Read a bounded batch without waiting on child processes that inherited the pipe."""
    fd = pipe.fileno()
    if os.name=='nt':
        import ctypes
        import msvcrt
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(fd))
        available = ctypes.c_ulong()
        peek = ctypes.windll.kernel32.PeekNamedPipe
    else:
        os.set_blocking(fd,False)
    for _ in range(64):
        if os.name=='nt':
            if not peek(handle,None,0,None,ctypes.byref(available),None) or not available.value:
                return False
        try:
            block = os.read(fd,16384)
        except BlockingIOError:
            return False
        if not block:
            return False
        sample.add(block)
    return True


@dataclass(frozen=True)
class Repair:
    stage: str
    category: str
    signal: str
    explanation: str
    actions: tuple
    truncated: bool
    applied: bool = False


# Match only known signatures. Never pass through paths, module names or suggested commands.
RULES = {
    'Python': (
        (r'^ModuleNotFoundError:', 'ModuleNotFoundError','packages'),
        (r'^(?:SyntaxError|IndentationError|TabError):','Python syntax error','syntax'),
        (r'^ImportError:', 'ImportError','imports'),
        (r'^FileNotFoundError:', 'FileNotFoundError','files')),
    'Node': (
        (r'\bERR_REQUIRE_ESM\b|Cannot use import statement outside a module','Node module format','modules'),
        (r'\b(?:ERR_)?MODULE_NOT_FOUND\b|^Error: Cannot find module','Module resolution error','packages'),
        (r'^SyntaxError:', 'JavaScript syntax error','syntax'),
        (r'\bENOENT\b','ENOENT','files'),
        (r'\bEADDRINUSE\b','EADDRINUSE','port')),
    'Cargo': (
        (r'lock file .*needs to be updated|cannot update the lock file|cannot create the lock file','Cargo locked mode','lock'),
        (r'no matching package named|failed to download|failed to get .* as a dependency','Cargo dependency resolution','packages'),
        (r'error: linker .*not found|linking with .*failed','Rust linker','linker'),
        (r'error\[E043[23]\]','Rust unresolved import','imports'),
        (r'error\[E\d{4}\]|^error: expected ','Rust compiler error','compiler')),
    'NuGet': (
        (r'\bNU1004\b','NU1004','lock'),
        (r'\bNU110[12]\b','NU1101 / NU1102','packages'),
        (r'\bNU1301\b','NU1301','feed'),
        (r'\bNETSDK1045\b','NETSDK1045','sdk'),
        (r'\bCS(?:0246|0234)\b','C# unresolved reference','imports'),
        (r'\berror CS\d{4}\b','C# compiler error','compiler')),
}
ADVICE = {
    'packages': ('A required dependency or local module could not be resolved.',
                 'Check the missing reference against local files, the manifest and the locked versions.'),
    'syntax': ('The selected runtime could not parse the source.',
               'Check the indicated syntax in your editor and compare the project’s required runtime version.'),
    'imports': ('An import or reference could not be resolved.',
                'Check exported names, spelling, project references and installed versions.'),
    'modules': ('The JavaScript module format may differ from what Node expects.',
                'Compare the entry extension and package type with its import or require statements.'),
    'files': ('A required file or directory may be missing.',
              'Check relative paths from the entry folder and compare assets against the original project.'),
    'port': ('The application reported that a network address is already in use.',
             'Check the configured port and use a separate test port in a working copy.'),
    'lock': ('The locked dependency set may be missing or out of date.',
             'Compare the manifest and lockfile with the same source revision before regenerating either.'),
    'compiler': ('The compiler rejected the project.',
                 'Review the first compiler error in the IDE and fix the source in a working copy.'),
    'linker': ('Native linking failed.',
               'Confirm the target architecture, native libraries and linker installation.'),
    'sdk': ('The selected SDK may not support the target framework.',
            'Compare the target framework with the installed SDKs and any global.json pin.'),
    'feed': ('NuGet could not access a package source.',
             'Check that NuGet.Config and the staged feed belong together and are readable.'),
    'timeout': ('The time limit expired. A persistent service may still be healthy.',
                'Check whether this command should exit. Test services manually with a health probe.'),
    'unknown': ('The exit status alone does not identify the cause.',
                'Reproduce this stage privately in a disposable copy and inspect the first error.'),
}


def diagnose(review,step,sample):
    if step.state not in ('Failed','Timed out'):
        return None
    if step.state=='Timed out':
        signal,category = 'Time limit','timeout'
    else:
        text = sample.lines()
        signal,category = next(((label,key) for pattern,label,key in RULES[review.kind]
                                if re.search(pattern,text,re.M)),('Unrecognized failure','unknown'))
    explanation,first = ADVICE[category]
    actions = [first]
    if category in ('packages','imports','lock','feed'):
        source = {'Python':'Python environment','Node':'node_modules tree',
                  'NuGet':'local NuGet feed','Cargo':'Cargo vendor folder'}[review.kind]
        actions.append(('Recheck the selected ' if review.folder else 'Prepare and select the ')+
                       source+' for this component if external dependencies are required.')
    actions.append('Repeat Build checks on a verified copy. '+(
        'Opt into launch again only after the earlier checks pass.' if step.name=='Launch'
        else 'Confirm this stage passes before testing launch.'))
    return Repair(step.name,category,signal,explanation,tuple(actions),sample.truncated)
