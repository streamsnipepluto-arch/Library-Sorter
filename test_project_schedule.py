import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
from unittest import TestCase

from duplicates import Cancelled
import project_backup as backup
import project_schedule as jobs


class ScheduleTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.app, self.src, self.dest = root/'settings', root/'app', root/'safe'
        for folder in (self.app, self.src, self.dest):
            folder.mkdir()
        self.file = self.src/'scene.py'
        self.file.write_bytes(b'old')
        self.plan = backup.preview(self.src, self.dest)

    def row(self):
        rule, = jobs.records(self.app)
        return rule

    def due(self):
        return jobs.claim(self.app, True, now=self.row()['due'])

    def test_no_default_and_enroll_only_after_success(self):
        self.assertIsNone(jobs.claim(self.app, True))
        self.assertFalse(list(self.app.iterdir()))
        with self.assertRaises(ValueError):
            jobs.enroll(self.app, self.plan, 42, True)
        self.file.write_bytes(b'new')
        with self.assertRaises(ValueError):
            jobs.enroll(self.app, self.plan, 24, True)
        self.assertFalse(jobs.records(self.app))

    def test_idle_and_skipped_intervals(self):
        jobs.enroll(self.app, self.plan, 6, True)
        due = self.row()['due']
        self.assertIsNone(jobs.claim(self.app, True, due-1))
        self.assertIsNone(jobs.claim(self.app, False, due))
        later = due+60*24*3600
        rule = jobs.claim(self.app, True, later)
        self.assertIsNotNone(rule)
        self.assertIsNone(jobs.claim(self.app, True, later))
        self.assertEqual(self.row()['due'], later+6*3600)

    def test_idle_project_does_not_block_other_due_project(self):
        jobs.enroll(self.app, self.plan, 1, True)
        other = self.src.with_name('other')
        other.mkdir()
        (other/'b').write_bytes(b'other')
        jobs.enroll(self.app, backup.preview(other, self.dest), 6, False)
        rule = jobs.claim(self.app, False, int(time.time())+36000)
        self.assertEqual(rule['source'], str(other))

    def test_unchanged_and_same_size_change(self):
        first = jobs.enroll(self.app, self.plan, 24, False)
        self.assertEqual(jobs.run(self.app, self.due()), 'Unchanged · verified')
        self.assertEqual(list(first.parent.iterdir()), [first])
        stamp = self.file.stat().st_mtime_ns
        self.file.write_bytes(b'new')
        os.utime(self.file, ns=(stamp, stamp))
        self.assertEqual(jobs.run(self.app, self.due()), 'Snapshot verified')
        second = first.parent/self.row()['filename']
        self.assertNotEqual(first, second)
        self.assertEqual((backup.restore(second, self.dest)/self.file.name).read_bytes(), b'new')
        self.assertEqual((backup.restore(first, self.dest)/self.file.name).read_bytes(), b'old')

    def test_missing_index_republished(self):
        first = jobs.enroll(self.app, self.plan, 24, False)
        first.unlink()
        self.assertEqual(jobs.run(self.app, self.due()), 'Snapshot verified')
        self.assertTrue((first.parent/self.row()['filename']).is_file())

    def test_drive_offline_and_replaced(self):
        first = jobs.enroll(self.app, self.plan, 1, False)
        away = self.dest.with_name('away')
        self.dest.rename(away)
        for replacement in (False, True):
            if replacement:
                self.dest.mkdir()
            with self.assertRaises(ValueError) as error:
                jobs.run(self.app, self.due())
            self.assertNotIn(str(self.dest), str(error.exception))
            self.assertEqual(self.row()['filename'], first.name)
            self.assertIn('unavailable', self.row()['status'])
        self.assertFalse(list(self.dest.iterdir()))

    def test_replaced_vault_and_source(self):
        jobs.enroll(self.app, self.plan, 1, False)
        for folder in (self.dest/backup.VAULT, self.src):
            away = folder.with_name('disconnected')
            folder.rename(away)
            folder.mkdir()
            with self.assertRaises(ValueError):
                jobs.run(self.app, self.due())
            self.assertIn('unavailable', self.row()['status'])
            folder.rmdir()
            away.rename(folder)

    def test_corruption_is_not_reported_as_unchanged(self):
        first = jobs.enroll(self.app, self.plan, 6, True)
        obj = backup.object_path(self.dest/backup.VAULT, self.plan.files[0].digest)
        obj.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            jobs.run(self.app, self.due())
        self.assertIn('integrity', self.row()['status'])
        self.assertEqual(self.row()['filename'], first.name)

    def test_pause_resume_stale_claim_and_remove(self):
        first = jobs.enroll(self.app, self.plan, 24, True)
        rule = self.due()
        jobs.change(self.app, rule, 'Pause')
        with self.assertRaises(Cancelled):
            jobs.run(self.app, rule)
        self.assertIsNone(self.due())
        with self.assertRaises(ValueError):
            jobs.change(self.app, rule, 'Remove')
        jobs.change(self.app, self.row(), 'Resume')
        self.assertIsNotNone(self.due())
        jobs.change(self.app, self.row(), 'Remove')
        self.assertFalse(jobs.records(self.app))
        self.assertTrue(first.is_file())

    def test_stop_defers_retry(self):
        jobs.enroll(self.app, self.plan, 1, False)
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            jobs.run(self.app, self.due(), cancel=stop)
        self.assertEqual(self.row()['status'], 'Stopped')
        self.assertIsNone(jobs.claim(self.app, True))

    def test_retime_while_paused(self):
        first = jobs.enroll(self.app, self.plan, 6, True)
        jobs.change(self.app, self.row(), 'Pause')
        jobs.retime(self.app, self.row(), 168, False)
        row = self.row()
        self.assertEqual((row['hours'], row['idle'], row['paused']), (168, 0, 1))
        self.assertEqual(row['filename'], first.name)
        with self.assertRaises(ValueError):
            jobs.change(self.app, row, 'Queue check')
        self.assertIsNone(self.due())
