"""Opt-in, serialized restore rehearsals. Store outcomes, never recovered data or logs."""
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
import sqlite3
import time

from duplicates import Cancelled, checkpoint
import project_backup as backup
import project_recovery_assessment as assessment
from project_schedule import identity
import recovery_readiness as recovery
from transfer_recovery import exclusive

DB = 'recovery-drills.sqlite3'
TASK = 'Scheduled recovery drill'
INTERVALS = {1:'Daily',7:'Weekly',30:'Every 30 days'}


@contextmanager
def database(directory):
    with closing(sqlite3.connect(directory/DB,timeout=.5)) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE IF NOT EXISTS drills(
              id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, vault TEXT, scratch TEXT,
              vault_id TEXT, scratch_id TEXT, days INTEGER, due INTEGER, paused INTEGER,
              generation INTEGER, UNIQUE(source,vault));
            CREATE TABLE IF NOT EXISTS trials(
              id INTEGER PRIMARY KEY, drill INTEGER, started INTEGER, elapsed REAL,
              status TEXT, coverage TEXT, snapshot TEXT, score INTEGER, finding TEXT,
              regressed INTEGER DEFAULT 0);
            CREATE INDEX IF NOT EXISTS drill_history ON trials(drill,id);
        """)
        with db:
            yield db


def rules(directory):
    if not (directory/DB).is_file():
        return []
    with database(directory) as db:
        return db.execute("""SELECT d.*,t.status,t.regressed,t.score FROM drills d
            LEFT JOIN trials t ON t.id=(SELECT MAX(id) FROM trials WHERE drill=d.id)
            ORDER BY d.paused,d.due,d.id""").fetchall()


def history(directory,rule):
    with database(directory) as db:
        return db.execute('SELECT * FROM trials WHERE drill=? ORDER BY id DESC',(rule['id'],)).fetchall()


def locations(review,scratch,directory):
    if backup.directory(review.vault)!=review.identity:
        raise ValueError('Vault changed. Refresh the assessment.')
    key = backup.directory(scratch)
    if (not scratch.name or any(p.casefold()==backup.VAULT.casefold() for p in scratch.parts)
            or any(scratch==p or p in scratch.parents or scratch in p.parents
                   for p in (directory,review.vault,*(Path(r.source) for r in review.projects)))):
        raise ValueError('Use separate private scratch storage outside all known projects and application data.')
    if any(scratch.iterdir()):
        raise ValueError('Choose an empty scratch folder. Check for files left by a stopped drill.')
    return identity(key)


def enroll(directory,review,source,scratch,days):
    if type(days) is not int or days not in INTERVALS:
        raise ValueError('Choose a supported drill interval.')
    if not any(p.source==source and p.snapshot for p in review.projects):
        raise ValueError('Select a verified recovery point.')
    scratch = Path(scratch)
    with exclusive(directory),database(directory) as db:
        key = locations(review,scratch,directory)
        try:
            db.execute('INSERT INTO drills VALUES(NULL,?,?,?,?,?,?,?,0,0)',
                       (source,str(review.vault),str(scratch),identity(review.identity),key,days,int(time.time())))
        except sqlite3.IntegrityError:
            raise ValueError('Already enrolled. Manage this project under Recovery drills.') from None


def change(directory,rule,action):
    with exclusive(directory),database(directory) as db:
        key = rule['id'],rule['generation']
        if action=='Remove':
            db.execute('DELETE FROM trials WHERE drill=?',(rule['id'],))
            result = db.execute('DELETE FROM drills WHERE id=? AND generation=?',key)
        elif action in ('Pause','Resume','Queue now'):
            result = db.execute('UPDATE drills SET paused=?,due=?,generation=generation+1 WHERE id=? AND generation=?',
                                (action=='Pause',int(time.time()),*key))
        else:
            raise ValueError('Unknown drill action.')
        if not result.rowcount:
            raise ValueError('Schedule changed. Reopen Recovery drills.')
        db.execute("UPDATE trials SET status='Interrupted' WHERE drill=? AND status='Unfinished'",(rule['id'],))


def begin(directory,rule):
    # Caller holds the cross-process folder lock. A hard exit leaves a paused rule.
    now = int(time.time())
    with database(directory) as db:
        result = db.execute("""UPDATE drills SET paused=1,generation=generation+1
            WHERE id=? AND generation=? AND paused=0 AND due<=?""",(rule['id'],rule['generation'],now))
        if not result.rowcount:
            raise Cancelled()
        return db.execute("INSERT INTO trials(drill,started,status) VALUES(?,?,'Unfinished')",
                          (rule['id'],now)).lastrowid


def finish(directory,rule,token,start,status,row,pause):
    elapsed = time.monotonic()-start
    score = row.score if row else None
    project = row.project if row else None
    index = project.snapshot.index.name if project and project.snapshot else None
    finding = row.decision[0] if row else None
    if finding=='Compare source':
        if row.setup.gaps:
            finding = 'Setup inspection incomplete'
        elif not row.locks or not all(ok for _,ok in row.locks):
            finding = 'Check dependency locks'
        elif row.setup.review or score<75:
            finding = 'Check setup and Git access'
        else:
            finding = 'Live source excluded'
    with database(directory) as db:
        prior = db.execute("""SELECT score,status,finding,coverage FROM trials WHERE drill=? AND id<?
            AND score IS NOT NULL ORDER BY id DESC LIMIT 1""",(rule['id'],token)).fetchone()
        blockers = ('Setup blocked','External inputs')
        worse = bool(prior and status!='Stopped' and
                     (score is None or score<prior['score'] or
                      (finding in blockers and prior['finding'] not in blockers) or
                      (prior['coverage']=='Latest verified' and project.coverage!='Latest verified') or
                      (prior['status'].startswith('Passed') and not status.startswith('Passed')) or
                      (prior['status']=='Passed' and status!='Passed')))
        db.execute("""UPDATE trials SET elapsed=?,status=?,coverage=?,snapshot=?,score=?,finding=?,regressed=?
                      WHERE id=?""",(elapsed,status,project.coverage if project else None,index,score,finding,worse,token))
        db.execute("""UPDATE drills SET paused=?,due=?,generation=generation+1 WHERE id=?""",
                   (pause,int(time.time())+rule['days']*86400,rule['id']))
    return ('Readiness declined · ' if worse else '')+status


def run(directory,rule,progress=lambda msg:None,cancel=None):
    with exclusive(directory):
        token = begin(directory,rule)
        start = time.monotonic()
        vault,scratch = Path(rule['vault']),Path(rule['scratch'])
        stage = 'Check vault identity'
        try:
            checkpoint(cancel)
            if identity(backup.directory(vault))!=rule['vault_id']:
                raise ValueError
            stage = 'Vault check failed'
            review = recovery.assess(directory,vault,progress,cancel)
            if identity(review.identity)!=rule['vault_id']:
                raise ValueError
            stage = 'Check scratch folder'
            if locations(review,scratch,directory)!=rule['scratch_id']:
                raise ValueError
            project = next((p for p in review.projects if p.source==rule['source']),None)
            if not project or not project.snapshot:
                missing = project or recovery.Project(rule['source'],'No exact match',None,())
                return finish(directory,rule,token,start,'No verified copy',assessment.Assessment(missing,None),False)
            stage = 'Setup check failed'
            row, = assessment.evaluate(replace(review,projects=(project,)),progress,cancel).rows
            if not row.project.snapshot:
                raise ValueError
            checkpoint(cancel)
            stage = 'Check drill and cleanup'
            if locations(review,scratch,directory)!=rule['scratch_id']:
                raise ValueError
            tested = recovery.rehearse(review,scratch,progress,cancel,selected=project.snapshot.index)
            if locations(review,scratch,directory)!=rule['scratch_id']:
                raise ValueError
            result = next(p for p in tested.projects if p.source==rule['source'])
            row = replace(row,project=result)
            status = result.status
            if status=='Passed' and (review.warnings or result.coverage!='Latest verified' or
                                      row.decision[1]=='High' or row.setup.gaps or row.setup.review or row.score<75):
                status = 'Passed · review'
        except Cancelled:
            finish(directory,rule,token,start,'Stopped',None,False)
            raise
        except Exception:
            finish(directory,rule,token,start,stage,None,True)
            raise ValueError('Drill paused. Open Recovery drills to review storage and cleanup.') from None
        return finish(directory,rule,token,start,status,row,False)
