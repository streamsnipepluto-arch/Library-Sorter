import os
from threading import Event
import unittest

from duplicates import Cancelled
import migration_execution as m
import migration_history as h
import migration_retention as r
import migration_health
import test_migration_history as fixtures


class Retention(unittest.TestCase):
    track = fixtures.History.track
    entry = fixtures.History.entry
    original = fixtures.History.original
    interrupt = fixtures.History.interrupt
    rescan = fixtures.History.rescan

    def setUp(self):
        fixtures.History.setUp(self)
        self.track()
        self.key = self.entry().key

    def repair(self):
        result = m.execute(self.plan,self.names)
        self.receipt = result.receipt
        self.held = self.receipt.parent/'held'/'app.py'
        self.before = self.receipt.parent/'before'/'app.py'
        h.record(self.base,result.report,'Repaired',self.receipt)
        return result

    def preview(self):
        return r.preview(self.base,self.key,r.Policy(0,0))

    def apply(self,plan,**kwargs):
        return r.apply(self.base,plan,[self.receipt],approved=True,**kwargs)

    def test_limits(self):
        self.repair()
        self.assertEqual(r.preview(self.base,self.key).reclaim,0)
        self.assertFalse(r.preview(self.base,self.key,r.Policy(0,30)).reclaim)
        self.assertEqual(self.preview().reclaim,4)
        with self.assertRaises(ValueError):
            r.Policy(-1,0)
        self.assertTrue(self.held.exists())

    def test_selection_and_approval(self):
        self.repair()
        plan = self.preview()
        for paths,approved in (([],True),([self.receipt],False),([self.before],True)):
            with self.assertRaises(ValueError):
                r.apply(self.base,plan,paths,approved=approved)
        with self.assertRaises(ValueError):
            self.apply(r.preview(self.base,self.key))
        self.assertTrue(self.held.exists())

    def test_reclaim_then_rollback(self):
        self.repair()
        self.assertEqual(self.apply(self.preview()),(1,4))
        self.assertFalse(self.held.exists())
        self.assertTrue(self.receipt.exists())
        self.assertEqual(self.before.read_bytes(),b'edit')
        self.assertEqual(self.preview().reclaim,0)
        entry = self.entry()
        self.assertFalse(list(migration_health.evidence(entry,None)))
        undo = h.rollback(entry,entry.candidates[0])
        m.execute(undo,self.names)
        self.original()

    def test_duplicate_receipt_kept(self):
        result = self.repair()
        first = self.receipt
        undo = m.execute(m.rollback_preview(result.report,self.receipt),self.names)
        self.plan = m.preview(undo.report)
        self.repair()
        plan = self.preview()
        self.assertEqual(sum(row.duplicate for row in plan.rows),1)
        self.apply(plan)
        self.assertTrue(first.exists())
        self.assertTrue(self.receipt.exists())
        self.assertTrue((first.parent/'held'/'app.py').exists())
        self.assertTrue(undo.receipt.exists())

    def test_reverse_staging(self):
        plan = self.interrupt(2)
        import migration_recovery
        result = migration_recovery.recover(plan,'reverse')
        self.receipt = result.receipt
        self.assertEqual(self.apply(self.preview()),(2,8))
        self.assertTrue(self.receipt.exists())
        self.assertTrue((self.receipt.parent/'before'/'app.py').exists())
        self.original()

    def test_pending_and_conflicting_evidence(self):
        plan = self.interrupt()
        with self.assertRaises(ValueError):
            self.preview()
        self.assertTrue(plan.path.exists())

    def test_receipt_tampering(self):
        self.repair()
        plan = self.preview()
        self.receipt.write_bytes(b'{}')
        with self.assertRaises(ValueError):
            self.apply(plan)
        self.assertTrue(self.held.exists())

    def test_backup_damage(self):
        self.repair()
        plan = self.preview()
        self.before.write_bytes(b'oops')
        with self.assertRaises(ValueError):
            self.apply(plan)
        self.assertEqual(self.held.read_bytes(),b'edit')

    def test_changed_at_commit(self):
        self.repair()
        def progress(msg):
            if msg.startswith('Final checks'):
                self.held.write_bytes(b'new')
        with self.assertRaises(ValueError):
            self.apply(self.preview(),progress=progress)
        self.assertEqual(self.held.read_bytes(),b'new')

    def test_unknown_file_preserved(self):
        self.repair()
        extra = self.held.parent/'other.txt'
        extra.write_bytes(b'user')
        self.apply(self.preview())
        self.assertEqual(extra.read_bytes(),b'user')

    def test_links(self):
        self.repair()
        try:
            os.link(self.held,self.base/'linked')
        except OSError:
            self.skipTest('Hard links unavailable')
        with self.assertRaises(ValueError):
            self.preview()

    def test_linked_folder(self):
        self.repair()
        target = self.held.parent.rename(self.base/'elsewhere')
        try:
            self.held.parent.symlink_to(target,target_is_directory=True)
        except OSError:
            self.skipTest('Symlinks unavailable')
        with self.assertRaises(ValueError):
            self.preview()
        self.assertTrue(self.held.exists())

    def test_cancel(self):
        self.repair()
        stop = Event()
        def progress(msg):
            if msg.startswith('Final checks'):
                stop.set()
        with self.assertRaises(Cancelled):
            self.apply(self.preview(),progress=progress,cancel=stop)
        self.assertTrue(self.held.exists())

    def test_replaced_source(self):
        self.repair()
        plan = self.preview()
        self.zip.write_bytes(b'broken')
        with self.assertRaises(ValueError):
            self.apply(plan)
        self.assertTrue(self.held.exists())

    def test_foreign_lock(self):
        self.repair()
        with r.journal.writer(self.root),self.assertRaises(ValueError):
            self.apply(self.preview())
        self.assertTrue(self.held.exists())

    def test_pending_at_final_check(self):
        self.repair()
        def progress(msg):
            if msg.startswith('Final checks'):
                (self.receipt.parent/'pending.json').write_bytes(self.receipt.read_bytes())
        with self.assertRaises(ValueError):
            self.apply(self.preview(),progress=progress)
        self.assertTrue(self.held.exists())

    def test_completed_rollback_evidence(self):
        result = self.repair()
        undo = m.execute(m.rollback_preview(result.report,result.receipt),self.names)
        self.receipt = undo.receipt
        self.assertEqual(self.apply(self.preview()),(2,8))
        self.original()
        self.assertTrue(self.receipt.exists())
        self.assertTrue(self.before.exists())
        self.assertTrue(self.held.exists())
