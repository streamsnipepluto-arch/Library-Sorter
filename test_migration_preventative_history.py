from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch
import zipfile

from duplicates import Cancelled
import migration_preventative_history as engine
import test_migration_preventative_execution as fixtures
from test_migration_multi import Fixture


class Crash(BaseException):
    pass


class Receipts(Fixture,unittest.TestCase):
    pins = fixtures.Execution.pins

    def setUp(self):
        super().setUp()
        self.trial = self.pins()
        self.folder = self.workspace/'history'
        self.folder.mkdir()

    def run_trial(self):
        return engine.run(self.folder,self.trial,approved=True)

    def save(self,result):
        return engine.run(self.folder,self.trial,approved=True,parent=self.workspace,passed=result)

    def test_consent_and_cancellation(self):
        with self.assertRaises(ValueError):
            engine.run(self.folder,self.trial)
        self.assertIsNone(engine.run(None,self.trial,approved=True).receipt)
        self.assertFalse(list(self.folder.iterdir()))
        cancel = Event()
        cancel.set()
        with self.assertRaises(Cancelled):
            engine.run(self.folder,self.trial,cancel=cancel,approved=True)
        item, = engine.timeline(self.folder)
        self.assertEqual(item.state,'Cancelled')
        self.assertIsNone(item.target)

    def test_link_and_forget(self):
        first = self.run_trial()
        result = self.save(first)
        saved,trial = engine.timeline(self.folder)
        self.assertEqual(saved.trial_id,trial.id)
        self.assertEqual(saved.output_hash,result.digest)
        self.assertEqual(saved.source_hash,self.trial.item.digest)
        self.assertEqual((saved.state,trial.state),('Saved','Improved'))
        self.assertEqual(saved.cleared,1)
        self.assertNotIn('demo-pkg',repr(saved))
        current = engine.reconcile(self.folder,saved)
        self.assertEqual((current.source_status,current.output_status),('Verified','Verified'))
        with self.assertRaises(ValueError):
            engine.forget(self.folder,saved)
        engine.forget(self.folder,current)
        self.assertEqual(engine.timeline(self.folder),(trial,))
        self.assertTrue(result.saved.is_file() and self.zip.is_file())

    def test_crash_before_ready_and_live_lease(self):
        with patch.object(engine.repair,'execute',side_effect=Crash), self.assertRaises(Crash):
            self.run_trial()
        row, = engine.timeline(self.folder)
        with engine.exclusive(self.folder),self.assertRaises(ValueError):
            engine.reconcile(self.folder,row)
        self.assertEqual(engine.reconcile(self.folder,row).state,'Interrupted')

    def test_crash_at_publication(self):
        first = self.run_trial()
        publish = engine.backup.publish
        def interrupt(part,target):
            if target.name.startswith('Preventative-'):
                raise Crash
            publish(part,target)
        with patch.object(engine.backup,'publish',interrupt),self.assertRaises(Crash):
            self.save(first)
        row = engine.timeline(self.folder)[0]
        checked = engine.reconcile(self.folder,row)
        self.assertEqual(checked.state,'Check save')
        self.assertEqual(checked.output_status,'Unavailable')
        self.assertFalse(Path(row.target).exists())

    def test_crash_after_publication(self):
        first = self.run_trial()
        publish = engine.backup.publish
        def interrupt(part,target):
            publish(part,target)
            if target.name.startswith('Preventative-'):
                raise Crash
        with patch.object(engine.backup,'publish',interrupt),self.assertRaises(Crash):
            self.save(first)
        row = engine.timeline(self.folder)[0]
        self.assertIsNone(row.finished)
        path = Path(row.target)
        data = path.read_bytes()
        with zipfile.ZipFile(path,'a') as z:
            z.comment = b'changed'
        checked = engine.reconcile(self.folder,row)
        self.assertEqual(checked.output_status,'Changed')
        self.assertIsNone(checked.finished)
        path.write_bytes(data)
        result = engine.reconcile(self.folder,checked)
        self.assertEqual((result.state,result.output_status),('Recovered','Verified'))
        self.assertFalse(result.attention)
        self.assertEqual(path.read_bytes(),data)
        path.unlink()
        missing = engine.reconcile(self.folder,result)
        self.assertTrue(missing.attention)
        self.assertEqual(missing.output_status,'Unavailable')

    def test_failure_and_stop_check(self):
        self.zip.unlink()
        with self.assertRaises(OSError):
            self.run_trial()
        row, = engine.timeline(self.folder)
        self.assertEqual(row.state,'Failed')
        cancel = Event()
        cancel.set()
        with self.assertRaises(Cancelled):
            engine.reconcile(self.folder,row,cancel=cancel)
        self.assertEqual(engine.timeline(self.folder),(row,))
