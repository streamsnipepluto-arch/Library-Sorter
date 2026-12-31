"""Trial one reviewed change, repeat the checks and optionally publish a clean sibling copy."""
from dataclasses import dataclass, field
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

from duplicates import checkpoint
import migration_readiness as checks
import migration_import as importer
import project_backup as backup

SOURCE = {'Python':('.py',),'Node':('.js','.mjs','.cjs'),'Cargo':('.rs',),'NuGet':('.cs',)}
LIMIT = 128*1024


def options(before):
    if not before.repair or not any(s.state=='Failed' and s.name==before.repair.stage for s in before.steps):
        return ()
    category = before.repair.category
    actions = []
    if category in ('packages','imports','feed'):
        actions.append('Prepared dependencies')
    if category in ('syntax','compiler','imports','packages','modules'):
        actions.append('Corrected source file')
    return tuple(actions)


def read_source(path):
    backup.directory(path.parent)
    if backup.checked(path,False).st_size>LIMIT:
        raise ValueError('Select a UTF-8 source file of up to 128 KiB.')
    with path.open('rb') as stream:
        data = stream.read(LIMIT+1)
    if len(data)>LIMIT or b'\0' in data:
        raise ValueError('Unsupported source file.')
    data.decode('utf8')
    return data


@dataclass(frozen=True)
class Correction:
    relative: str
    original: str
    data: bytes = field(repr=False)
    diff: str = field(repr=False)

    @property
    def digest(self):
        return sha256(self.data).hexdigest()

    def apply(self,root,cancel):
        importer.validate_name(self.relative)
        path = root/self.relative
        if backup.stream(path,cancel)!=self.original:
            raise ValueError('Source no longer matches the reviewed file.')
        path.unlink()
        backup.write_file(path,lambda out:out.write(self.data))
        if backup.stream(path,cancel)!=self.digest:
            raise ValueError('Corrected file failed verification.')


@dataclass(frozen=True)
class Trial:
    before: checks.Result
    review: checks.Review
    correction: Correction | None

    @property
    def action(self):
        return 'Corrected source file' if self.correction else 'Prepared dependencies'


def prepare(before,progress=lambda msg:None,cancel=None,*,folder=None,original=None,replacement=None):
    old = before.review
    action = 'Prepared dependencies' if folder else 'Corrected source file'
    if action not in options(before):
        raise ValueError('This diagnosis requires manual review.')
    review = checks.preview(checks.setup.Plan(old.report,()),old.entry,folder or old.folder,progress,cancel)
    if (review.tool,review.tool_hash,review.kind)!=(old.tool,old.tool_hash,old.kind):
        raise ValueError('The tool changed. Run a new baseline check.')
    if folder:
        if original or replacement or review.fingerprint==old.fingerprint:
            raise ValueError('Choose one different package environment.')
        return Trial(before,review,None)
    if not original or not replacement or review.fingerprint!=old.fingerprint:
        raise ValueError('A source trial requires two files and unchanged dependency evidence.')
    original,replacement = Path(original),Path(replacement)
    relative = original.relative_to(review.report.root).as_posix()
    importer.validate_name(relative)
    if (not original.is_relative_to((review.report.root/review.entry).parent)
            or original.suffix not in SOURCE[review.kind] or replacement.suffix!=original.suffix):
        raise ValueError('Choose a source file in the selected component and a correction of the same type.')
    previous = read_source(original)
    data = read_source(replacement)
    if data==previous or not data.strip():
        raise ValueError('Choose a nonempty correction that differs from the original.')
    # Preserve the exact reviewed bytes in memory. Never reopen the replacement at execution.
    def lines(blob):
        return [ascii(line) for line in blob.decode('utf8').splitlines(True)]
    diff = '\n'.join(unified_diff(lines(previous),lines(data),'Original','Proposed',lineterm=''))
    return Trial(before,review,Correction(relative,sha256(previous).hexdigest(),data,diff))


def compare(before,after):
    def failed(steps):
        return next((i for i,s in enumerate(steps) if s.state!='Passed'),len(steps))
    old,new = failed(before.steps),failed(after.steps)
    if new==len(after.steps):
        return 'All checks passed'
    if after.steps[new].state=='Not run':
        return 'Build checks passed' if new>old else 'Incomplete'
    if new>old:
        return 'Later failure'
    if new<old:
        return 'Regression'
    return 'Still failing'


@dataclass(frozen=True)
class Comparison:
    trial: Trial
    after: checks.Result
    attempt: str | None = None

    @property
    def report(self):
        return self.after.report

    @property
    def outcome(self):
        return compare(self.trial.before,self.after)

    @property
    def passed(self):
        return self.outcome in ('All checks passed','Build checks passed')

    def document(self):
        change = self.trial.correction
        return dict(schema=1,action=self.trial.action,outcome=self.outcome,
                    correction=dict(file=change.relative,original_sha256=change.original,
                                    proposed_sha256=change.digest) if change else None,
                    before=self.trial.before.document(),after=self.after.document())


def execute(trial,progress=lambda msg:None,cancel=None,*,approved=False,launch=False):
    if approved is not True or trial.action not in options(trial.before):
        raise ValueError('Approve one supported trial first.')
    if trial.before.repair.stage=='Launch' and launch is not True:
        raise ValueError('A launch failure requires fresh approval to launch again.')
    after = checks.verify(trial.review,progress,cancel,approved=True,launch=launch,correction=trial.correction)
    return Comparison(trial,after)


def accept(comparison,parent,progress=lambda msg:None,cancel=None,*,approved=False,on_ready=None):
    if approved is not True or not comparison.passed:
        raise ValueError('Only an approved passing trial can be kept.')
    trial = comparison.trial
    review = trial.review
    parent = Path(parent)
    identity = backup.directory(parent)
    if (parent.is_relative_to(review.report.root) or (review.folder and parent.is_relative_to(review.folder))
            or any(p.casefold()==backup.VAULT.casefold() for p in parent.parts)):
        raise ValueError('Choose private storage outside the project, packages and vault.')
    if shutil.disk_usage(parent).free<review.size+LIMIT:
        raise ValueError('Insufficient space for a new copy.')
    target = parent/('Repaired-'+uuid4().hex[:12])
    with tempfile.TemporaryDirectory(dir=parent,prefix='.repair-') as temp:
        checkpoint(cancel)
        stage = checks.stage_copy(review,Path(temp),progress,cancel,trial.correction)
        checkpoint(cancel)
        if on_ready:
            on_ready(stage,target)
            checkpoint(cancel)
        if backup.directory(parent)!=identity or importer.conflict(target,cancel):
            raise ValueError('Destination changed. Choose another folder.')
        importer.publish(stage,target)
    return target
