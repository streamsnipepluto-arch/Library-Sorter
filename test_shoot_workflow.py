"""Temporary camera, primary, backup and proxy fixtures."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import camera_import as camera
from duplicates import Cancelled
from operations import ScanControl
import production_templates as layouts
import receipts
import shoot_workflow as flow
import sorter as fs
import test_camera_import
from test_audio_review import make_clip
import volumes


class Workflow(unittest.TestCase):
    def setUp(self):
        fixture = test_camera_import.Camera()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f = fixture
        self.recipe = flow.Recipe('My photography','Standard',True,0)

    def prepare(self):
        return flow.prepare(self.f.root,self.f.req,self.recipe,None,str)

    def execute(self,plan):
        return flow.run(self.f.root,plan,str,ScanControl())

    def test_reusable_recipe(self):
        flow.change(self.f.root,self.recipe)
        self.assertIn(self.recipe,flow.load(self.f.root))
        with self.assertRaises(ValueError): flow.change(self.f.root,self.recipe)
        with self.assertRaises(ValueError): flow.change(self.f.root,flow.PRESETS[0],True)
        flow.change(self.f.root,self.recipe,True)
        self.assertEqual(flow.load(self.f.root),flow.PRESETS)
        with self.assertRaises(ValueError): flow.Recipe('bad','Standard',True,360)

    def test_two_copies_sidecar_retry_and_undo(self):
        self.f.photo.with_suffix('.xmp').write_text('data')
        plan = self.prepare()
        self.assertEqual(len(plan.ingest.copies),4)
        self.assertIn('2026-12-28',plan.review())
        self.execute(plan)
        again = self.prepare()
        self.assertEqual(len(again.ingest.matches),4)
        self.assertIn('0 new copies',self.execute(again))
        history = receipts.history(self.f.root)
        self.assertEqual(len(history),1)
        self.assertEqual(receipts.undo(self.f.root,history[0]['batch'],fs.restore_entry)[1],0)
        self.assertEqual(self.f.photo.read_bytes(),self.f.jpg)

    def test_source_mutation_or_backup_loss_blocks_writes(self):
        plan = self.prepare()
        self.f.photo.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.execute(plan)
        plan = self.prepare()
        self.f.mounts.pop('archive')
        with self.assertRaises(ValueError): self.execute(plan)
        self.assertFalse(any(self.f.parents[0].iterdir()))

    def test_required_backup(self):
        from dataclasses import replace
        with self.assertRaises(ValueError):
            flow.prepare(self.f.root,replace(self.f.req,parents=self.f.parents[:1]),self.recipe,None,str)

    def test_stop_and_resume(self):
        plan = self.prepare()
        cancel = ScanControl()
        def progress(text):
            if text.startswith('Verifying copy 1'): cancel.set()
        with self.assertRaises(Cancelled): flow.run(self.f.root,plan,progress,cancel)
        self.assertEqual(json.loads(next(self.f.root.glob('workflow-*.json')).read_text())['state'],'Stopped')
        resumed = self.prepare()
        self.assertEqual(len(resumed.ingest.matches),1)
        self.execute(resumed)
        self.assertEqual(len(self.prepare().ingest.matches),2)

    def test_receipt_detects_identical_edits_with_preserved_stamps(self):
        plan = self.prepare()
        self.execute(plan)
        for path in [self.f.photo]+[f.dst for f in plan.ingest.copies]:
            stamp = path.stat()
            path.write_bytes(b'x'*stamp.st_size)
            os.utime(path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
        with self.assertRaises(ValueError): self.execute(self.prepare())

    def test_same_stamp_corruption_rejected(self):
        plan = self.prepare()
        self.execute(plan)
        target = plan.ingest.copies[0].dst
        stat = target.stat()
        target.write_bytes(b'x'*stat.st_size)
        os.utime(target,ns=(stat.st_atime_ns,stat.st_mtime_ns))
        with self.assertRaises(ValueError): self.execute(self.prepare())


class Video(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        card,studio,self.cache,self.db = [self.root/n for n in ('Input','Studio','ProxiesRoot','Reports')]
        for p in (card,studio,self.cache,self.db): p.mkdir()
        self.clip = card/'A.mov'
        make_clip(self.clip)
        src = camera.Source(card,volumes.key(card)[0],'Camera')
        self.request = camera.Request((src,),(studio,),'Convention',layouts.DEFAULT)
        self.recipe = flow.Recipe('Studio','Standard',False,960)

    def plan(self):
        return flow.prepare(self.db,self.request,self.recipe,self.cache,str)

    def test_proxy_failure_retry_and_reuse(self):
        plan = self.plan()
        self.assertEqual(len(plan.videos),1)
        with patch('queue_proxy.render',side_effect=ValueError('Encoder unavailable')):
            with self.assertRaises(ValueError): flow.run(self.db,plan,str,ScanControl())
        self.assertEqual(fs.digest(plan.videos[0]),fs.digest(self.clip))
        self.assertEqual(json.loads(next(self.db.glob('workflow-*.json')).read_text())['state'],'Failed')
        self.assertIn('0 new copies',flow.run(self.db,self.plan(),str,ScanControl()))
        with patch('queue_proxy.render',side_effect=AssertionError('Unexpected encoding')):
            self.assertIn('1 reused',flow.run(self.db,self.plan(),str,ScanControl()))
        self.assertEqual(len(receipts.history(self.db)),1)

    def test_no_cache_inside_card_or_swapped_folder(self):
        with self.assertRaises(ValueError):
            flow.prepare(self.db,self.request,self.recipe,self.clip.parent,str)
        plan = self.plan()
        self.cache.rename(self.root/'old')
        self.cache.mkdir()
        with self.assertRaises(ValueError): flow.run(self.db,plan,str,ScanControl())
        self.assertFalse(plan.videos[0].exists())
