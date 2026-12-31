from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from duplicates import Cancelled
import project_backup as b
import project_schedule
import backup_retention as r


class RetentionTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.app, self.src, self.dest, self.other = [root/n for n in ('settings','app','safe','other')]
        for d in (self.app, self.src, self.dest, self.other):
            d.mkdir()
        self.vault = self.dest/b.VAULT
        self.file = self.src/'code.py'
        self.now = datetime.now(timezone.utc)
        self.file.write_bytes(b'original')
        self.old = self.save(90)
        self.duplicate = self.save(60)
        self.file.write_bytes(b'changed')
        self.new = self.save(1)

    def save(self, days, source=None):
        path = b.create(b.preview(source or self.src, self.dest))
        stamp = (self.now-timedelta(days=days)).strftime('%Y%m%dT%H%M%S%fZ')
        return path.rename(path.with_name(stamp+'-'+path.name.split('-')[1]))

    def plan(self, newest=1, days=30, duplicates=False):
        return r.preview(self.app, self.vault, str(self.src), r.Policy(newest, days, duplicates), now=self.now)

    def apply(self, plan):
        return r.apply(self.app, plan, approved=True)

    def test_preview_and_explicit_approval(self):
        plan = self.plan(duplicates=True)
        self.assertEqual(plan.pending, (self.old,))
        self.assertEqual(plan.reclaim, self.old.stat().st_size)
        self.assertGreater(plan.growth, 0)
        self.assertFalse(plan.release)
        with self.assertRaises(ValueError):
            r.apply(self.app, plan)
        self.assertEqual(len(list(self.vault.rglob('*.json'))), 3)
        self.assertEqual(self.apply(plan), (1,0))
        self.assertTrue(self.duplicate.exists())

    def test_free_once_and_keep_latest(self):
        plan = self.plan(days=0)
        self.assertEqual(plan.reclaim, 8+self.old.stat().st_size+self.duplicate.stat().st_size)
        self.assertEqual(self.apply(plan), (2,1))
        self.assertEqual((b.restore(self.new, self.dest)/'code.py').read_bytes(), b'changed')
        self.assertEqual(self.file.read_bytes(), b'changed')

    def test_other_project_and_unreferenced_data_survive(self):
        (self.other/'other.py').write_bytes(b'original')
        shared = self.save(20, self.other)
        orphan = self.vault/'objects'/'unrelated'
        orphan.write_bytes(b'keep')
        plan = self.plan()
        self.assertFalse(plan.release)
        self.apply(plan)
        self.assertEqual((b.restore(shared, self.dest)/'other.py').read_bytes(), b'original')
        self.assertTrue(orphan.exists())

    def test_guardrails(self):
        self.assertEqual(self.plan(2).pending, (self.old,))
        self.assertEqual(self.plan(days=70).pending, (self.old,))
        self.assertFalse(self.plan(3).pending)
        with self.assertRaises(ValueError):
            r.Policy(0, 0, False)
        with self.assertRaises(ValueError):
            self.apply(self.plan(3))

    def test_stale_new_index(self):
        plan = self.plan()
        self.save(5)
        with self.assertRaises(ValueError):
            self.apply(plan)
        self.assertTrue(self.old.exists())

    def test_corruption_in_retained_object_blocks(self):
        plan = self.plan()
        f = b.read_index(self.new)[2][0]
        b.object_path(self.vault, f.digest).write_bytes(b'corrupt')
        with self.assertRaises(ValueError):
            self.apply(plan)
        self.assertTrue(self.old.exists())

    def test_bad_or_unknown_index(self):
        bad = self.old.parent/'other.json'
        bad.write_text('bad')
        with self.assertRaises(ValueError):
            self.plan()
        bad.unlink()
        self.new.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            self.plan()

    def test_scheduled_baseline_protected(self):
        index = project_schedule.enroll(self.app, b.preview(self.src,self.dest), 24, False)
        rule, = project_schedule.records(self.app)
        project_schedule.change(self.app, rule, 'Pause')
        b.create(b.preview(self.src,self.dest))
        plan = r.preview(self.app,self.vault,str(self.src),r.Policy(1,0,False))
        self.assertNotIn(index, plan.pending)
        self.assertIn('Schedule baseline', [row.reason for row in plan.rows])

    def test_cancel_at_commit_boundary_and_lock(self):
        plan = self.plan()
        stop = Event()
        def progress(msg):
            if msg.startswith('Final'):
                stop.set()
        with self.assertRaises(Cancelled):
            r.apply(self.app, plan, progress, stop, approved=True)
        with b.writer(self.vault):
            with self.assertRaises(ValueError):
                self.apply(plan)
            with self.assertRaises(ValueError):
                self.save(10)
        self.assertTrue(self.old.exists())
        self.assertFalse((self.vault/'.writer-lock').exists())

    def test_interrupted_index_removal_keeps_objects(self):
        plan = self.plan()
        unlink = Path.unlink
        def fail(path, *args, **kwargs):
            if path == self.old:
                raise PermissionError()
            return unlink(path,*args,**kwargs)
        with patch.object(Path, 'unlink', fail), self.assertRaisesRegex(ValueError, 'interrupted'):
            self.apply(plan)
        self.assertEqual((b.restore(self.old, self.dest)/'code.py').read_bytes(), b'original')
        self.assertTrue(self.new.exists())
