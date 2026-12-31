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

    def test_source_only_generated_link_round_trip(self):
        import backup_dashboard
        output = self.src/'.next'/'node_modules'
        output.mkdir(parents=True)
        (output/'compiled.js').write_bytes(b'compiled')
        outside = self.home/'private'
        outside.mkdir()
        (outside/'secret').write_bytes(b'must never be read')
        link = output/'pg-587764f78a6c7a9c'
        if os.name == 'nt':
            import subprocess
            subprocess.run(['cmd.exe', '/c', 'mklink', '/J', str(link), str(outside)], check=True)
            self.addCleanup(link.rmdir)
        else:
            link.symlink_to(outside, target_is_directory=True)
        full = b.preview(self.src, self.dest, diagnostic=True)
        self.assertEqual(full.blockers, (link.relative_to(self.src).as_posix(),))
        self.assertNotIn('secret', str(full.files))
        with self.assertRaises(ValueError):
            b.create(full)
        self.assertFalse(list(self.dest.iterdir()))
        (self.src/'package-lock.json').write_bytes(b'{}')
        (self.src/'desktop').mkdir()
        (self.src/'desktop'/'main.cjs').write_bytes(b'entry')
        self.assertEqual(b.parent_workspace(self.src/'desktop'), self.src)
        plan = b.preview(self.src, self.dest, exclusions=b.GENERATED)
        self.assertEqual(plan.omitted, (b.Omission('.next', 8, 3, 1),))
        self.assertEqual(plan.skipped_bytes, 8)
        self.assertFalse(list(self.dest.iterdir()))
        index = b.create(plan)
        self.assertFalse(self.vault.exists())
        self.assertEqual(index.parent.parent.name, b.SOURCE_VAULT)
        with self.assertRaisesRegex(ValueError, 'Source-only'):
            b.read_index(index)
        row, = backup_dashboard.scan(plan.vault, verify=True).snapshots
        self.assertEqual(row.integrity, 'Verified')
        self.assertEqual(row.omitted, plan.omitted)
        restored = b.restore(index, self.dest)
        self.assertFalse((restored/'.next').exists())
        for name in ('.env', '.git/HEAD', 'package-lock.json', 'code.py', 'desktop/main.cjs'):
            self.assertEqual((restored/name).read_bytes(), (self.src/name).read_bytes())
        self.assertEqual(b.preview(self.src, self.dest, exclusions=b.GENERATED).additional, 0)

    def test_rules_are_exact_and_git_is_preserved(self):
        for name in ('.git/node_modules', '.next-test', 'src/node_modules', '.venv', 'build'):
            path = self.src/name
            path.mkdir(parents=True)
            (path/'data').write_bytes(b'local')
        (self.src/'.next').write_bytes(b'ordinary file')
        plan = b.preview(self.src, self.dest, exclusions=('node_modules', '.next'))
        self.assertEqual([i.name for i in plan.omitted], ['src/node_modules'])
        self.assertIn('.git/node_modules/data', {f.name for f in plan.files})
        self.assertIn('.next', {f.name for f in plan.files})
        for name in ('src', '.git', '../', 'build', '*'):
            with self.assertRaises(ValueError):
                b.preview(self.src, self.dest, exclusions=(name,))
        (self.src/'node_modules').mkdir()
        with self.assertRaisesRegex(ValueError, 'changed'):
            b.create(plan)

    def test_source_only_rechecks_included_files_and_rejects_new_links(self):
        plan = b.preview(self.src, self.dest, exclusions=b.GENERATED)
        self.file.write_bytes(b'edit')
        with self.assertRaisesRegex(ValueError, 'changed'):
            b.create(plan)
        plan = b.preview(self.src, self.dest, exclusions=b.GENERATED)
        try:
            (self.src/'alias').symlink_to(self.file)
        except OSError:
            self.skipTest('Symlink privilege unavailable')
        with self.assertRaises(ValueError):
            b.create(plan)
        self.assertTrue(b.preview(self.src, self.dest, exclusions=b.GENERATED, diagnostic=True).blockers)
        self.assertFalse(list(self.dest.iterdir()))

    def test_no_publish_if_all_content_excluded(self):
        source = self.home/'only'
        (source/'.next').mkdir(parents=True)
        (source/'.next'/'generated').touch()
        plan = b.preview(source, self.dest, exclusions=b.GENERATED, diagnostic=True)
        self.assertFalse(plan.files)
        with self.assertRaises(ValueError):
            b.create(plan)
        self.assertFalse(list(self.dest.iterdir()))

    def test_source_index_rejects_ambiguous_coverage(self):
        (self.src/'.next').mkdir()
        index = b.create(b.preview(self.src, self.dest, exclusions=b.GENERATED))
        data = json.loads(index.read_bytes())
        for invalid in ('../.next', '.git/.next', 'code.py'):
            data['omitted'][0]['name'] = invalid
            raw = json.dumps(data).encode()
            forged = index.with_name('bad-'+b.sha256(raw).hexdigest()+'.json')
            forged.write_bytes(raw)
            with self.assertRaises(ValueError):
                b.restore(forged, self.dest)

    def test_directory_link_at_rule_boundary_stays_blocked(self):
        outside = self.home/'external'
        outside.mkdir()
        (outside/'unique.py').write_bytes(b'private')
        link = self.src/'node_modules'
        if os.name == 'nt':
            import subprocess
            subprocess.run(['cmd.exe', '/c', 'mklink', '/J', str(link), str(outside)], check=True)
            self.addCleanup(link.rmdir)
        else:
            link.symlink_to(outside, target_is_directory=True)
        plan = b.preview(self.src, self.dest, diagnostic=True, exclusions=b.GENERATED)
        self.assertEqual(plan.blockers, ('node_modules',))
        self.assertEqual(plan.omitted, ())
        with self.assertRaises(ValueError):
            b.create(plan)
        self.assertFalse(list(self.dest.iterdir()))

    def test_generated_estimate_respects_budget_and_cancel(self):
        generated = self.src/'.next'
        generated.mkdir()
        (generated/'file.js').write_bytes(b'compiled')
        self.assertEqual(b.estimate(generated, lambda msg: None, None, 0), (0, 0, 1))
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            b.estimate(generated, lambda msg: None, stop, 5)

    def test_full_and_source_vaults_are_independent(self):
        import backup_dashboard
        (self.src/'.next').mkdir()
        (self.src/'.next'/'file.js').write_bytes(b'compiled')
        full = b.create(self.preview())
        source = b.create(b.preview(self.src, self.dest, exclusions=b.GENERATED))
        self.assertEqual(backup_dashboard.scan(self.dest).snapshots[0].index, full)
        self.assertEqual(backup_dashboard.scan(source.parent.parent).snapshots[0].index, source)
        self.assertTrue((b.restore(full, self.dest)/'.next'/'file.js').exists())
        self.assertFalse((b.restore(source, self.dest)/'.next').exists())
