import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import migration_execution as m
import migration_package as package


class Repair(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.src = self.base/'source'
        (self.src/'data').mkdir(parents=True)
        (self.src/'data'/'file.txt').write_bytes(b'lost')
        (self.src/'app.py').write_bytes(b'pass')
        (self.src/'requirements.txt').write_bytes(b'example==1.0')
        self.zip = package.build(package.preview(package.portability.local(self.src)),self.base)
        self.root = m.importer.restore(m.importer.preview(self.zip,self.base,'copy'))
        self.changed = self.root/'app.py'
        self.changed.write_bytes(b'edit')
        self.missing = self.root/'data'/'file.txt'
        self.missing.unlink()
        self.missing.parent.rmdir()
        (self.root/'extra.txt').write_bytes(b'unrelated')
        self.report = m.validation.validate(self.zip,self.root)
        self.plan = m.preview(self.report)
        self.names = ('app.py','data/file.txt')

    def original(self):
        self.assertEqual(self.changed.read_bytes(),b'edit')
        self.assertFalse(self.missing.exists())
        self.assertEqual((self.root/'extra.txt').read_bytes(),b'unrelated')
        self.assertEqual((self.src/'app.py').read_bytes(),b'pass')

    def test_roundtrip(self):
        result = m.execute(self.plan,self.names)
        self.assertEqual(result.report.integrity,'Review additions')
        self.assertEqual(result.report.matched,3)
        self.assertEqual(self.missing.read_bytes(),b'lost')
        self.assertEqual(self.changed.read_bytes(),b'pass')
        self.assertEqual((result.receipt.parent/'before'/'app.py').read_bytes(),b'edit')
        self.assertEqual(len(json.loads(result.receipt.read_bytes())['changes']),2)
        undo = m.rollback_preview(m.validation.validate(self.zip,self.root),result.receipt)
        undone = m.execute(undo,self.names)
        self.assertTrue(undone.reversed)
        self.assertEqual(undone.report.integrity,'Files differ')
        self.original()
        with self.assertRaises(ValueError):
            m.rollback_preview(undone.report,result.receipt)

    def test_selection_and_no_unapproved_changes(self):
        for names in ((),('extra.txt',),('app.py','bad')):
            with self.assertRaises(ValueError):
                m.execute(self.plan,names)
        result = m.execute(self.plan,['data/file.txt'])
        self.assertEqual(result.count,1)
        self.assertEqual(self.changed.read_bytes(),b'edit')
        self.assertEqual(result.report.matched,2)

    def test_stale_preview(self):
        self.changed.write_bytes(b'late')
        with self.assertRaises(ValueError):
            m.execute(self.plan,self.names)
        self.assertEqual(self.changed.read_bytes(),b'late')
        self.assertFalse(self.missing.exists())

    def test_package_changed(self):
        self.zip.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            m.execute(self.plan,self.names)
        self.original()

    def test_cancel_mid_batch(self):
        stop = Event()

        def progress(msg):
            if msg.startswith('Applying approved files') and '2 of' in msg:
                stop.set()
        with self.assertRaises(Cancelled):
            m.execute(self.plan,self.names,progress,stop)
        self.original()
        self.assertFalse(list(self.base.glob(m.PREFIX+'*/completed-*')))

    def test_backup_failure_and_low_space(self):
        with patch.object(m.shutil,'disk_usage',return_value=SimpleNamespace(free=0)):
            with self.assertRaises(ValueError):
                m.execute(self.plan,self.names)
        with patch.object(m,'copy_checked',side_effect=OSError):
            with self.assertRaises(OSError):
                m.execute(self.plan,self.names)
        self.original()

    def test_validation_failure_reverses_all(self):
        with patch.object(m.validation,'validate',side_effect=ValueError):
            with self.assertRaises(ValueError):
                m.execute(self.plan,self.names)
        self.original()
        self.assertFalse(self.missing.parent.exists())

    def test_intervening_creation(self):
        def progress(msg):
            if msg.startswith('Applying approved files') and '2 of' in msg:
                self.missing.parent.mkdir()
                self.missing.write_bytes(b'new')
        with self.assertRaises(ValueError):
            m.execute(self.plan,self.names,progress)
        self.assertEqual(self.missing.read_bytes(),b'new')
        self.assertEqual(self.changed.read_bytes(),b'edit')

    def test_concurrent_edit_preserved_on_reverse(self):
        def progress(msg):
            if msg.startswith('Revalidating'):
                self.changed.write_bytes(b'newer')
        with self.assertRaisesRegex(ValueError,'manual review'):
            m.execute(self.plan,self.names,progress)
        self.assertEqual(self.changed.read_bytes(),b'newer')
        before = next(self.base.glob(m.PREFIX+'*/before/app.py'))
        self.assertEqual(before.read_bytes(),b'edit')
        self.assertFalse(self.missing.exists())

    def test_rollback_checks_receipt_and_backup(self):
        result = m.execute(self.plan,self.names)
        saved = result.receipt.parent/'before'/'app.py'
        saved.write_bytes(b'tampered')
        with self.assertRaises(ValueError):
            m.rollback_preview(result.report,result.receipt)
        saved.write_bytes(b'edit')
        result.receipt.write_bytes(b'{}')
        with self.assertRaises(ValueError):
            m.rollback_preview(result.report,result.receipt)
        self.assertEqual(self.changed.read_bytes(),b'pass')

    def test_rollback_blocks_new_edits(self):
        result = m.execute(self.plan,self.names)
        undo = m.rollback_preview(result.report,result.receipt)
        self.changed.write_bytes(b'later')
        with self.assertRaises(ValueError):
            m.execute(undo,self.names)
        self.assertEqual(self.changed.read_bytes(),b'later')

    def test_linked_parent_after_preview(self):
        try:
            self.missing.parent.symlink_to(self.src/'data',target_is_directory=True)
        except OSError:
            self.skipTest('links unavailable')
        with self.assertRaises(ValueError):
            m.execute(self.plan,self.names)
        self.assertEqual(self.changed.read_bytes(),b'edit')
        self.assertEqual((self.src/'data'/'file.txt').read_bytes(),b'lost')

    def test_rollback_in_two_batches(self):
        result = m.execute(self.plan,self.names)
        undo = m.rollback_preview(result.report,result.receipt)
        first = m.execute(undo,['app.py'])
        remaining = m.rollback_preview(first.report,result.receipt)
        self.assertEqual([item.name for item in remaining.changes],['data/file.txt'])
        m.execute(remaining,['data/file.txt'])
        self.original()

    def test_no_overwrite_race_after_claim(self):
        move = m.move

        def race(source,dest,name):
            if dest==self.root and name=='app.py' and source.name=='incoming':
                self.changed.write_bytes(b'new')
            move(source,dest,name)

        with patch.object(m,'move',side_effect=race):
            with self.assertRaisesRegex(ValueError,'manual review'):
                m.execute(self.plan,self.names)
        self.assertEqual(self.changed.read_bytes(),b'new')
        self.assertEqual(next(self.base.glob(m.PREFIX+'*/held/app.py')).read_bytes(),b'edit')
