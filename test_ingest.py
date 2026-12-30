"""Ingest desk tests with disposable cards and separate simulated drives."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import ingest
from operations import ScanControl
import test_camera_import


class Ingest(unittest.TestCase):
    def setUp(self):
        self.f = f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.targets = [ingest.jobs.folder(p) for p in f.parents]+[None]
        self.recipe = ingest.flow.Recipe('Photo','Standard',False,0)

    def prepare(self):
        f = self.f
        return ingest.prepare(f.root,(f.source,),'Shoot',f.req.template,self.recipe,self.targets,str,ScanControl())

    def test_only_missing_backup_needs_bytes(self):
        f = self.f
        f.run_plan(f.plan(parents=f.parents[:1]))
        plan,rows = self.prepare()
        self.assertEqual([(r.count,r.existing,r.needed) for r in rows],[(0,1,0),(1,0,len(f.jpg))])
        meter = ingest.Meter(plan)
        ingest.flow.run(f.root,plan,str,ScanControl(),on_verified=meter.verified)
        self.assertEqual(meter.done,(1,len(f.jpg)))
        self.assertEqual(ingest.recent(f.root)[0][1:4],('Shoot','Photo','Complete'))
        self.assertEqual(sum(r.needed for r in self.prepare()[1]),0)

    def test_disconnected_or_same_volume(self):
        backup = self.targets[1]
        self.targets[1] = self.targets[0]
        with self.assertRaisesRegex(ValueError,'separate'): self.prepare()
        self.targets[1] = backup
        self.f.mounts.pop('card')
        with self.assertRaisesRegex(ValueError,'disconnected'): self.prepare()

    def test_replaced_destination(self):
        parent = self.f.parents[0]
        parent.rename(self.f.root/'old')
        parent.mkdir()
        with self.assertRaisesRegex(ValueError,'changed'): self.prepare()

    def test_space_reserve(self):
        plan,_ = self.prepare()
        with patch.object(ingest.shutil,'disk_usage',return_value=SimpleNamespace(free=1024**3)):
            with self.assertRaisesRegex(ValueError,'1 GiB'): ingest.readiness(plan)

    def test_failure_not_counted(self):
        f = self.f
        plan,_ = self.prepare()
        meter = ingest.Meter(plan)
        with patch.object(ingest.camera.fs,'transfer',return_value='Conflict'):
            with self.assertRaises(ValueError):
                ingest.flow.run(f.root,plan,str,ScanControl(),on_verified=meter.verified)
        self.assertEqual(meter.done,(0,0))
        (f.root/'workflow-broken.json').write_text('{')
        self.assertEqual(ingest.recent(f.root)[0][3],'Failed')
