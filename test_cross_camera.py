"""Synthetic camera clocks, watched folders and scoped copy approvals."""
from dataclasses import replace
import unittest

import camera_import as camera
import cross_camera as cross
import ingest
import media_batch
from operations import ScanControl
import production_templates
import receipts
import sorter
import test_incoming_shoots as fixture


class CrossCamera(unittest.TestCase):
    def setUp(self):
        self.sample = s = fixture.Incoming()
        s.setUp()
        self.addCleanup(s.doCleanups)
        self.ref = s.group
        self.other = next(g for g in s.groups if g.camera.startswith('DJI'))
        self.f = s.f

    def clip(self,stamp,duration=0,**kwargs):
        return replace(self.other,clips=(replace(self.other.clips[0],stamp=stamp,duration=duration),),**kwargs)

    def test_only_nearby_same_event(self):
        matches = cross.matches(self.ref,self.sample.groups)
        self.assertEqual([m.group for m in matches],[self.other])
        self.assertEqual(matches[0].nearest,60)
        self.assertEqual(matches[0].overlap,0)
        self.assertEqual(matches[0].clock,'UTC')
        self.assertFalse(cross.matches(self.ref,[self.clip('2026-12-12 10:35:00-08:00')]))
        self.assertFalse(cross.matches(self.ref,[replace(self.other,camera='Unknown camera')]))
        self.assertFalse(cross.matches(self.ref,[replace(self.other,camera=self.ref.camera)]))
        with self.assertRaises(ValueError): cross.bundle(self.ref,[self.other,self.other])

    def test_timezones_and_overlap_without_double_count(self):
        peer = self.clip('2026-12-12 18:19:55+00:00',10)
        self.assertEqual(cross.matches(self.ref,[peer])[0].overlap,1)
        self.assertFalse(cross.matches(self.ref,[self.clip('2026-12-12 10:20:00+00:00',8)]))
        self.assertEqual(cross.matches(self.ref,[self.clip('2026-12-12 10:20:30')])[0].clock,'Local · verify')
        self.assertEqual(cross.evidence([(0,10),(5,20)],[(2,15),(3,14)])[0],13)

    def test_conflicting_events_and_unlabeled_folders(self):
        clip = self.other.clips[0]
        other = replace(self.other,clips=(replace(clip,path=self.f.card/'Wedding'/'a.mov'),))
        self.assertFalse(cross.matches(self.ref,[other]))
        root = self.f.card
        other = replace(self.other,clips=(replace(clip,path=root/'a.mov'),))
        self.assertFalse(cross.matches(self.ref,[other]))
        overlap = replace(other,clips=(replace(other.clips[0],stamp=self.ref.clips[0].stamp),))
        self.assertFalse(cross.matches(self.ref,[overlap])[0].common_name)

    def prepare(self,bundle,parents):
        sources = tuple(camera.Source(g.root,g.uid,g.camera,2*i) for i,g in enumerate(bundle.groups))
        targets = [ingest.jobs.folder(p) for p in parents]+[None]*(3-len(parents))
        recipe = ingest.flow.Recipe('Combined','Convention',False,0)
        return ingest.prepare(self.f.root,sources,bundle.title,production_templates.PRESETS[4],recipe,
                              targets,str,ScanControl(),suggestion=bundle)[0]

    def test_shared_folder_routes_companions_and_undo(self):
        self.other.clips[0].path.with_suffix('.srt').write_text('captions')
        bundle = cross.bundle(self.ref,[self.other])
        plan = self.prepare(bundle,self.f.parents)
        self.assertEqual(len(plan.ingest.copies),8)
        for item in plan.ingest.copies:
            self.assertIn(self.other.camera if item.src.stem=='B' else self.ref.camera,item.dst.parts)
        self.assertTrue(any('102102' in s for s in plan.ingest.timeline))
        self.assertFalse(any(self.f.parents[0].iterdir()))
        ingest.flow.run(self.f.root,plan,str,ScanControl())
        self.assertEqual(len(self.sample.find()),2)
        self.assertEqual(receipts.undo(self.f.root,receipts.history(self.f.root)[0]['batch'],sorter.restore_entry)[1],0)
        self.assertTrue(all(f.src.exists() and not f.dst.exists() for f in plan.ingest.copies))

    def test_separate_watches_and_revalidation(self):
        root = self.f.parents[0]/'LA COMIC CON'
        root.mkdir()
        path = root/'phone.mov'
        path.write_bytes(fixture.movie('10:20:40','iPhone 15'))
        job = media_batch.add_watch(self.f.root,root)
        self.sample.case.execute(job,managed=True)
        matches = cross.matches(self.ref,self.sample.find())
        self.assertEqual(len(matches),2)
        plan = self.prepare(cross.bundle(self.ref,[m.group for m in matches]),self.f.parents[1:])
        self.assertEqual(len(plan.ingest.copies),4)
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError): ingest.flow.run(self.f.root,plan,str,ScanControl())
        self.assertFalse(any(self.f.parents[1].iterdir()))
