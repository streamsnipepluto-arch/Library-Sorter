from threading import Event
import unittest

from duplicates import Cancelled
import backup_retention
import migration_execution as execution
import migration_history as history
import migration_lifecycle as life
import test_migration_history as fixtures


class Lifecycle(unittest.TestCase):
    original = fixtures.History.original
    track = fixtures.History.track
    entry = fixtures.History.entry
    interrupt = fixtures.History.interrupt
    rescan = fixtures.History.rescan

    def setUp(self):
        fixtures.History.setUp(self)
        self.track()
        self.storage = self.base/'storage'
        self.storage.mkdir()
        life.start(self.base,self.src)
        self.case = life.cases(self.base)[0]
        self.index = life.backup.create(life.backup.preview(self.src,self.storage))

    def link(self):
        self.case = life.protect(self.base,self.case,self.index)
        self.case = life.attach(self.base,self.case,self.zip,copy=self.entry().key)

    def ready(self):
        self.link()
        execution.execute(self.plan,self.names)
        (self.root/'extra.txt').unlink()
        return life.review(self.base,self.case)

    def test_verified_lifecycle(self):
        self.assertEqual(life.review(self.base,self.case).next_step,1)
        result = self.ready()
        self.assertTrue(result.ready,result.stages)
        with self.assertRaises(ValueError):
            life.close(self.base,result)
        done = life.close(self.base,result,approved=True)
        self.assertEqual(life.cases(self.base), (done,))
        self.assertTrue(all(s.state=='Verified' for s in life.review(self.base,done).stages))
        self.assertTrue(self.src.exists())
        self.assertTrue(self.root.exists())
        self.assertTrue(self.index.exists())

    def test_package_from_protected_source(self):
        case = life.protect(self.base,self.case,self.index)
        plan = life.package_preview(case,lambda msg:None,None)
        archive = life.package.build(plan,self.base,{'app.py'})
        saved = life.attach(self.base,case,archive)
        result = life.review(self.base,saved)
        self.assertEqual(result.next_step,3)
        self.assertEqual(result.omitted,('app.py',))

    def test_retention_pin_and_forget(self):
        self.link()
        self.assertIn(self.index.name,backup_retention.pins(self.base))
        life.forget(self.base,self.case)
        self.assertNotIn(self.index.name,backup_retention.pins(self.base))
        self.assertTrue(self.index.exists())
        self.original()

    def test_pending_interruption(self):
        self.link()
        self.interrupt()
        result = life.review(self.base,self.case)
        self.assertEqual(result.next_step,5)
        self.assertFalse(result.ready)

    def test_repair_required(self):
        self.link()
        result = life.review(self.base,self.case)
        self.assertEqual(result.next_step,6)
        self.assertIsNotNone(result.report)
        with self.assertRaises(ValueError):
            life.close(self.base,result,approved=True)

    def test_changed_source(self):
        result = self.ready()
        (self.src/'app.py').write_bytes(b'change')
        with self.assertRaises(ValueError):
            life.close(self.base,result,approved=True)
        self.assertEqual(life.review(self.base,self.case).next_step,1)

    def test_changed_copy(self):
        result = self.ready()
        self.changed.write_bytes(b'later')
        with self.assertRaises(ValueError):
            life.close(self.base,result,approved=True)
        self.assertIsNone(life.cases(self.base)[0].closed)

    def test_changed_package(self):
        result = self.ready()
        self.zip.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            life.close(self.base,result,approved=True)
        self.assertEqual(life.review(self.base,self.case).next_step,2)

    def test_wrong_project(self):
        wrong = life.backup.create(life.backup.preview(self.root,self.storage))
        with self.assertRaises(ValueError):
            life.protect(self.base,self.case,wrong)

    def test_stale_case_and_cancel(self):
        result = self.ready()
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            life.close(self.base,result,cancel=stop,approved=True)
        life.forget(self.base,self.case)
        with self.assertRaises(ValueError):
            life.close(self.base,result,approved=True)
        self.assertFalse(life.cases(self.base))

    def test_guided_import(self):
        case = life.protect(self.base,self.case,self.index)
        preview = life.package_preview(case,lambda msg:None,None)
        archive = life.package.build(preview,self.base)
        case = life.attach(self.base,case,archive)
        plan = life.importer.preview(archive,self.base,'destination')
        folder = life.importer.restore(plan)
        saved = life.imported(self.base,case,plan,folder,lambda msg:None,None)
        self.assertTrue(life.review(self.base,saved).ready)
        self.assertEqual(len(life.tracked(self.base)),2)
        history.forget(self.base,saved.copy)
        self.assertFalse(life.cases(self.base))
        self.assertTrue(folder.exists())

    def test_stale_recovery_evidence(self):
        result = self.ready()
        receipt = self.entry().candidates[0]
        (receipt.path.parent/'before'/'app.py').write_bytes(b'broken')
        with self.assertRaises(ValueError):
            life.close(self.base,result,approved=True)

    def test_incompatible_package(self):
        case = life.protect(self.base,self.case,self.index)
        (self.root/'extra.txt').write_bytes(b'wrong')
        other = life.package.build(life.package.preview(life.package.portability.local(self.root)),self.base)
        with self.assertRaises(ValueError):
            life.attach(self.base,case,other)

    def test_recheck_after_signoff(self):
        done = life.close(self.base,self.ready(),approved=True)
        self.changed.write_bytes(b'drift')
        result = life.review(self.base,done)
        self.assertFalse(result.ready)
        self.assertEqual(result.stages[-1].state,'Waiting')
