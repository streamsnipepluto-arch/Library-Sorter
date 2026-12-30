"""Content matching across disposable cameras, receipts and archives."""
from dataclasses import replace
import os
import threading
import unittest

import duplicates
import media_identity as media
import receipts
import test_camera_import
import volumes


class Identity(unittest.TestCase):
    def setUp(self):
        self.f = f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.dest = f.parents[0]/'Reorganized'
        self.dest.mkdir()
        self.copy = self.dest/'new name.jpg'
        self.copy.write_bytes(f.jpg)

    def index(self,stop=None):
        return media.index(self.f.root,self.dest,volumes.key(self.dest),str,stop)

    def compare(self,parents=None,sources=None):
        f = self.f
        return media.compare(f.root,sources or (f.source,),f.parents[:1] if parents is None else parents,str,None)[0]

    def test_reindex_moved_media_and_remount(self):
        self.index()
        self.assertEqual(self.compare()[0].status,'Verified')
        self.copy.rename(self.dest/'moved.jpg')
        self.assertEqual(self.compare()[0].status,'Unverified')
        self.index()
        drive = self.f.mounts.pop('studio')
        item, = self.compare()
        self.assertEqual(item.status,'Offline history')
        self.assertFalse(item.exclusion)
        new = drive.rename(self.f.root/'remounted')
        self.f.mounts['studio'] = new
        item, = self.compare((new,))
        self.assertTrue(item.exclusion)
        self.assertIn('moved.jpg',str(item.details))

    def test_import_receipt_across_cards_and_undo(self):
        f = self.f
        f.run_plan(f.plan())
        other = f.root/'another'
        f.mounts['other'] = other
        camera = other/'DCIM'
        camera.mkdir(parents=True)
        (camera/'renamed.jpg').write_bytes(f.jpg)
        sources = (replace(f.source,path=camera,uid='other'),)
        item, = self.compare(f.parents,sources)
        self.assertEqual(len(item.exclusion.witnesses),2)
        self.assertEqual(item.digest,media.fs.digest(f.photo).hex())
        receipts.undo(f.root,receipts.history(f.root)[0]['batch'],media.fs.restore_entry)
        self.assertEqual(self.compare(f.parents,sources)[0].status,'New')

    def test_missing_backup_and_companions_never_skip(self):
        self.index()
        self.assertIsNone(self.compare(self.f.parents)[0].exclusion)
        (self.f.folder/'IMG_01.xmp').write_bytes(b'sidecar')
        self.assertTrue(all(x.exclusion is None for x in self.compare()))

    def test_same_stamp_replacement_and_execution_guard(self):
        self.index()
        f = self.f
        (f.folder/'unique.jpg').write_bytes(f.jpg+b'new')
        items = self.compare()
        choice, = [x.exclusion for x in items if x.exclusion]
        plan = f.plan(parents=f.parents[:1],exclusions=(choice,))
        self.assertEqual([x.src.name for x in plan.copies],['unique.jpg'])
        self.assertIn('Skipped by choice',plan.review())
        before = self.copy.stat()
        self.copy.write_bytes(b'x'*len(f.jpg))
        os.utime(self.copy,ns=(before.st_atime_ns,before.st_mtime_ns))
        self.assertFalse(any(x.exclusion for x in self.compare()))
        with self.assertRaises(ValueError): f.run_plan(plan)
        self.assertFalse(plan.copies[0].dst.exists())

    def test_group_changed_after_choice(self):
        self.index()
        choice = self.compare()[0].exclusion
        (self.f.folder/'IMG_01.mov').write_bytes(b'video')
        with self.assertRaisesRegex(ValueError,'Companion'):
            self.f.plan(parents=self.f.parents[:1],exclusions=(choice,))

    def test_repeated_input_preserves_variants(self):
        f = self.f
        (f.folder/'reverse.jpg').write_bytes(f.jpg)
        (f.folder/'different.jpg').write_bytes(b'x'*len(f.jpg))
        items = self.compare()
        self.assertEqual(sum(x.status=='Incoming repeat' for x in items),2)
        self.assertEqual(len({x.digest for x in items}),2)
        self.assertFalse(any(x.exclusion for x in items))

    def test_cancel_preserves_index(self):
        self.index()
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): self.index(stop)
        self.assertTrue(self.compare()[0].exclusion)

    def test_verified_skip_does_not_write_a_receipt_for_skipped_file(self):
        f = self.f
        self.index()
        choice = self.compare()[0].exclusion
        (f.folder/'unique.jpg').write_bytes(f.jpg+b'new')
        plan = f.plan(parents=f.parents[:1],exclusions=(choice,))
        f.run_plan(plan)
        self.assertEqual(plan.copies[0].dst.read_bytes(),f.jpg+b'new')
        self.assertTrue(self.copy.exists())
        self.assertEqual(f.photo.read_bytes(),f.jpg)
        self.assertFalse(any(k[1].endswith('IMG_01.JPG') for k in media.camera.history(f.root)[1]))

    def test_duplicate_cache_is_a_hint_only(self):
        import sqlite3
        from contextlib import closing
        f = self.f
        with closing(sqlite3.connect(f.root/media.universal_duplicates.CACHE)) as db,db:
            db.execute('CREATE TABLE hashes(uid,rel,sig,digest,run,cached,PRIMARY KEY(uid,rel))')
            db.execute('INSERT INTO hashes VALUES(?,?,?,?,?,?)',(*volumes.key(self.copy),'',
                       media.fs.digest(f.photo).hex(),'test',0))
        self.assertTrue(self.compare()[0].exclusion)
        self.copy.write_bytes(b'changed')
        self.assertIsNone(self.compare()[0].exclusion)
