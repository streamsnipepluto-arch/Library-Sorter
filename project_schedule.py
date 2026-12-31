"""Explicitly enrolled, incremental project backups. No unattended restore or deletion."""
from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from duplicates import Cancelled, checkpoint
import project_backup as backup

DB = 'project-schedules.sqlite3'
INTERVALS = {1: 'Hourly', 6: 'Every 6 hours', 24: 'Daily', 168: 'Weekly'}
TASK = 'Scheduled project backup'


@contextmanager
def database(directory):
    with closing(sqlite3.connect(directory/DB, timeout=0.5)) as db:
        db.row_factory = sqlite3.Row
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS schedules(
                id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT UNIQUE, destination TEXT,
                identities TEXT, vault TEXT, hours INTEGER, idle INTEGER, paused INTEGER,
                due INTEGER, checked INTEGER, snapshot INTEGER, filename TEXT,
                status TEXT, generation TEXT)""")
            yield db


def records(directory):
    if not (directory/DB).is_file():
        return []
    with database(directory) as db:
        return db.execute('SELECT * FROM schedules ORDER BY paused,due,id').fetchall()


def identity(value):
    return json.dumps(value, separators=(',', ':'))


def enroll(directory, plan, hours, idle, progress=lambda msg: None, cancel=None):
    if type(hours) is not int or hours not in INTERVALS or type(idle) is not bool:
        raise ValueError('Choose a supported schedule.')
    if directory == plan.source or plan.source in directory.parents:
        raise ValueError('Select a project outside the application data folder.')
    if any(Path(r['source']) == plan.source for r in records(directory)):
        raise ValueError('Already enrolled. Manage this project under Backup schedules.')
    index = backup.create(plan, progress, cancel)
    if backup.roots(plan.source, plan.destination) != plan.identities:
        raise ValueError('Drive or folder changed. Schedule was not enabled.')
    vault = identity(backup.directory(index.parent.parent))
    now = int(time.time())
    with database(directory) as db:
        db.execute("""INSERT INTO schedules(source,destination,identities,vault,hours,idle,
                   paused,due,checked,snapshot,filename,status,generation)
                   VALUES(?,?,?,?,?,?,0,?,?,?,?,?,?)""",
                   (str(plan.source), str(plan.destination), identity(plan.identities), vault,
                    hours, idle, now+hours*3600, now, now, index.name, 'Snapshot verified', uuid4().hex))
    return index


def retime(directory, rule, hours, idle):
    if type(hours) is not int or hours not in INTERVALS or type(idle) is not bool:
        raise ValueError('Choose a supported schedule.')
    with database(directory) as db:
        result = db.execute('UPDATE schedules SET hours=?, idle=?, due=?, generation=? WHERE id=? AND generation=?',
                            (hours, idle, int(time.time())+hours*3600, uuid4().hex, rule['id'], rule['generation']))
        if not result.rowcount:
            raise ValueError('Schedule changed. Reopen Backup schedules.')


def change(directory, rule, action):
    """Only modify the generation the operator reviewed."""
    key = rule['id'], rule['generation']
    with database(directory) as db:
        if action == 'Remove':
            result = db.execute('DELETE FROM schedules WHERE id=? AND generation=?', key)
        elif action in ('Pause', 'Resume') or (action == 'Queue check' and not rule['paused']):
            result = db.execute('UPDATE schedules SET paused=?,due=?,generation=? WHERE id=? AND generation=?',
                                (action == 'Pause', int(time.time()), uuid4().hex, *key))
        else:
            raise ValueError('Unknown schedule action.')
        if not result.rowcount:
            raise ValueError('Schedule changed. Reopen Backup schedules.')


def claim(directory, idle_ready, now=None):
    """Reserve just one due run, including after downtime. Never replay missed intervals."""
    if not (directory/DB).is_file():
        return
    now = int(time.time()) if now is None else now
    with database(directory) as db:
        db.execute('BEGIN IMMEDIATE')
        rule = db.execute("""SELECT * FROM schedules WHERE paused=0 AND due<=?
                           AND (idle=0 OR ?) ORDER BY due,id LIMIT 1""", (now, idle_ready)).fetchone()
        if rule:
            # If the app quits unexpectedly, wait an interval before retrying.
            db.execute('UPDATE schedules SET due=?,status=?,generation=? WHERE id=?',
                       (now+rule['hours']*3600, 'Started · awaiting result', uuid4().hex, rule['id']))
            return db.execute('SELECT * FROM schedules WHERE id=?', (rule['id'],)).fetchone()


def finish(directory, rule, status, index=None):
    now = int(time.time())
    with database(directory) as db:
        db.execute("""UPDATE schedules SET due=?,checked=?,status=?,snapshot=?,filename=?,generation=?
                      WHERE id=? AND generation=?""",
                   (now+rule['hours']*3600, now, status, now if index else rule['snapshot'],
                    index.name if index else rule['filename'], uuid4().hex, rule['id'], rule['generation']))


def run(directory, rule, progress=lambda msg: None, cancel=None):
    """The preview hashes source files and verifies existing objects even for unchanged work."""
    source, target = Path(rule['source']), Path(rule['destination'])
    vault = target/backup.VAULT
    index = None
    status = 'Check failed'

    def check_locations():
        if (identity(backup.roots(source, target)) != rule['identities']
                or identity(backup.directory(vault)) != rule['vault']):
            raise ValueError('Folder identity changed.')

    try:
        checkpoint(cancel)
        with database(directory) as db:
            if not db.execute('SELECT 1 FROM schedules WHERE id=? AND generation=? AND paused=0',
                              (rule['id'], rule['generation'])).fetchone():
                raise Cancelled()
        status = 'Drive or folder unavailable or changed'
        check_locations()
        status = 'Check files, access and backup integrity'
        plan = backup.preview(source, target, progress, cancel)
        check_locations()
        if identity(plan.identities) != rule['identities']:
            raise ValueError('Project identity changed.')
        digest = sha256(backup.manifest(plan)).hexdigest()
        previous = vault/'snapshots'/rule['filename']
        if previous.parent != vault/'snapshots':
            raise ValueError('Invalid snapshot path.')
        unchanged = False
        if not plan.new and previous.name.endswith('-'+digest+'.json'):
            try:
                backup.read_index(previous, cancel)
                unchanged = True
            except FileNotFoundError:
                pass
        checkpoint(cancel)
        check_locations()
        if unchanged:
            status = 'Unchanged · verified'
        else:
            status = 'Check free space, files and destination'
            index = backup.create(plan, progress, cancel)
            check_locations()
            status = 'Snapshot verified'
    except Cancelled:
        finish(directory, rule, 'Stopped')
        raise
    except Exception:
        finish(directory, rule, status)
        # The desktop may show errors in the tray. Keep paths out of the message.
        raise ValueError('Scheduled backup failed. Review Backup schedules.') from None
    finish(directory, rule, status, index)
    return status
