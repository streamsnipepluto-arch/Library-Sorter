import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from duplicates import Cancelled
import project_backup as b


class BackupTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.src, self.dest = self.home/'app', self.home/'safe'
        self.dest.mkdir()
        (self.src/'.git').mkdir(parents=True)
        (self.src/'empty').mkdir()
        self.file = self.src/'code.py'
        self.file.write_bytes(b'one')
        (self.src/'.env').write_bytes(b'one')
        (self.src/'.git'/'HEAD').write_bytes(b'two')
        self.vault = self.dest/b.VAULT

    def preview(self):
        return b.preview(self.src, self.dest)

    def test_round_trip_incremental_and_immutable(self):
        p = self.preview()
        self.assertFalse(self.vault.exists())
        self.assertEqual((p.total, p.additional), (9, 6))
        first = b.create(p)
        self.assertEqual(self.preview().additional, 0)
        self.file.write_bytes(b'new')
        (self.src/'.env').unlink()
        p = self.preview()
        self.assertEqual(p.additional, 3)
        second = b.create(p)
        self.assertNotEqual(first, second)
        self.assertEqual(len(list((self.vault/'objects').glob('*/*'))), 3)
        self.src.rename(self.home/'away')
        old = b.restore(first, self.dest)
        new = b.restore(second, self.dest)
        self.assertEqual((old/'code.py').read_bytes(), b'one')
        self.assertEqual((old/'.env').read_bytes(), b'one')
        self.assertTrue((old/'empty').is_dir())
        self.assertEqual((new/'.git'/'HEAD').read_bytes(), b'two')
        self.assertEqual((new/'code.py').read_bytes(), b'new')
        self.assertFalse((new/'.env').exists())

    def test_overlap_and_replaced_destination(self):
        for target in (self.src, self.src/'empty', self.home):
            with self.assertRaises(ValueError):
                b.preview(self.src, target)
        p = self.preview()
        self.dest.rename(self.home/'previous')
        self.dest.mkdir()
        with self.assertRaises(ValueError):
            b.create(p)
        self.assertFalse(self.vault.exists())

    def test_same_size_edit_with_original_timestamp(self):
        p = self.preview()
        stamp = self.file.stat().st_mtime_ns
        self.file.write_bytes(b'zzz')
        os.utime(self.file, ns=(stamp, stamp))
        with self.assertRaises(ValueError):
            b.create(p)
        self.assertFalse(self.vault.exists())

    def test_cancel_mid_copy_and_retry(self):
        stop = Event()
        def progress(msg):
            if msg.startswith('Copying') and '2 objects' in msg:
                stop.set()
        with self.assertRaises(Cancelled):
            b.create(self.preview(), progress, stop)
        self.assertFalse(list(self.vault.rglob('*.json')))
        self.assertFalse(list(self.vault.glob('.incomplete-*')))
        self.assertTrue(b.create(self.preview()).exists())

    def test_edit_during_copy(self):
        def progress(msg):
            if msg.startswith('Rechecking'):
                (self.src/'extra').touch()
        with self.assertRaises(ValueError):
            b.create(self.preview(), progress)
        self.assertFalse(list(self.vault.rglob('*.json')))

    def test_corrupt_object_stops_reuse_and_restore(self):
        index = b.create(self.preview())
        obj = next((self.vault/'objects').glob('*/*'))
        obj.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            self.preview()
        with self.assertRaises(ValueError):
            b.restore(index, self.dest)
        self.assertEqual(list(self.dest.iterdir()), [self.vault])
        self.assertEqual(obj.read_bytes(), b'bad')

    def test_damaged_index_and_unsafe_paths(self):
        index = b.create(self.preview())
        data = json.loads(index.read_bytes())
        index.write_bytes(b'{}')
        with self.assertRaises(ValueError):
            b.restore(index, self.dest)
        for name in ('../escape', '/escape', 'C:/escape', 'a\\..\\escape', 'file:stream'):
            data['files'][0]['name'] = name
            raw = json.dumps(data).encode()
            forged = index.with_name('bad-'+b.sha256(raw).hexdigest()+'.json')
            forged.write_bytes(raw)
            with self.assertRaises(ValueError):
                b.restore(forged, self.dest)
        self.assertEqual(list(self.dest.iterdir()), [self.vault])

    def test_no_space(self):
        plan = self.preview()
        with patch.object(b.shutil, 'disk_usage') as space:
            space.return_value.free = 0
            with self.assertRaises(ValueError):
                b.create(plan)
        self.assertFalse(self.vault.exists())

    def test_links_rejected(self):
        link = self.src/'link'
        try:
            link.symlink_to(self.file)
        except OSError:
            self.skipTest('Cannot create local symlinks')
        with self.assertRaises(ValueError):
            self.preview()
        link.unlink()
        self.vault.symlink_to(self.src, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.preview()

    def test_snapshot_reuse_after_deleted_object_requires_new_preview(self):
        b.create(self.preview())
        plan = self.preview()
        next((self.vault/'objects').glob('*/*')).unlink()
        with self.assertRaises(ValueError):
            b.create(plan)
        self.assertEqual(len(list(self.vault.rglob('*.json'))), 1)

    def test_cancel_restore_removes_partial_output(self):
        index = b.create(self.preview())
        stop = Event()
        with self.assertRaises(Cancelled):
            b.restore(index, self.dest, lambda msg: stop.set(), stop)
        self.assertEqual(list(self.dest.iterdir()), [self.vault])
