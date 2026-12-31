"""Local per-copy repair evidence. History never serves as an executable plan."""
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from duplicates import Cancelled, checkpoint
import migration_history as history
import migration_build_repair as repair
import project_backup as backup


def now():
    return datetime.now(timezone.utc).isoformat()


def tracked(directory,report):
    if not directory or not (directory/'migration-history.sqlite3').exists():
        return None
    with history.database(directory) as db:
        row = db.execute('SELECT id FROM copies WHERE root=? AND digest=? AND identity=?',
                         (str(report.root),report.digest,json.dumps(report.identity))).fetchone()
        return row[0] if row else None


def signature(before):
    diagnosis = before.repair
    r = before.review
    fields = [r.report.digest,r.entry,r.kind,r.tool_hash,r.fingerprint,
              diagnosis.stage,diagnosis.category,diagnosis.signal]
    return sha256(json.dumps(fields).encode()).hexdigest()


@dataclass(frozen=True)
class Attempt:
    id: str
    copy: int
    started: str
    finished: str | None
    signature: str
    outcome: str
    evidence: dict
    target: str | None
    fingerprint: str | None
    published: str | None

    @property
    def status(self):
        if self.target:
            return 'Kept' if self.published else 'Check publication'
        return self.outcome


def timeline(directory,key,cancel=None):
    rows = []
    with history.database(directory) as db:
        for row in db.execute('SELECT * FROM build_trials WHERE copy=? ORDER BY started DESC,rowid DESC',(key,)):
            checkpoint(cancel)
            try:
                evidence = json.loads(row[6])
                if not isinstance(evidence['before']['repair_plan']['signal'],str):
                    raise ValueError
                if not isinstance(evidence['before']['steps'],list):
                    raise ValueError
                rows.append(Attempt(*row[:6],evidence,*row[7:]))
            except (KeyError,ValueError,TypeError,RecursionError):
                raise ValueError('Unreadable build history. Revalidate the original copy independently.') from None
    return tuple(rows)


def suggestions(directory,key,match):
    # Keep partial checks distinct from end-to-end successes.
    with history.database(directory) as db:
        rows = db.execute("""SELECT outcome,evidence,started FROM build_trials
                            WHERE copy=? AND signature=? AND outcome IN ('All checks passed','Build checks passed')
                            ORDER BY outcome,started DESC""",(key,match))
        best = {}
        for outcome,data,stamp in rows:
            evidence = json.loads(data)
            action = evidence['action']
            if action not in best:
                best[action] = (action,outcome,stamp,evidence['input_sha256'])
        return tuple(best.values())


def begin(directory,trial,launch):
    report = trial.review.report
    key = tracked(directory,report)
    if key is None:
        raise ValueError('Track this migration before recording trials.')
    change = trial.correction
    evidence = dict(before=trial.before.document(),action=trial.action,launch=launch,
                    input_sha256=change.digest if change else trial.review.fingerprint,
                    source=change.relative if change else None)
    token = uuid4().hex
    with history.database(directory) as db:
        db.execute("""INSERT INTO build_trials(id,copy,started,signature,outcome,evidence)
                      VALUES(?,?,?,?,'Unfinished',?)""",
                   (token,key,now(),signature(trial.before),json.dumps(evidence)))
    return token


def finish(directory,token,state,comparison=None):
    with history.database(directory) as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT evidence FROM build_trials WHERE id=? AND finished IS NULL',(token,)).fetchone()
        if not row:
            raise ValueError('This trial was already closed or forgotten.')
        evidence = json.loads(row[0])
        if comparison:
            evidence.update(comparison.document())
        db.execute('UPDATE build_trials SET finished=?,outcome=?,evidence=? WHERE id=?',
                   (now(),state,json.dumps(evidence),token))


def execute(directory,trial,progress=lambda msg:None,cancel=None,*,approved=False,launch=False):
    if approved is not True or type(launch) is not bool or trial.action not in repair.options(trial.before):
        raise ValueError('Review the trial first.')
    if trial.before.repair.stage=='Launch' and not launch:
        raise ValueError('Approve the launch again first.')
    if not directory:
        return repair.execute(trial,progress,cancel,approved=True,launch=launch)
    token = begin(directory,trial,launch)
    try:
        result = repair.execute(trial,progress,cancel,approved=True,launch=launch)
    except Exception as exc:
        try:
            finish(directory,token,'Cancelled' if isinstance(exc,Cancelled) else 'Stopped')
        except (ValueError,sqlite3.Error):
            pass  # Preserve the original failure. Unfinished rows require review.
        raise
    finish(directory,token,result.outcome,result)
    return replace(result,attempt=token)


def fingerprint(root,progress,cancel):
    identity = backup.directory(root)
    folders,files = backup.scan(root,progress,cancel)
    if identity!=backup.directory(root):
        raise ValueError('Folder changed during verification.')
    digest = sha256(json.dumps(folders).encode())
    for item in files:
        checkpoint(cancel)
        digest.update(json.dumps([item.name,item.size,item.digest]).encode())
    return digest.hexdigest()


def accept(directory,result,parent,progress=lambda msg:None,cancel=None,*,approved=False):
    if not result.attempt:
        return repair.accept(result,parent,progress,cancel,approved=approved)
    def ready(stage,target):
        digest = fingerprint(stage,progress,cancel)
        with history.database(directory) as db:
            changed = db.execute("""UPDATE build_trials SET target=?,fingerprint=?
                                    WHERE id=? AND outcome=? AND target IS NULL AND finished IS NOT NULL""",
                                 (str(target),digest,result.attempt,result.outcome))
            if not changed.rowcount:
                raise ValueError('Publication already attempted or history removed. Review history first.')
    target = repair.accept(result,parent,progress,cancel,approved=approved,on_ready=ready)
    try:
        with history.database(directory) as db:
            changed = db.execute('UPDATE build_trials SET published=? WHERE id=? AND target=?',
                                 (now(),result.attempt,str(target)))
            if not changed.rowcount:
                raise ValueError
    except (ValueError,sqlite3.Error) as exc:
        raise ValueError(f'Copy created at {target}. History confirmation failed. Inspect before retrying.') from exc
    return target


def verify_copy(attempt,progress=lambda msg:None,cancel=None):
    if not attempt.target or not attempt.fingerprint:
        raise ValueError('No recorded working copy.')
    path = Path(attempt.target)
    if not path.name.startswith('Repaired-'):
        raise ValueError('Unexpected working copy path.')
    try:
        actual = fingerprint(path,progress,cancel)
    except FileNotFoundError:
        return 'Unavailable'
    return 'Contents match' if actual==attempt.fingerprint else 'Contents changed'


def restart(entry,attempt,folder=None,progress=lambda msg:None,cancel=None,*,directory=None):
    # Re-discover entry, tool, commands and input hashes. Never run code or apply a stored diff.
    if attempt.copy!=entry.key:
        raise ValueError('Choose an attempt for this migration.')
    report = history.validate(entry,progress,cancel)
    original = attempt.evidence['before']
    if original['package_sha256']!=report.digest:
        raise ValueError('History belongs to a different ZIP.')
    plan = repair.checks.setup.Plan(report,())
    return repair.checks.preview(plan,original['entry'],folder,progress,cancel,directory=directory)


def reconcile(directory,attempt,progress=lambda msg:None,cancel=None):
    """Only a complete match may confirm an interrupted publication."""
    status = verify_copy(attempt,progress,cancel)
    if status=='Contents match' and not attempt.published:
        checkpoint(cancel)
        with history.database(directory) as db:
            db.execute("""UPDATE build_trials SET published=? WHERE id=? AND copy=? AND target=?
                          AND fingerprint=? AND published IS NULL""",
                       (now(),attempt.id,attempt.copy,attempt.target,attempt.fingerprint))
    return status
