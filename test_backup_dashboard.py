from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

import backup_dashboard as d
import project_backup as b
from duplicates import Cancelled


class DashboardTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.src, self.target = root/'demo', root/'safe'
        self.src.mkdir()
        self.target.mkdir()
        (self.src/'a').write_bytes(b'AAA')
        (self.src/'b').write_bytes(b'AAA')
        self.first = b.create(b.preview(self.src, self.target))
        self.vault = self.target/b.VAULT
        (self.src/'b').write_bytes(b'BB')
        self.last = b.create(b.preview(self.src, self.target))

    def test_shared_content_and_history_without_source(self):
        self.src.rename(self.src.with_name('offline'))
        with patch.object(b, 'stream', side_effect=AssertionError):
            report = d.scan(self.vault)
        self.assertEqual((report.projects, report.logical, report.stored), (1, 11, 5))
        self.assertEqual([r.integrity for r in report.snapshots], ['Unchecked']*2)
        self.assertEqual([s.index for s in d.filtered(report, 'DeMo', 'Latest per project')], [self.last])
        self.assertEqual(len(list(d.filtered(report, integrity='Verified'))), 0)

    def test_verify_once_per_digest(self):
        with patch.object(b, 'stream', wraps=b.stream) as stream:
            report = d.scan(self.target, verify=True)
        self.assertEqual(stream.call_count, 2)
        self.assertTrue(all(r.integrity == 'Verified' for r in report.snapshots))
        report = d.scan(self.target, selected=self.first)
        self.assertEqual([r.integrity for r in report.snapshots], ['Unchecked', 'Verified'])
        self.assertTrue(all(s.integrity == 'Unchecked' for s in d.scan(self.target).snapshots))

    def test_shared_corruption_and_missing(self):
        obj = b.object_path(self.vault, sha256(b'AAA').hexdigest())
        obj.write_bytes(b'XXX')
        self.assertEqual(d.scan(self.target).snapshots[0].integrity, 'Unchecked')
        report = d.scan(self.target, selected=self.first)
        self.assertEqual(len(list(d.filtered(report, 'mismatch', integrity='Damaged'))), 2)
        obj.unlink()
        report = d.scan(self.target)
        self.assertEqual(report.stored, 2)
        self.assertTrue(all('Missing object' in s.issue for s in report.snapshots))

    def test_bad_index_isolated(self):
        self.first.write_bytes(b'bad')
        report = d.scan(self.target, verify=True)
        self.assertEqual([s.integrity for s in report.snapshots], ['Verified', 'Invalid index'])
        self.assertEqual(report.logical, 5)
        self.assertEqual(report.projects, 1)

    def test_malformed_and_duplicate_records(self):
        data = json.loads(self.first.read_bytes())
        data['files'][0]['name'] = data['files'][1]['name']
        for raw in (json.dumps(data).encode(), b'{}', b'[]', b'not json'):
            path = self.first.with_name('bad-'+sha256(raw).hexdigest()+'.json')
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                b.restore(path, self.target)
        self.assertEqual(len(list(d.filtered(d.scan(self.target), integrity='Invalid index'))), 4)

    def test_age_is_latest_per_path(self):
        old = datetime.now(timezone.utc)-timedelta(days=45)
        def rename(path, stamp):
            return path.rename(path.with_name(stamp.strftime('%Y%m%dT%H%M%S%fZ')+'-'+path.name.split('-')[1]))
        rename(self.first, old)
        scope = 'Latest over 30 days'
        self.assertFalse(list(d.filtered(d.scan(self.target), scope=scope)))
        latest = rename(self.last, old+timedelta(days=2))
        self.assertEqual([r.index for r in d.filtered(d.scan(self.target), scope=scope)], [latest])
        rename(latest, old+timedelta(days=60))
        report = d.scan(self.target)
        self.assertEqual(report.snapshots[0].age(report.observed), 'Future date')

    def test_cancel_and_missing_selection(self):
        cancel = Event()
        cancel.set()
        with self.assertRaises(Cancelled):
            d.scan(self.target, cancel=cancel)
        self.first.unlink()
        with self.assertRaises(ValueError):
            d.scan(self.target, selected=self.first)
        self.last.unlink()
        self.assertEqual(d.scan(self.target).snapshots, ())
