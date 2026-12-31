from threading import Event
import unittest
from unittest.mock import patch

import migration_execution as m
import migration_recovery as r
import test_migration_execution as fixtures
from duplicates import Cancelled


class Crash(BaseException):
    pass


class Recovery(unittest.TestCase):
    setUp = fixtures.Repair.setUp
    original = fixtures.Repair.original

    def interrupt(self,number=1,undo=False):
        plan = self.plan
        if undo:
            done = m.execute(plan,self.names)
            plan = m.rollback_preview(done.report,done.receipt)
        move = m.move
        calls = []
        def stop(*args):
            move(*args)
            calls.append(args)
            if len(calls)==number:
                raise Crash
        with patch.object(m,'move',side_effect=stop),self.assertRaises(Crash):
            m.execute(plan,self.names)
        return self.rescan()

    def rescan(self):
        return r.review(m.validation.validate(self.zip,self.root))

    def repaired(self):
        self.assertEqual(self.changed.read_bytes(),b'pass')
        self.assertEqual(self.missing.read_bytes(),b'lost')

    def test_finish_middle_of_replace(self):
        plan = self.interrupt()
        self.assertEqual([v.state for v in plan.rows],['In transit','Waiting'])
        result = r.recover(plan,'finish')
        self.repaired()
        self.assertFalse(result.report.interrupted)
        self.assertFalse(plan.path.exists())
        m.execute(m.rollback_preview(result.report,result.receipt),self.names)
        self.original()

    def test_reverse_after_publication(self):
        plan = self.interrupt(3)
        self.assertTrue(all(v.state=='Applied' for v in plan.rows))
        result = r.recover(plan,'reverse')
        self.assertTrue(result.receipt.name.startswith('reverted-'))
        self.original()
        with self.assertRaises(ValueError):
            r.recover(plan,'finish')

    def test_undo_finish(self):
        r.recover(self.interrupt(1,True),'finish')
        self.original()

    def test_undo_reverse(self):
        r.recover(self.interrupt(3,True),'reverse')
        self.repaired()

    def test_cancel_then_change_direction(self):
        plan = self.interrupt()
        stop = Event()
        def progress(msg):
            if msg.startswith('Recovering files · 2'):
                stop.set()
        with self.assertRaises(Cancelled):
            r.recover(plan,'finish',progress,stop)
        self.assertTrue(plan.path.exists())
        r.recover(self.rescan(),'reverse')
        self.original()

    def test_conflict_blocks_both(self):
        plan = self.interrupt(2)
        self.changed.write_bytes(b'newer')
        fresh = self.rescan()
        self.assertTrue(fresh.blocked)
        for choice in ('finish','reverse'):
            for p in (plan,fresh):
                with self.assertRaises(ValueError):
                    r.recover(p,choice)
        self.assertEqual(self.changed.read_bytes(),b'newer')

    def test_bad_backup_and_stage(self):
        plan = self.interrupt()
        for folder in ('before','incoming'):
            file = plan.path.parent/folder/'app.py'
            old = file.read_bytes()
            file.write_bytes(b'broken')
            self.assertTrue(self.rescan().blocked)
            file.write_bytes(old)

    def test_journal_and_package_checks(self):
        plan = self.interrupt()
        raw = plan.path.read_bytes()
        plan.path.write_bytes(raw+b' ')
        with self.assertRaises(ValueError):
            self.rescan()
        plan.path.write_bytes(raw)
        self.zip.write_bytes(b'not a zip')
        with self.assertRaises(ValueError):
            r.recover(plan,'finish')
        self.assertFalse(self.changed.exists())

    def test_legacy(self):
        plan = self.interrupt()
        plan.path.rename(plan.path.parent/'pending.json')
        r.recover(self.rescan(),'reverse')
        self.original()

    def test_concurrent_writer(self):
        plan = self.interrupt()
        with m.journal.writer(self.root),self.assertRaises(ValueError):
            r.recover(plan,'finish')
        with self.assertRaisesRegex(ValueError,'pending recovery'):
            m.execute(self.plan,self.names)

    def test_multiple(self):
        plan = self.interrupt()
        (plan.path.parent/'pending.json').write_bytes(plan.path.read_bytes())
        with self.assertRaises(ValueError):
            self.rescan()

    def test_late_creation(self):
        plan = self.interrupt()
        def progress(msg):
            if msg.startswith('Recovering files · 1'):
                self.changed.write_bytes(b'new')
        with self.assertRaises(ValueError):
            r.recover(plan,'finish',progress)
        self.assertEqual(self.changed.read_bytes(),b'new')

    def test_retry_validation(self):
        plan = self.interrupt()
        with patch.object(m.validation,'validate',side_effect=OSError),self.assertRaises(OSError):
            r.recover(plan,'finish')
        self.assertTrue(plan.path.exists())
        r.recover(self.rescan(),'finish')
        self.repaired()

    def test_abrupt_exit_releases_lock(self):
        import subprocess
        import sys
        code = """
import os,sys
from pathlib import Path
import migration_execution as m
report = m.validation.validate(Path(sys.argv[1]),Path(sys.argv[2]))
move = m.move
def abort(*args):
    move(*args)
    os._exit(73)
m.move = abort
m.execute(m.preview(report),['app.py'])
"""
        child = subprocess.run([sys.executable,'-B','-c',code,str(self.zip),str(self.root)],
                               cwd=m.Path(m.__file__).parent,timeout=30)
        self.assertEqual(child.returncode,73)
        self.assertFalse(self.changed.exists())
        r.recover(self.rescan(),'reverse')
        self.original()
