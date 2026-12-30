"""Disposable cards, real camera receipts and simulated physical topology."""
from dataclasses import replace
import os
import threading
import unittest
from unittest.mock import patch

import card_readiness as cr
import duplicates
import receipts
import test_camera_import


class Readiness(unittest.TestCase):
    def setUp(self):
        self.f = f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.numbers = dict(card=0,studio=1,archive=2)
        ctx = patch.object(cr,'disks',side_effect=lambda mounts:dict(self.numbers))
        self.mapping = ctx.start()
        self.addCleanup(ctx.stop)
        self.plan = f.plan()

    def audit(self,stop=None):
        return cr.audit(self.f.root,(self.f.source,),str,stop)

    def test_two_disks_then_undo(self):
        f = self.f
        f.run_plan(self.plan)
        r = self.audit()
        self.assertTrue(r.covered)
        self.assertTrue((f.root/r.filename).is_file())
        self.assertEqual(r.findings[0].digest,cr.fs.digest(f.photo).hex())
        receipts.undo(f.root,receipts.history(f.root)[0]['batch'],cr.fs.restore_entry)
        self.assertFalse(self.audit().covered)
        self.assertEqual(f.photo.read_bytes(),f.jpg)

    def test_same_disk_card_disk_and_unknown(self):
        self.f.run_plan(self.plan)
        for number in (0,1,None):
            self.numbers['archive'] = number
            self.assertFalse(self.audit().covered)
        self.numbers.update(archive=2,card=None)
        self.assertFalse(self.audit().covered)

    def test_unrecorded_and_offline(self):
        self.assertFalse(self.audit().covered)
        self.f.run_plan(self.plan)
        self.f.mounts.pop('archive')
        item = self.audit().findings[0]
        self.assertEqual(item.status,'One disk only')
        self.assertIn('Offline',str(item.evidence))

    def test_outside_and_unpaired(self):
        self.f.run_plan(self.plan)
        (self.f.card.parent/'PRIVATE').mkdir()
        (self.f.card.parent/'PRIVATE'/'clip.mts').write_bytes(b'clip')
        (self.f.folder/'missing.xmp').write_bytes(b'note')
        report = self.audit()
        self.assertFalse(report.covered)
        self.assertEqual(sum(f.status=='No camera receipt' for f in report.findings),2)

    def test_empty_and_protected(self):
        self.f.photo.unlink()
        self.assertFalse(self.audit().covered)
        self.f.photo.write_bytes(self.f.jpg)
        with patch.object(cr.fs,'stamp',side_effect=ValueError('protected')):
            self.assertEqual(self.audit().findings[0].status,'Cannot inventory')

    def test_same_stamp_content_mismatch(self):
        self.f.run_plan(self.plan)
        path = self.plan.copies[0].dst
        original = path.stat()
        path.write_bytes(b'X'*len(self.f.jpg))
        os.utime(path,ns=(original.st_atime_ns,original.st_mtime_ns))
        self.assertIn('Content mismatch',str(self.audit().findings[0].evidence))
        self.f.photo.write_bytes(b'X'*len(self.f.jpg))
        self.assertFalse(self.audit().covered)

    def test_new_file_during_hash(self):
        self.f.run_plan(self.plan)
        digest = cr.fs.digest
        def changed(*args):
            (self.f.folder/'new.jpg').write_bytes(b'new')
            return digest(*args)
        with patch.object(cr.fs,'digest',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'contents changed'): self.audit()
        self.assertFalse(list(self.f.root.glob('card-check-*')))

    def test_remap(self):
        self.f.run_plan(self.plan)
        self.mapping.side_effect = [self.numbers,dict(self.numbers,archive=1)]
        with self.assertRaisesRegex(ValueError,'mapping changed'): self.audit()

    def test_stop_and_wrong_scope(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): self.audit(stop)
        for sources in ((),(replace(self.f.source,path=self.f.folder),)):
            with self.assertRaises(ValueError): cr.audit(self.f.root,sources,str,None)
        self.assertFalse(list(self.f.root.glob('card-check-*')))
