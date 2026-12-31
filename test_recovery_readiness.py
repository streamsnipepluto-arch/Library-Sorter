from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from duplicates import Cancelled
import project_backup as b
import project_registry as registry
import project_schedule
import recovery_readiness as r


class RecoveryTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.app, self.src, self.dest, self.scratch = [root/n for n in ('settings','app','safe','private')]
        for path in (self.app,self.src,self.dest,self.scratch):
            path.mkdir()
        (self.src/'empty').mkdir()
        (self.src/'code.py').write_bytes(b'original')
        (self.src/'.env').write_bytes(b'private fixture')
        self.first = self.save()
        self.vault = self.dest/b.VAULT
        self.sentinel = self.scratch/'keep'
        self.sentinel.write_text('untouched')

    def save(self):
        return b.create(b.preview(self.src, self.dest))

    def review(self):
        return r.assess(self.app, self.vault)

    def clean(self):
        self.assertEqual(list(self.scratch.iterdir()), [self.sentinel])
        self.assertEqual(self.sentinel.read_text(), 'untouched')

    def test_source_offline_and_session_results(self):
        self.src.rename(self.src.with_name('away'))
        before = self.review()
        after = r.rehearse(before, self.scratch)
        self.assertEqual(before.projects[0].status, 'Not tested')
        self.assertEqual(after.projects[0].status, 'Passed')
        self.assertIn('Files · 2    Folders · 1', after.projects[0].trial.message)
        self.assertEqual(self.review().projects[0].status, 'Not tested')
        self.clean()

    def test_coverage_registry_schedules_and_bad_index(self):
        tracked = self.src.with_name('workspace')
        tracked.mkdir()
        (tracked/'file.py').write_bytes(b'test')
        registry.register(self.app, tracked)
        registry.refresh(self.app)
        project_schedule.enroll(self.app, b.preview(self.src, self.dest), 24, False)
        bad = self.first.parent/'extra.json'
        bad.write_bytes(b'{}')
        review = self.review()
        self.assertEqual(len(review.warnings), 1)
        self.assertEqual(len(review.projects), 2)
        gap, app = review.projects
        self.assertEqual(gap.coverage, 'No exact match')
        self.assertIn('Scheduled', app.notes)
        self.assertEqual(r.rehearse(review,self.scratch).projects[0].status, 'Unavailable')
        self.clean()

    def test_damaged_newest_selects_fallback(self):
        (self.src/'code.py').write_bytes(b'changed')
        latest = self.save()
        digest = next(f.digest for f in b.read_index(latest)[2] if f.name == 'code.py')
        b.object_path(self.vault,digest).write_bytes(b'corrupt')
        report = self.review()
        p, = report.projects
        self.assertEqual(p.coverage, 'Older fallback')
        self.assertEqual(p.snapshot.index, self.first)
        self.assertEqual(r.rehearse(report,self.scratch).projects[0].status, 'Passed')
        self.clean()

    def test_unavailable_and_old_date(self):
        stamp = (datetime.now(timezone.utc)-timedelta(days=45)).strftime('%Y%m%dT%H%M%S%fZ')
        old = self.first.rename(self.first.with_name(stamp+'-'+self.first.name.split('-')[1]))
        self.assertEqual(self.review().projects[0].coverage, 'Over 30 days')
        b.object_path(self.vault, b.read_index(old)[2][0].digest).unlink()
        review = self.review()
        self.assertEqual(review.projects[0].coverage, 'No verified copy')
        with self.assertRaises(ValueError):
            r.rehearse(review, self.scratch)

    def test_post_restore_mismatches(self):
        review = self.review()
        original = b.restore
        for change, expected in [('missing','inventory'), ('extra','inventory'), ('bytes','content'), ('empty','Folder')]:
            def altered(*args):
                root = original(*args)
                if change == 'missing':
                    (root/'code.py').unlink()
                elif change == 'extra':
                    (root/'other').touch()
                elif change == 'bytes':
                    (root/'code.py').write_bytes(b'modified')
                else:
                    (root/'empty').rmdir()
                return root
            with patch.object(b, 'restore', altered):
                p, = r.rehearse(review, self.scratch).projects
            self.assertEqual(p.status, 'Failed')
            self.assertIn(expected, p.trial.message)
            self.clean()

    def test_cancel_after_writing(self):
        stop = Event()
        def progress(msg):
            if 'Comparing reconstructed' in msg:
                stop.set()
        with self.assertRaises(Cancelled):
            r.rehearse(self.review(), self.scratch, progress, stop)
        self.clean()

    def test_reject_unsafe_locations_and_changed_vault(self):
        report = self.review()
        for folder in (self.vault, self.vault/'objects', self.src, self.src/'empty'):
            with self.assertRaises(ValueError):
                r.rehearse(report, folder)
        self.vault.rename(self.dest/'previous')
        self.vault.mkdir()
        with self.assertRaises(ValueError):
            r.rehearse(report, self.scratch)
        self.clean()

    def test_selected_then_batch_continues_after_failure(self):
        other = self.src.with_name('second')
        other.mkdir()
        (other/'file').write_bytes(b'second')
        b.create(b.preview(other,self.dest))
        report = r.rehearse(self.review(),self.scratch,selected=self.first)
        self.assertEqual([p.status for p in report.projects], ['Passed', 'Not tested'])
        self.first.unlink()
        report = r.rehearse(report, self.scratch)
        self.assertEqual([p.status for p in report.projects], ['Failed', 'Passed'])
        self.clean()

    def test_metadata_and_pointer_review(self):
        (self.src/'.git').write_text('gitdir: ../external')
        self.save()
        original = b.restore
        def changed_time(*args):
            root = original(*args)
            os.utime(root/'code.py', (1000000000,1000000000))
            return root
        with patch.object(b, 'restore', changed_time):
            result = r.rehearse(self.review(), self.scratch)
        self.assertEqual(result.projects[0].status, 'Review metadata')
        self.assertIn('external repository', result.projects[0].trial.message)
        self.clean()

    def test_insufficient_space(self):
        review = self.review()
        with patch.object(b.shutil, 'disk_usage') as usage:
            usage.return_value.free = 0
            result = r.rehearse(review, self.scratch)
        self.assertEqual(result.projects[0].status, 'Failed')
        self.assertIn('space', result.projects[0].trial.message)
        self.clean()
