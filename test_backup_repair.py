"""Real camera receipts, disposable data and simulated independent drives."""
import os
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import backup_repair as repair
import duplicates
import receipts
import test_card_readiness


class Repair(unittest.TestCase):
    def setUp(self):
        self.fixture = f = test_card_readiness.Readiness()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.card = f.f
        self.directory = self.card.root
        self.card.run_plan(f.plan)
        self.primary,self.backup = [x.dst for x in f.plan.copies]
        self.backup.unlink()
        self.report = f.audit()

    def prepare(self):
        return repair.prepare(self.directory,self.report,str,None)

    def execute(self,plan):
        return repair.execute(self.directory,plan,str,None)

    def test_one_copy_recheck_retry_and_undo(self):
        plan = self.prepare()
        self.assertTrue(plan.ready)
        self.assertEqual(len(plan.copies),1)
        self.assertEqual(plan.space[0][1],len(self.card.jpg))
        self.assertIn(str(self.backup),plan.review())
        before = self.primary.stat().st_mtime_ns
        batch = self.execute(plan)
        self.assertTrue(self.fixture.audit().covered)
        self.assertFalse(self.prepare().ready)
        self.assertEqual(self.primary.stat().st_mtime_ns,before)
        self.assertEqual(receipts.undo(self.directory,batch,repair.fs.restore_entry),(1,0))
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.card.photo.read_bytes(),self.card.jpg)
        self.assertEqual(self.primary.read_bytes(),self.card.jpg)

    def test_both_missing(self):
        self.primary.unlink()
        plan = self.prepare()
        self.assertEqual(len(plan.space),2)
        self.execute(plan)
        self.assertTrue(self.fixture.audit().covered)

    def test_corrupt_file_and_late_conflict(self):
        plan = self.prepare()
        self.backup.write_bytes(b'keep')
        self.assertFalse(self.prepare().ready)
        with self.assertRaises(ValueError): self.execute(plan)
        self.assertEqual(self.backup.read_bytes(),b'keep')

    def test_replaced_folder(self):
        folder = self.backup.parent
        folder.rename(folder.with_name('previous'))
        folder.mkdir()
        self.assertFalse(self.prepare().ready)

    def test_offline_same_disk_and_unknown(self):
        for n in (None,0,1):
            self.fixture.numbers['archive'] = n
            self.assertFalse(self.prepare().ready)
        self.card.mounts.pop('archive')
        self.assertFalse(self.prepare().ready)

    def test_reserve_rechecked(self):
        plan = self.prepare()
        with patch.object(repair.shutil,'disk_usage',return_value=SimpleNamespace(free=repair.RESERVE)):
            self.assertFalse(self.prepare().ready)
            with self.assertRaises(ValueError): self.execute(plan)
        self.assertFalse(self.backup.exists())

    def test_mutation_after_preflight(self):
        plan = self.prepare()
        def notify(text):
            if text.startswith('Verifying repair'):
                path = self.card.photo
                before = path.stat()
                path.write_bytes(b'x'*before.st_size)
                os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
        with self.assertRaises(ValueError): repair.execute(self.directory,plan,notify,None)
        self.assertFalse(self.backup.exists())

    def test_stop_and_remap(self):
        plan = self.prepare()
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): repair.execute(self.directory,plan,str,stop)
        self.fixture.numbers['archive'] = 5
        with self.assertRaises(ValueError): self.execute(plan)
        self.assertFalse(self.backup.exists())
