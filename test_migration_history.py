from threading import Event
import unittest

from duplicates import Cancelled
import migration_history as h
import migration_execution as m
import test_migration_execution as fixtures
import test_migration_recovery as interruptions


class History(unittest.TestCase):
    setUp = fixtures.Repair.setUp
    original = fixtures.Repair.original
    interrupt = interruptions.Recovery.interrupt
    rescan = interruptions.Recovery.rescan

    def track(self):
        h.record(self.base,self.report,'Tracked',track=True)

    def entry(self):
        rows = h.dashboard(self.base)
        self.assertEqual(len(rows),1)
        return rows[0]

    def test_opt_in_and_persistence(self):
        self.assertFalse(h.record(self.base,self.report))
        self.assertFalse((self.base/'migration-history.sqlite3').exists())
        self.track()
        self.assertTrue(h.record(self.base,self.report))
        self.assertEqual([e.action for e in self.entry().events],['Validated','Tracked'])
        self.assertEqual(h.validate(self.entry()).matched,self.report.matched)
        self.original()

    def test_receipt_recheck_and_forget(self):
        self.track()
        result = m.execute(self.plan,self.names)
        h.record(self.base,result.report,'Repaired',result.receipt)
        entry = self.entry()
        self.assertEqual(entry.events[0].matched,3)
        self.assertEqual(len(entry.candidates),1)
        undo = h.rollback(entry,entry.candidates[0])
        done = m.execute(undo,self.names)
        h.record(self.base,done.report,'Rolled back',done.receipt)
        self.assertEqual(len(self.entry().receipts),2)
        with self.assertRaisesRegex(ValueError,'already'):
            h.rollback(entry,entry.candidates[0])
        h.forget(self.base,entry.key)
        self.assertFalse(h.dashboard(self.base))
        self.assertFalse(h.record(self.base,done.report))
        self.assertTrue(result.receipt.exists())
        self.assertTrue(done.receipt.exists())
        self.original()

    def test_preexisting_receipt_and_late_edit(self):
        m.execute(self.plan,self.names)
        h.record(self.base,m.validation.validate(self.zip,self.root),track=True)
        entry = self.entry()
        self.changed.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError,'Newer edits'):
            h.rollback(entry,entry.candidates[0])
        self.assertEqual(self.changed.read_bytes(),b'keep')

    def test_corrupt_or_missing_receipt(self):
        self.track()
        result = m.execute(self.plan,self.names)
        h.record(self.base,result.report,'Repaired',result.receipt)
        result.receipt.write_bytes(b'{}')
        self.assertFalse(self.entry().candidates)
        self.assertTrue(self.entry().warnings)
        result.receipt.unlink()
        self.assertTrue(self.entry().warnings)

    def test_pending_preempts_rollback(self):
        self.track()
        plan = self.interrupt(1,True)
        entry = self.entry()
        self.assertEqual(entry.status,'Recovery review')
        self.assertEqual(entry.pending,(plan.path,))
        with self.assertRaises(ValueError):
            h.rollback(entry,entry.candidates[0])
        interruptions.r.recover(plan,'reverse')
        fresh = self.entry()
        self.assertEqual(fresh.status,'Available')
        self.assertIn('Reversed rollback',[r.kind for r in fresh.receipts])

    def test_replaced_folder(self):
        self.track()
        saved = self.entry()
        self.root.rename(self.base/'old')
        self.assertEqual(self.entry().status,'Unavailable')
        self.root.mkdir()
        self.assertEqual(self.entry().status,'Folder changed')
        with self.assertRaises(ValueError):
            h.validate(saved)

    def test_package_offline_and_replaced(self):
        self.track()
        saved = self.entry()
        self.zip.rename(self.base/'old.zip')
        self.assertEqual(self.entry().status,'ZIP unavailable')
        self.zip.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            h.validate(saved)
        self.original()

    def test_new_zip_path_requires_tracking(self):
        self.track()
        new = self.zip.rename(self.base/'moved.zip')
        fresh = m.validation.validate(new,self.root)
        h.record(self.base,fresh)
        self.assertEqual(self.entry().archive,self.zip)
        h.record(self.base,fresh,track=True)
        self.assertEqual(self.entry().archive,new)

    def test_untracked_copy_filtered_and_cancel(self):
        self.track()
        root = m.importer.restore(m.importer.preview(self.zip,self.base,'other'))
        report = m.validation.validate(self.zip,root)
        self.assertFalse(h.record(self.base,report))
        h.record(self.base,report,track=True)
        self.assertEqual(len(h.dashboard(self.base)),2)
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            h.dashboard(self.base,cancel=stop)
