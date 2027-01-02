"""Isolated tests for the public local storage contract. No desktop profile required."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock
from uuid import uuid4
import json
import os
import shutil
import tempfile

import storage_api as api
import storage_files
import volumes


class StorageTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.profile = self.base/'profile'
        self.card = self.base/'card'
        self.backup = self.base/'backup'
        self.private = self.base/'managed'
        for path in [self.profile, self.card, self.backup, self.private]:
            path.mkdir()
        self.source = self.card/'Shot.mov'
        self.source.write_bytes(b'camera bytes')
        self.target = self.backup/self.source.name
        self.roots = {'card': self.card, 'backup': self.backup}
        self.enabled = True
        self.client = self.connect()

    def connect(self, **changes):
        config = dict(client='camera', roots=self.roots, protected_roots=[self.private],
                      authorize=lambda client, action, ref: self.enabled)
        return api.StorageAPI(self.profile, **{**config, **changes})

    def register(self, **options):
        return self.client.register_asset('card', 'Shot.mov', role='main', **options)

    def test_idempotent_registration_and_restart(self):
        pin = self.register()
        other = self.connect()
        self.assertEqual(pin, other.register_asset('card', 'Shot.mov', role='main'))
        self.assertEqual('available', other.resolve_asset(pin))
        self.assertTrue(other.verify_integrity(pin))
        self.assertEqual(1, len(other.get_operation_history(pin)))
        self.assertEqual(['storage-api-v1.sqlite3'], [p.name for p in self.profile.iterdir()])

    def test_simultaneous_registrations(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda i: self.register(), range(8)))
        self.assertEqual(1, len(set(results)))
        self.assertEqual(1, len(self.client.get_operation_history(results[0])))

    def test_status_json_is_closed_and_path_free(self):
        pin = self.register()
        raw = self.client.read_asset(pin)
        self.assertLessEqual(len(raw), 2048)
        self.assertEqual(json.loads(raw), {
            'schema': 'berserk.library-sorter.asset/v1',
            'asset': dict(schema='berserk.hub.reference/v1', owner='library-sorter',
                          namespace=pin.namespace, record_type='asset',
                          stable_id=pin.stable_id, revision=pin.revision),
            'status': 'available'})
        self.assertEqual(pin, api.AssetRef.from_dict(pin.to_dict()))
        for extra in [dict(path='x'), dict(owner='other'), dict(record_type='shot'),
                      dict(schema='v2'), dict(stable_id='../x'), dict(revision=1),
                      dict(namespace='bad')]:
            with self.assertRaises(api.StorageError):
                api.AssetRef.from_dict({**pin.to_dict(), **extra})

    def test_namespace_and_lookup(self):
        pin = self.register()
        with self.assertRaisesRegex(api.StorageError, 'unrelated'):
            self.client.read_asset(replace(pin, namespace=str(uuid4())))
        unknown = replace(pin, stable_id='unknown')
        self.assertEqual('missing', self.client.resolve_asset(unknown))
        self.assertEqual(unknown.to_dict(), json.loads(self.client.read_asset(unknown))['asset'])

    def test_replacement_requires_current_revision(self):
        old = self.register()
        self.source.write_bytes(b'changed recording')
        self.assertEqual('changed', self.client.resolve_asset(old))
        with self.assertRaisesRegex(api.StorageError, 'changed'):
            self.client.read_asset(old)
        with self.assertRaisesRegex(api.StorageError, 'revision required'):
            self.register()
        new = self.register(previous=old)
        self.assertEqual(new.stable_id, old.stable_id)
        self.assertNotEqual(new.revision, old.revision)
        self.assertEqual('stale', self.client.resolve_asset(old))
        self.assertEqual(new.to_dict(), json.loads(self.client.read_asset(old))['asset'])
        with self.assertRaisesRegex(api.StorageError, 'stale'):
            self.register(previous=old)
        with self.assertRaisesRegex(api.StorageError, 'stale'):
            self.client.verify_integrity(old)
        self.source.unlink()
        self.assertEqual(old.to_dict(), json.loads(self.client.read_asset(old))['asset'])

    def test_identical_stamp_corruption(self):
        pin = self.register()
        st = self.source.stat()
        self.source.write_bytes(b'X' * st.st_size)
        os.utime(self.source, ns=(st.st_atime_ns, st.st_mtime_ns))
        with self.assertRaisesRegex(api.StorageError, 'integrity mismatch|changed'):
            self.client.verify_integrity(pin)
        with self.assertRaises(api.StorageError):
            self.client.request_archive(pin, 'backup')

    def test_duplicate_is_evidence_only(self):
        pin = self.register()
        shutil.copyfile(self.source, self.target)
        other = self.client.register_asset('backup', 'Shot.mov', role='safety')
        variant = self.client.register_asset('card', 'Shot.mov', role='variant')
        self.assertEqual(3, len({p.stable_id for p in (pin, other, variant)}))
        self.assertTrue(self.client.check_duplicate(pin, other))
        self.target.write_bytes(b'changed')
        with self.assertRaises(api.StorageError):
            self.client.check_duplicate(pin, other)
        new = self.client.register_asset('backup', 'Shot.mov', role='safety', previous=other)
        self.assertFalse(self.client.check_duplicate(pin, new))
        self.assertTrue(self.source.exists())
        self.assertTrue(self.target.exists())

    def test_relink_requires_same_bytes_and_preserves_pin(self):
        pin = self.register()
        self.target.write_bytes(b'substitution')
        with self.assertRaisesRegex(api.StorageError, 'integrity mismatch'):
            self.client.relink_asset(pin, 'backup', 'Shot.mov')
        shutil.copyfile(self.source, self.target)
        self.source.unlink()
        self.assertEqual('missing', self.client.resolve_asset(pin))
        self.assertEqual(pin, self.client.relink_asset(pin, 'backup', 'Shot.mov'))
        self.assertTrue(self.connect().verify_integrity(pin))
        self.assertEqual('relink_asset', self.client.get_operation_history(pin, limit=1)[0]['action'])

    def test_conflict_does_not_overwrite_other_role_or_record(self):
        pin = self.register()
        shutil.copyfile(self.source, self.target)
        other = self.client.register_asset('backup', 'Shot.mov', role='main')
        with self.assertRaisesRegex(api.StorageError, 'location conflict'):
            self.client.relink_asset(pin, 'backup', 'Shot.mov')
        self.assertTrue(self.client.verify_integrity(other))
        self.assertEqual(1, len(self.client.get_operation_history(pin)))

    def test_ambiguous_and_changed_drive(self):
        pin = self.register()
        with mock.patch.object(volumes, 'online', return_value={}):
            self.assertEqual('offline', self.client.resolve_asset(pin))
            with self.assertRaises(api.StorageError):
                self.client.request_archive(pin, 'backup')
        original = storage_files.Root.inspect
        def swapped(path, protected):
            return replace(original(path, protected), volume='other')
        with mock.patch.object(storage_files.Root, 'inspect', side_effect=swapped):
            self.assertEqual('offline', self.client.resolve_asset(pin))
        self.assertEqual('available', self.client.resolve_asset(pin))

    def test_new_folder_at_same_name_is_not_the_source(self):
        pin = self.register()
        original = self.card.rename(self.base/'old')
        self.card.mkdir()
        shutil.copyfile(original/'Shot.mov', self.source)
        self.assertEqual('changed', self.client.resolve_asset(pin))

    def test_protected_tree_and_parent(self):
        pin = self.register()
        for root in (self.card, self.card/'restricted'):
            reader = self.connect(protected_roots=[root])
            self.assertEqual('protected', reader.resolve_asset(pin))
            with self.assertRaisesRegex(api.StorageError, 'protected'):
                reader.verify_integrity(pin)
            with self.assertRaisesRegex(api.StorageError, 'protected'):
                reader.request_archive(pin, 'backup')
        with self.assertRaises(api.StorageError):
            self.connect(protected_roots=None)

    def test_bad_paths_rejected_before_open(self):
        for name in ('', '.', '..', '../Shot.mov', 'nested/../Shot.mov', 'x//a', 'NUL.txt',
                     'LPT1', 'COM1.mov', 'aux ', 'file.', 'a:b', r'..\x', r'\\host\share\a',
                     'C:/file', '/etc/passwd', 'x\0a', 'a/./b', 'file:stream', 'pipe|x'):
            with self.subTest(name=name), self.assertRaisesRegex(api.StorageError, 'invalid path'):
                self.client.register_asset('card', name, role='test')

    def test_links_rejected(self):
        alias = self.card/'alias.mov'
        try:
            os.link(self.source, alias)
        except OSError:
            self.skipTest('no hard link support')
        with self.assertRaisesRegex(api.StorageError, 'protected'):
            self.register()
        self.assertEqual(b'camera bytes', alias.read_bytes())

    def test_linked_parent_and_file(self):
        try:
            (self.card/'via').symlink_to(self.backup, target_is_directory=True)
            (self.card/'alias.mov').symlink_to(self.source)
        except OSError:
            self.skipTest('symlink privilege unavailable')
        self.target.write_bytes(b'protected')
        for name in ('via/Shot.mov', 'alias.mov'):
            with self.assertRaisesRegex(api.StorageError, 'protected'):
                self.client.register_asset('card', name, role='test')

    def test_revocation_and_denial(self):
        pin = self.register()
        self.enabled = False
        for method, args in [
                ('register_asset', ('card', 'Shot.mov')), ('resolve_asset', (pin,)),
                ('read_asset', (pin,)), ('get_storage_status', ('card',)),
                ('get_operation_history', (pin,)), ('request_storage', ('card', 4)),
                ('verify_integrity', (pin,)), ('check_duplicate', (pin, pin)),
                ('register_dependency', (pin, 'clip')), ('release_dependency', (pin, 'clip')),
                ('request_archive', (pin, 'backup')), ('request_restore', (pin, 'backup')),
                ('relink_asset', (pin, 'backup', 'Shot.mov'))]:
            with self.subTest(method=method), self.assertRaises(PermissionError):
                kwargs = {'role': 'main'} if method == 'register_asset' else {}
                getattr(self.client, method)(*args, **kwargs)
        for decision in [lambda *a: 1, lambda *a: 1/0]:
            with self.assertRaises(PermissionError):
                self.connect(authorize=decision).resolve_asset(pin)

    def test_dependency_hold_across_consumers_and_revisions(self):
        pin = self.register()
        editor = self.connect(client='editor')
        self.assertTrue(editor.register_dependency(pin, 'select01'))
        self.assertFalse(editor.register_dependency(pin, 'select01'))
        self.assertFalse(self.client.release_dependency(pin, 'select01'))
        variant = self.client.register_asset('card', 'Shot.mov', role='other')
        with self.assertRaisesRegex(api.StorageError, 'dependency'):
            self.client.request_archive(variant, 'backup')
        self.source.write_bytes(b'replacement recording')
        latest = self.register(previous=pin)
        with self.assertRaisesRegex(api.StorageError, 'dependency'):
            self.client.request_archive(latest, 'backup')
        self.assertTrue(editor.release_dependency(latest, 'select01'))
        self.assertEqual('review_required', self.client.request_archive(latest, 'backup')['status'])
        history = editor.get_operation_history(latest)
        self.assertEqual(['release_dependency','register_dependency'], [r['action'] for r in history])
        self.assertNotIn('Shot.mov', json.dumps(history))
        with self.assertRaises(api.StorageError):
            editor.get_operation_history(latest, limit=201)
        with self.assertRaises(PermissionError):
            editor.relink_asset(latest, 'card', 'Shot.mov')

    def test_capacity_and_reserve(self):
        pin = self.register()
        with mock.patch('storage_api.shutil.disk_usage',
                        return_value=SimpleNamespace(total=100, free=20)):
            self.assertEqual(20, self.client.get_storage_status('card')['free'])
            self.assertTrue(self.client.request_storage('card', 18, reserve=2)['fits'])
            self.assertFalse(self.client.request_storage('card', 18, reserve=3)['fits'])
            plan = self.client.request_archive(pin, 'backup', reserve=20)
            self.assertEqual('insufficient_space', plan['status'])
        for size in [-1, 1.2, True, '5']:
            with self.assertRaises(api.StorageError):
                self.client.request_storage('card', size)
        self.assertFalse(self.target.exists())

    def test_archive_restore_previews_never_write(self):
        pin = self.register()
        plan = self.client.request_archive(pin, 'backup')
        self.assertEqual('review_required', plan['status'])
        self.assertNotIn(str(self.base), json.dumps(plan))
        self.assertFalse(self.target.exists())
        shutil.copyfile(self.source, self.target)
        for operation in (self.client.request_archive, self.client.request_restore):
            with self.assertRaisesRegex(api.StorageError, 'destination exists'):
                operation(pin, 'backup')
        self.source.unlink()
        self.assertEqual('review_required', self.client.request_restore(pin, 'backup')['status'])
        self.assertFalse(self.source.exists())
        self.target.write_bytes(b'invalid')
        with self.assertRaisesRegex(api.StorageError, 'integrity mismatch'):
            self.client.request_restore(pin, 'backup')
        self.assertFalse(self.source.exists())
        self.assertEqual(1, len(self.client.get_operation_history(pin)))

    def test_rollback_on_receipt_failure(self):
        with mock.patch.object(self.client, '_receipt', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.register()
        self.source.write_bytes(b'new')
        pin = self.register()
        self.assertEqual(1, len(self.client.get_operation_history(pin)))

    def test_replaced_profile(self):
        pin = self.register()
        self.profile.rename(self.base/'previous')
        self.profile.mkdir()
        with self.assertRaisesRegex(api.StorageError, 'profile changed'):
            self.client.read_asset(pin)
        self.assertEqual([], list(self.profile.iterdir()))

    def test_no_catalog_in_managed_or_media_tree(self):
        for profile in (self.private, self.card, self.base):
            with self.subTest(profile=profile), self.assertRaisesRegex(api.StorageError, 'profile overlap'):
                api.StorageAPI(profile, client='test', authorize=lambda *a: True,
                               roots=self.roots, protected_roots=[self.private])
            self.assertFalse((profile/'storage-api-v1.sqlite3').exists())

    def test_windows_directory_attributes(self):
        info = SimpleNamespace(st_mode=0o040755, st_file_attributes=0x06)
        storage_files._safe(info, True, allow_hidden=True)
        with self.assertRaises(api.StorageError):
            storage_files._safe(info, True)
        for flags in (0x400, 0x1000, 0x40000, 0x400000):
            info.st_file_attributes = flags
            with self.assertRaises(api.StorageError):
                storage_files._safe(info, True, allow_hidden=True)

    def test_relink_between_hash_and_return_is_detected(self):
        pin = self.register()
        other = self.connect()
        shutil.copyfile(self.source, self.target)
        original = storage_files.Root.digest

        def race(folder, *args):
            result = original(folder, *args)
            if folder.path == self.card:
                other.relink_asset(pin, 'backup', 'Shot.mov')
            return result

        with mock.patch.object(storage_files.Root, 'digest', race):
            with self.assertRaisesRegex(api.StorageError, 'changed'):
                self.client.verify_integrity(pin)
        self.assertEqual('available', self.client.resolve_asset(pin))

    def test_revoked_mid_hash(self):
        pin = self.register()
        original = storage_files.Root.digest

        def revoke(folder, *args):
            result = original(folder, *args)
            self.enabled = False
            return result

        with mock.patch.object(storage_files.Root, 'digest', revoke):
            with self.assertRaises(PermissionError):
                self.client.request_archive(pin, 'backup')
        self.assertFalse(self.target.exists())

    def test_shared_reference_with_read_only_consumer(self):
        pin = self.register()
        reader = self.connect(client='review', authorize=lambda c, action, ref:
                              c == 'review' and action == 'resolve_asset' and ref == pin)
        self.assertEqual('available', reader.resolve_asset(pin))
        with self.assertRaises(PermissionError):
            reader.register_asset('card', 'Shot.mov', role='copy')
        with self.assertRaises(PermissionError):
            reader.get_operation_history(pin)
        self.source.write_bytes(b'revised recording')
        self.register(previous=pin)
        with self.assertRaises(PermissionError):
            reader.read_asset(pin)

    def test_location_not_authorized_by_profile_after_root_remap(self):
        pin = self.register()
        alternate = self.connect(roots={'card': self.backup})
        shutil.copyfile(self.source, self.target)
        self.assertEqual('changed', alternate.resolve_asset(pin))
        with self.assertRaises(api.StorageError):
            alternate.register_asset('card', 'Shot.mov', role='main', previous=pin)

    def test_missing_target_never_creates_subdirectories(self):
        sub = self.card/'frames'
        sub.mkdir()
        (sub/'a.exr').write_bytes(b'frame')
        pin = self.client.register_asset('card', 'frames/a.exr', role='frame')
        self.assertEqual('review_required', self.client.request_archive(pin, 'backup')['status'])
        self.assertFalse((self.backup/'frames').exists())

    def test_recheck_after_hash_on_mutation(self):
        pin = self.register()
        original = storage_files.Root.inspect_file
        calls = 0

        def touch(folder, name):
            nonlocal calls
            calls += 1
            if calls == 2:
                os.utime(self.source, (1000000000, 1000000000))
            return original(folder, name)

        with mock.patch.object(storage_files.Root, 'inspect_file', touch):
            with self.assertRaisesRegex(api.StorageError, 'changed'):
                self.client.verify_integrity(pin)
