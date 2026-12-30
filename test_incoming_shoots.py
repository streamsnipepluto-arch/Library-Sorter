"""Disposable watched imports, capture metadata, scoped review and receipt checks."""
import unittest
from unittest.mock import patch

import camera_import as camera
import incoming_shoots as incoming
import ingest
import media_batch
import production_templates
import test_media_batch
from test_media_metadata import box,apple
from operations import ScanControl


def movie(time,model):
    return box(b'moov',apple(dict(model=model,creationdate='2026-12-12T'+time+'-0800')))


class Incoming(unittest.TestCase):
    def setUp(self):
        self.case = case = test_media_batch.Batch()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.f = f = case.f
        case.a.unlink()
        case.b.unlink()
        self.event = f.card/'LA COMIC CON'
        self.event.mkdir()
        self.a = self.event/'001.mov'
        self.a.write_bytes(movie('10:20:00','Canon EOS R50'))
        (self.event/'002.mov').write_bytes(movie('10:45:00','Canon EOS R50'))
        (self.event/'003.mov').write_bytes(movie('13:45:00','Canon EOS R50'))
        (self.event/'B.mov').write_bytes(movie('10:21:00','DJI Pocket 3'))
        (self.event/'C.mov').write_bytes(b'unknown')
        self.watch = media_batch.add_watch(f.root,f.card)
        self.result = case.execute(self.watch,managed=True)
        self.groups = self.find()
        self.group = next(g for g in self.groups if len(g.clips)==2)

    def find(self,all_clips=False):
        return incoming.discover(self.f.root,str,None,all_clips)[0]

    def plan(self):
        f = self.f
        source = camera.Source(f.card,'card',self.group.camera)
        recipe = ingest.flow.Recipe('Incoming shoot','Convention',False,0)
        return ingest.prepare(f.root,(source,),self.group.title,production_templates.PRESETS[4],
                              recipe,[ingest.jobs.folder(p) for p in f.parents]+[None],
                              str,ScanControl(),suggestion=self.group)[0]

    def test_camera_day_gap_and_cache(self):
        self.assertEqual(len(self.groups),4)
        self.assertEqual(self.group.title,'LA COMIC CON 1020')
        self.assertEqual(self.group.layout,'Convention')
        self.assertEqual(self.group.camera,'Canon EOS R50')
        self.assertEqual(self.group.window,'2026-12-12  10:20 – 10:45')
        self.assertEqual(self.groups[-1].window,'Undated · review')
        with patch.object(incoming.media_metadata,'extract',side_effect=AssertionError):
            self.assertEqual(self.case.execute(self.result,managed=True)['state'],'complete')
        self.f.mounts.pop('card')
        self.assertEqual(incoming.discover(self.f.root,str,None),([],1))

    def test_scoped_companions_and_receipts(self):
        sub = self.a.with_suffix('.srt')
        sub.write_text('captions')
        plan = self.plan()
        self.assertEqual({f.src for f in plan.ingest.copies},{self.a,sub,self.event/'002.mov'})
        self.assertFalse(any(self.f.parents[0].iterdir()))
        ingest.flow.run(self.f.root,plan,str,ScanControl())
        self.assertTrue(all(f.src.read_bytes()==f.dst.read_bytes() for f in plan.ingest.copies))
        self.assertEqual(sum(len(g.clips) for g in self.find()),3)
        self.assertIn('LA COMIC CON 1345',{g.title for g in self.find()})
        self.assertEqual(sum(c.recorded for g in self.find(True) for c in g.clips),2)
        self.assertEqual(len(self.plan().ingest.copies),0)

    def test_change_after_preview(self):
        plan = self.plan()
        self.a.write_bytes(b'different file')
        with self.assertRaises(ValueError): ingest.flow.run(self.f.root,plan,str,ScanControl())
        self.assertFalse(any(self.f.parents[0].iterdir()))

    def test_watch_removed_or_protected(self):
        marker = self.event/'project.blend'
        marker.touch()
        with self.assertRaises(ValueError): self.plan()
        marker.unlink()
        media_batch.change_watch(self.f.root,self.result,'remove')
        with self.assertRaises(ValueError): self.plan()

    def test_destination_watch_conflict(self):
        conflict = self.f.parents[0]/'Event - LA COMIC CON 1020'
        conflict.mkdir()
        media_batch.add_watch(self.f.root,conflict)
        with self.assertRaisesRegex(ValueError,'outside all watched'): self.plan()
