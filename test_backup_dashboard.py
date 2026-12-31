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

    def test_discovery_mixed_scope_and_partial_scan(self):
        source = b.create(b.preview(self.src, self.target, exclusions=b.GENERATED))
        both = d.collection(self.target, selected=source)
        self.assertEqual((both.projects, both.stored, both.logical), (1, 10, 16))
        self.assertEqual(len(list(d.filtered(both, scope='Latest per project'))), 2)
        self.assertEqual([s.index for s in both.snapshots if s.integrity == 'Verified'], [source])
        with self.assertRaises(ValueError):
            d.files_for_review(source, self.last)
        (self.vault/'snapshots').rename(self.vault/'offline')
        partial = d.collection(self.target)
        self.assertTrue(partial.warnings)
        self.assertEqual(len(partial.snapshots), 1)
        self.vault.rename(self.target/'elsewhere')
        only = d.collection(self.target, verify=True)
        self.assertFalse(only.warnings)
        self.assertEqual(only.snapshots[0].integrity, 'Verified')
        with self.assertRaisesRegex(ValueError, 'No backup vault'):
            d.collection(self.src)
        with self.assertRaisesRegex(ValueError, 'Reconnect'):
            d.collection(self.target/'disconnected')

    def test_compare_and_recover_deleted_or_modified_file(self):
        (self.src/'nested').mkdir()
        (self.src/'nested'/'file').write_bytes(b'original')
        prior = b.create(b.preview(self.src, self.target, exclusions=b.GENERATED))
        (self.src/'nested'/'file').unlink()
        (self.src/'b').write_bytes(b'CC')
        (self.src/'package-lock.json').write_bytes(b'{}')
        now = b.create(b.preview(self.src, self.target, exclusions=b.GENERATED))
        self.src.rename(self.src.with_name('offline'))
        changes, hint = d.files_for_review(now, prior)
        self.assertIn('npm ci', hint)
        self.assertEqual([f.status for f in changes], ['Unchanged','Modified','Deleted','Added'])
        deleted = changes[2]
        restored = b.restore(deleted.index, self.target, filename=deleted.name)
        self.assertEqual((restored/'nested'/'file').read_bytes(), b'original')
        self.assertFalse((restored/'a').exists())
        for index, expected in [(now,b'CC'), (prior,b'BB')]:
            result = b.restore(index, self.target, filename='b')
            self.assertEqual((result/'b').read_bytes(), expected)
        for name in ('../a', 'nested/file', '', 'missing'):
            with self.assertRaises(ValueError):
                b.restore(now, self.target, filename=name)

    def test_corrupt_single_file_never_published(self):
        b.object_path(self.vault, sha256(b'BB').hexdigest()).write_bytes(b'XX')
        with self.assertRaisesRegex(ValueError, 'verification failed'):
            b.restore(self.last, self.target, filename='b')
        self.assertFalse(list(self.target.glob('Recovered*')))
        self.assertEqual(d.collection(self.target, verify=True).snapshots[0].integrity, 'Damaged')

    def test_low_space_and_interrupted_publication(self):
        (self.src/'new').write_bytes(b'new')
        plan = b.preview(self.src,self.target)
        with patch.object(b.shutil, 'disk_usage') as usage:
            usage.return_value.free = 0
            with self.assertRaisesRegex(ValueError, 'Insufficient'):
                b.create(plan)
            with self.assertRaisesRegex(ValueError, 'Insufficient'):
                b.restore(self.last, self.target, filename='a')
        publish = b.publish

        def stop(part, target):
            if target.suffix == '.json':
                raise OSError('interrupted')
            publish(part, target)

        with patch.object(b,'publish',stop), self.assertRaisesRegex(OSError,'interrupted'):
            b.create(plan)
        self.assertFalse((self.vault/'.writer-lock').exists())
        self.assertEqual(len(d.collection(self.target).snapshots), 2)
        b.create(b.preview(self.src,self.target))
        report = d.collection(self.target,verify=True)
        self.assertEqual(len(report.snapshots), 3)
        self.assertTrue(all(s.integrity == 'Verified' for s in report.snapshots))

    def test_abrupt_exit_keeps_history_and_blocks_new_writer(self):
        import subprocess
        import sys
        code = """
import os, sys
sys.path.insert(0, sys.argv[1])
import project_backup as b
def stop(msg):
    if msg.startswith('Rechecking'):
        os._exit(73)
b.create(b.preview(sys.argv[2], sys.argv[3]), stop)
"""
        (self.src/'new').write_bytes(b'new')
        proc = subprocess.run([sys.executable,'-I','-B','-c',code,str(Path(b.__file__).parent),
                               str(self.src),str(self.target)], timeout=30)
        self.assertEqual(proc.returncode,73)
        report = d.collection(self.target,verify=True)
        self.assertIn('Writer lock',report.warnings[0])
        self.assertEqual([s.integrity for s in report.snapshots], ['Verified']*2)
        with self.assertRaisesRegex(ValueError,'writer lock'):
            b.create(b.preview(self.src,self.target))
