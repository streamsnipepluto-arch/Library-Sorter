import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import project_registry as reg


class RegistryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        self.root = self.dir/'Code'
        self.root.mkdir()
        self.file = self.root/'main.py'
        self.file.write_text('pass')
        self.rid = reg.register(self.dir, self.root)

    def scan(self):
        reg.refresh(self.dir)
        return reg.records(self.dir)[0]

    def test_lifecycle_and_history(self):
        row = self.scan()
        self.assertEqual(row['state'], 'New')
        self.assertEqual(self.scan()['state'], 'Unchanged')
        self.file.write_text('new contents')
        self.assertEqual(self.scan()['state'], 'Modified')
        self.file.unlink()
        self.assertEqual(self.scan()['state'], 'Missing')
        self.assertEqual(self.scan()['state'], 'Missing')
        self.file.write_text('again')
        restored = self.scan()
        self.assertEqual(restored['state'], 'Returned')
        self.assertEqual(restored['first_seen'], row['first_seen'])
        self.assertEqual([e['action'] for e in reg.history(self.dir, row['id'])],
                         ['Returned', 'Missing', 'Modified', 'New'])

    def test_metadata_only_and_manifest(self):
        manifest = self.root/'requirements.txt'
        manifest.write_text('one')
        with patch.object(Path, 'open', side_effect=AssertionError):
            row = self.scan()
        self.assertEqual(row['kind'], 'Project')
        manifest.write_text('two\nthree')
        self.assertEqual(self.scan()['state'], 'Modified')
        self.file.rename(self.root/'app.py')
        self.assertEqual(self.scan()['state'], 'Modified')

    def test_missing_root_and_unplugged(self):
        row = self.scan()
        self.root.rename(self.dir/'Elsewhere')
        self.assertEqual(dict(row), dict(self.scan()))
        with patch.object(reg.volumes, 'online', return_value={}):
            self.assertEqual(dict(row), dict(self.scan()))
        self.assertEqual(reg.roots(self.dir)[0]['status'], 'Unavailable')

    def test_ambiguous_or_replaced_drive_rolls_back(self):
        row = self.scan()
        self.file.unlink()
        mounts = reg.volumes.online()
        with patch.object(reg.volumes, 'online', side_effect=[mounts, {}]):
            self.assertEqual(dict(row), dict(self.scan()))
        self.assertEqual(len(reg.history(self.dir, row['id'])), 1)

    def test_volume_remap(self):
        record = reg.roots(self.dir)[0]
        other_mount = self.dir/'Remounted'
        self.assertEqual(reg.location(record, {record['uid']: other_mount}),
                         other_mount/self.root.relative_to(self.root.anchor))
        with self.assertRaises(ValueError):
            reg.location(record, {})

    def test_partial_and_truncated(self):
        row = self.scan()
        self.file.unlink()
        with patch.object(os, 'scandir', side_effect=PermissionError):
            self.assertEqual(dict(row), dict(self.scan()))
        self.assertEqual(reg.roots(self.dir)[0]['status'], 'Partial')
        self.file.touch()
        orig = reg.dev.discover
        with patch.object(reg.dev, 'discover', side_effect=lambda *a, **k: orig(*a, **k, max_entries=0)):
            self.assertEqual(dict(row), dict(self.scan()))
        self.assertEqual(reg.roots(self.dir)[0]['status'], 'Entry limit')

    def test_cancellation_after_write(self):
        row = self.scan()
        self.file.write_text('larger')
        stop = threading.Event()
        apply = reg.apply

        def interrupt(*args):
            apply(*args)
            stop.set()

        with patch.object(reg, 'apply', side_effect=interrupt), self.assertRaises(Cancelled):
            reg.refresh(self.dir, cancel=stop)
        self.assertEqual(dict(row), dict(reg.records(self.dir)[0]))
        self.assertEqual(len(reg.history(self.dir, row['id'])), 1)

    def test_overlapping_roots_and_forget(self):
        self.assertEqual(reg.register(self.dir, self.root), self.rid)
        with self.assertRaises(ValueError):
            reg.register(self.dir, self.dir)
        (self.root/'Nested').mkdir()
        with self.assertRaises(ValueError):
            reg.register(self.dir, self.root/'Nested')
        row = self.scan()
        reg.forget(self.dir, self.rid)
        self.assertFalse(reg.roots(self.dir) or reg.records(self.dir) or reg.history(self.dir, row['id']))
        self.assertTrue(self.file.exists())

    def test_independent_roots_and_scope(self):
        other = self.dir/'School'
        other.mkdir()
        (other/'hello.py').touch()
        rid = reg.register(self.dir, other)
        reg.refresh(self.dir, root_id=rid)
        self.assertEqual([p['root'] for p in reg.records(self.dir)], [rid])
        reg.refresh(self.dir)
        self.assertEqual([p['state'] for p in reg.records(self.dir)], ['New','Unchanged'])
        self.root.rename(self.dir/'Unavailable')
        (other/'hello.py').unlink()
        reg.refresh(self.dir)
        self.assertEqual([p['state'] for p in reg.records(self.dir)], ['New','Missing'])

    def test_replaced_folder_same_path(self):
        row = self.scan()
        self.root.rename(self.dir/'Original')
        self.root.mkdir()
        self.assertEqual(dict(row), dict(self.scan()))
        self.assertEqual(reg.roots(self.dir)[0]['status'], 'Unavailable')

    def test_remount_refresh_preserves_project_id(self):
        row = self.scan()
        record = reg.roots(self.dir)[0]
        mount = self.dir/'Mount'
        new_root = mount/record['rel']
        new_root.parent.mkdir(parents=True, exist_ok=True)
        self.root.rename(new_root)
        with patch.object(reg.volumes, 'online', return_value={record['uid']: mount}):
            after = self.scan()
        self.assertEqual(after['id'], row['id'])
        self.assertEqual(after['state'], 'Unchanged')
