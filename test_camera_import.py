"""Disposable mounted-card, project and backup volumes."""
from dataclasses import replace
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

import camera_import as camera
import production_templates as layouts
import receipts
import sorter as fs
from test_media_metadata import segment
import volumes


class Camera(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.mounts = {key:self.root/key for key in ('card','studio','archive')}
        for path in self.mounts.values(): path.mkdir()
        def key(path):
            for uid,root in self.mounts.items():
                if path.is_relative_to(root): return uid,str(path.relative_to(root))
            raise ValueError('Volume unavailable')
        for ctx in (patch.object(volumes,'online',lambda:self.mounts),patch.object(volumes,'key',key),
                    patch.object(fs,'rename_new',os.rename)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.card = self.mounts['card']/'DCIM'
        self.folder = self.card/'100CANON'
        self.folder.mkdir(parents=True)
        self.photo = self.folder/'IMG_01.JPG'
        self.jpg = b'\xff\xd8'+segment({271:'Canon',0x9003:'2026:12:27 23:59:59'})+b'\xff\xd9'
        self.photo.write_bytes(self.jpg)
        self.source = camera.Source(self.card,'card','R50',2)
        self.parents = (self.mounts['studio'],self.mounts['archive'])
        self.req = camera.Request((self.source,),self.parents,'Shoot',layouts.DEFAULT)

    def plan(self,**changes):
        return camera.prepare(self.root,replace(self.req,**changes),str)

    def run_plan(self,plan):
        return camera.execute(self.root,plan,str)

    def test_detection_sync_copy_retry_and_undo(self):
        self.assertEqual([s.path for s in camera.detect()],[self.card])
        plan = self.plan()
        self.assertEqual(len(plan.copies),2)
        self.assertIn('2026-12-28',plan.review())
        self.assertEqual(plan.copies[0].dst.name,'R50_000001_IMG_01.JPG')
        self.assertFalse(plan.copies[0].dst.exists())
        self.run_plan(plan)
        for f in plan.copies: self.assertEqual(f.dst.read_bytes(),self.jpg)
        with self.assertRaises(ValueError): self.plan(sources=(replace(self.source,label='New label'),))
        again = self.plan()
        self.assertEqual((len(again.matches),len(again.copies)),(2,0))
        self.assertEqual(receipts.undo(self.root,receipts.history(self.root)[0]['batch'],fs.restore_entry)[1],0)
        self.assertEqual(self.photo.read_bytes(),self.jpg)
        self.assertEqual(len(self.plan().copies),2)

    def test_incremental_and_late_backup(self):
        self.run_plan(self.plan(parents=self.parents[:1]))
        (self.folder/'clip.mov').write_bytes(b'clip')
        later = self.plan()
        self.assertEqual(len(later.matches),1)
        self.assertEqual(len(later.copies),3)
        self.run_plan(later)
        self.assertEqual(len(self.plan().matches),4)
        later.copies[0].dst.write_bytes(b'edited copy')
        with self.assertRaises(ValueError): self.plan()

    def test_protection_and_changed_sources(self):
        with self.assertRaises(ValueError): self.plan(parents=self.parents[:1]*2)
        with self.assertRaises(ValueError): self.plan(parents=(self.mounts['card'],))
        with self.assertRaises(ValueError): self.plan(sources=(self.source,self.source))
        with self.assertRaises(ValueError): self.plan(sources=(replace(self.source,label='../escape'),))
        plan = self.plan()
        self.photo.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.run_plan(plan)
        self.assertFalse((self.parents[0]/'Shoot').exists())
        (self.parents[0]/'Shoot').mkdir()
        with self.assertRaises(ValueError): self.plan()
        del self.mounts['card']
        with self.assertRaises(ValueError): self.run_plan(plan)

    def test_multiple_sources_and_pairs(self):
        self.photo.with_suffix('.CR3').write_bytes(b'raw')
        self.photo.with_suffix('.xmp').write_bytes(b'settings')
        other = self.card/'DJI'
        other.mkdir()
        (other/self.photo.name).write_bytes(self.jpg)
        (other/'unused.txt').write_text('skip')
        a = replace(self.source,path=self.folder)
        b = camera.Source(other,'card','Pocket',-10)
        plan = self.plan(sources=(a,b),template=layouts.PRESETS[-1])
        self.assertEqual(len(plan.copies),8)
        self.assertEqual(len(plan.notes),1)
        self.assertIn('Pocket',plan.timeline[0])
        self.assertIn('R50',plan.timeline[1])
        self.run_plan(plan)
        self.assertEqual({f.dst.name for f in plan.copies if f.src.parent==self.folder},
                         {'IMG_01.JPG','IMG_01.CR3','IMG_01.xmp'})
