"""Opt-in, one-root-at-a-time registry monitoring. No Qt calls in the worker."""
import sqlite3
import threading
import time

from duplicates import Cancelled
import project_registry as registry

INTERVALS = (1, 5, 15)


def configure(directory, rid, minutes):
    if minutes not in (0, *INTERVALS):
        raise ValueError('Choose a supported interval.')
    with registry.database(directory) as db:
        db.execute('BEGIN IMMEDIATE')
        if not minutes:
            db.execute('DELETE FROM project_watch WHERE root=?', (rid,))
            return
        if not db.execute('SELECT 1 FROM roots WHERE id=? AND scanned IS NOT NULL', (rid,)).fetchone():
            raise ValueError('Refresh this folder before enabling monitoring.')
        db.execute('INSERT OR REPLACE INTO project_watch VALUES(?,?,?)',
                   (rid, minutes, time.time_ns()))


def snapshot(directory):
    if not (directory/'project-registry.sqlite3').is_file():
        return {}, {}
    with registry.database(directory) as db:
        rules = {r['root']: (r['minutes'], r['generation'])
                 for r in db.execute('SELECT * FROM project_watch')}
        alerts = {r['project']: r for r in db.execute("""
            SELECT a.project,a.event,e.action,e.stamp FROM project_alert a
            JOIN events e ON e.id=a.event""")}
    return rules, alerts


def acknowledge(directory, pid, event):
    # A stale dialog cannot dismiss an event it never displayed.
    with registry.database(directory) as db:
        db.execute('DELETE FROM project_alert WHERE project=? AND event=?', (pid, event))


class Monitor:
    def __init__(self, directory):
        self.directory = directory
        self.thread = None
        self.stop = threading.Event()
        self.due = {}
        self.failures = {}
        self.rules = {}
        self.pending = 0
        self.error = ''
        self.active = None
        self.reload()

    def reload(self):
        try:
            rules, alerts = snapshot(self.directory)
        except (sqlite3.Error, OSError):
            self.error = 'Project registry unavailable'
            self.rules = {}
            return
        self.error = ''
        self.pending = len(alerts)
        self.due = {rid: self.due.get(rid, 0) if self.rules.get(rid) == rule else 0
                    for rid, rule in rules.items()}
        self.failures = {rid: self.failures.get(rid, 0) for rid in rules
                         if self.rules.get(rid) == rules[rid]}
        self.rules = rules

    def interrupt(self):
        self.stop.set()

    def _run(self, rid, generation):
        try:
            registry.refresh(self.directory, cancel=self.stop, root_id=rid, generation=generation)
            status = next((r['status'] for r in registry.roots(self.directory) if r['id'] == rid), '')
            self.result = status
        except Cancelled:
            self.result = 'Interrupted'
        except Exception:
            # Notifications must not leak paths, including from filesystem errors.
            self.result = 'Failed'

    def tick(self, busy=False, now=None):
        """Called from the desktop timer. Return a count-only notification if needed."""
        now = time.monotonic() if now is None else now
        if self.thread is not None:
            if self.thread.is_alive():
                if busy:
                    self.interrupt()
                return
            self.thread.join()
            rid, rule = self.active
            self.thread = self.active = None
            self.reload()
            if self.rules.get(rid) != rule:
                return
            if self.result == 'Interrupted':
                self.due[rid] = now + 5
                return
            previous = self.failures.get(rid, 0)
            failed = self.result in ('Unavailable', 'Failed', 'Entry limit', 'Partial')
            self.failures[rid] = min(previous+1, 4) if failed else 0
            self.due[rid] = now + min(1800, rule[0]*60 * 2**self.failures[rid])
            if failed and not previous:
                return 'Incomplete folder check · review registry'
            if self.pending and self.pending > self.before:
                return '1 project to review' if self.pending == 1 else f'{self.pending:,} projects to review'
            return
        if self.error and not busy and now >= getattr(self, 'retry', 0):
            self.retry = now + 60
            self.reload()
        if busy or not self.due or not self.rules:
            return
        rid = min(self.due, key=self.due.get)
        if self.due[rid] > now:
            return
        rule = self.rules[rid]
        self.before = self.pending
        self.active = rid, rule
        self.stop = threading.Event()
        self.result = 'Failed'
        self.thread = threading.Thread(target=self._run, args=(rid, rule[1]),
                                       name='Project registry monitor', daemon=True)
        self.thread.start()
