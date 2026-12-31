from threading import Event
from unittest.mock import patch
import unittest

from duplicates import Cancelled
import migration_health as health
import migration_history as history
import migration_execution as execution
import test_migration_history as fixtures


class HealthChecks(unittest.TestCase):
    track = fixtures.History.track
    entry = fixtures.History.entry
    original = fixtures.History.original
    interrupt = fixtures.History.interrupt
    rescan = fixtures.History.rescan

    def setUp(self):
        fixtures.History.setUp(self)
        self.track()
        self.key = self.entry().key

    def state(self):
        return health.snapshot(self.base)[self.key]

    def run_check(self,now=10):
        return health.check(self.base,self.key,now=now)

    def test_manual_only(self):
        self.assertFalse(health.snapshot(self.base))
        self.assertTrue(self.run_check())
        self.assertEqual(self.state().minutes,0)
        self.assertIn('1 missing',self.state().detail)
        self.assertIn('1 changed',self.state().detail)
        self.assertEqual(self.state().due,0)
        self.original()

    def test_ack_new_and_cleared(self):
        self.run_check()
        original = self.state().alert
        health.acknowledge(self.base,self.key,original)
        self.assertFalse(self.run_check())
        self.assertFalse(self.state().alert)
        self.assertEqual(self.state().status,'Files differ')
        result = execution.execute(self.plan,self.names)
        self.assertTrue(self.run_check())
        health.acknowledge(self.base,self.key,original)
        self.assertTrue(self.state().alert)
        self.assertEqual(self.state().status,'Additions')
        (self.root/'extra.txt').unlink()
        self.assertFalse(self.run_check())
        self.assertEqual(self.state().status,'Healthy')
        self.assertFalse(self.state().alert)
        self.assertTrue(result.receipt.exists())

    def test_damaged_backup_and_receipt(self):
        result = execution.execute(self.plan,self.names)
        history.record(self.base,result.report,'Repaired',result.receipt)
        (self.root/'extra.txt').unlink()
        (result.receipt.parent/'before'/'app.py').write_bytes(b'bad')
        self.run_check()
        self.assertEqual(self.state().status,'Backup review')
        result.receipt.unlink()
        self.run_check()
        self.assertEqual(self.state().status,'Receipt review')

    def test_offline_identity_and_package(self):
        self.zip.rename(self.base/'saved.zip')
        self.run_check()
        self.assertEqual(self.state().status,'ZIP unavailable')
        self.zip.write_bytes(b'bad')
        self.run_check()
        self.assertEqual(self.state().status,'Validation failed')
        self.root.rename(self.base/'moved')
        self.run_check()
        self.assertEqual(self.state().status,'Unavailable')
        self.root.mkdir()
        self.run_check()
        self.assertEqual(self.state().status,'Folder changed')

    def test_pending(self):
        plan = self.interrupt()
        self.run_check()
        self.assertEqual(self.state().status,'Interrupted')
        self.assertTrue(plan.path.exists())
        self.assertFalse(self.changed.exists())

    def test_restart_and_disable(self):
        with self.assertRaises(ValueError):
            health.configure(self.base,self.key,7)
        health.configure(self.base,self.key,60)
        self.run_check()
        self.assertEqual(self.state().due,3610)
        monitor = health.Monitor(self.base)
        monitor.tick(now=3600)
        self.assertIsNone(monitor.thread)
        monitor.tick(busy=True,now=3610)
        self.assertIsNone(monitor.thread)
        health.configure(self.base,self.key,0)
        self.assertFalse(health.check(self.base,self.key,rule=monitor.states[self.key].generation))
        self.assertEqual(self.state().minutes,0)

    def test_single_worker_and_notice(self):
        health.configure(self.base,self.key,1440)
        monitor = health.Monitor(self.base)
        monitor.tick()
        monitor.thread.join(5)
        self.assertEqual(monitor.tick(),'1 migration alert · open Storage')
        self.assertEqual(monitor.pending,1)
        self.assertEqual(self.state().due-self.state().checked,86400)
        monitor.tick()
        self.assertIsNone(monitor.thread)

    def test_cancel_and_stale_results(self):
        health.configure(self.base,self.key,60)
        before = self.state()
        cancel = Event()
        cancel.set()
        with self.assertRaises(Cancelled):
            health.check(self.base,self.key,cancel=cancel)
        self.assertEqual(self.state(),before)
        def disable(*args):
            health.configure(self.base,self.key,0)
            return 'Healthy','Done',''
        with patch.object(health,'inspect',side_effect=disable):
            self.assertFalse(self.run_check())
        self.assertEqual(self.state().status,'Unchecked')
        self.assertFalse(self.state().minutes)

    def test_no_other_copy_scanned(self):
        root = execution.importer.restore(execution.importer.preview(self.zip,self.base,'other'))
        history.record(self.base,execution.validation.validate(self.zip,root),track=True)
        with patch.object(history,'receipts',wraps=history.receipts) as reads:
            self.run_check()
        self.assertEqual(reads.call_count,1)
        self.assertEqual(reads.call_args.args[0],self.root)

    def test_forget_removes_schedule(self):
        health.configure(self.base,self.key,10080)
        self.run_check()
        history.forget(self.base,self.key)
        self.assertFalse(health.snapshot(self.base))
        self.assertFalse(self.run_check())
        self.original()
