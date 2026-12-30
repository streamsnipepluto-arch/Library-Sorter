"""Signed camera correction, evidence gating and profile isolation."""
from dataclasses import replace
import unittest
from unittest.mock import patch

import camera_clock as clock
import cross_camera as cross
import test_cross_camera as fixture


class Calibration(unittest.TestCase):
    def setUp(self):
        s = fixture.CrossCamera()
        s.setUp()
        self.addCleanup(s.doCleanups)
        self.f = s.f
        self.a,self.b,self.root = s.ref,s.other,s.f.root
        self.second = replace(self.b.clips[0],stamp='2026-12-12 18:46:00+00:00',sig=(100,101,1,2))
        self.two = replace(self.b,clips=(*self.b.clips,self.second))

    def measure(self,group,*lags,score=.85):
        with patch.object(clock,'compare',side_effect=[dict(offset=v,score=score,overlap=10) for v in lags]):
            return clock.calibrate(self.a,group)

    def test_independent_and_conflicting(self):
        r = self.measure(self.two,-3000,-3200)
        self.assertEqual((r.seconds,r.confidence),(-57,'High'))
        self.assertIsNone(self.measure(self.two,-3000,5000).seconds)
        self.assertIsNone(self.measure(self.b,0,0,score=.41).seconds)
        self.assertEqual(self.measure(self.b,3000).confidence,'Medium')
        self.assertFalse((self.root/clock.FILE).exists())

    def test_profile_and_corrected_match(self):
        k = clock.key(self.a,self.b,True)
        clock.save(self.root,k,-300,None)
        profiles = clock.load(self.root)
        peer = replace(self.b,clips=(replace(self.b.clips[0],stamp='2026-12-12 18:25:00+00:00'),))
        self.assertFalse(cross.matches(self.a,[peer]))
        self.assertEqual(cross.matches(self.a,[peer],corrections=profiles)[0].nearest,0)
        self.assertFalse(cross.matches(self.a,[replace(peer,watch='new')],corrections=profiles))
        self.assertNotIn(clock.key(self.b,self.a,True),profiles)
        self.assertNotIn(clock.key(self.a,self.b,False),profiles)
        with self.assertRaises(ValueError): clock.save(self.root,k,40,None)
        clock.save(self.root,k,None,-300)
        self.assertFalse(clock.load(self.root))

    def test_changed_source(self):
        self.a.clips[0].path.write_bytes(b'changed')
        with self.assertRaises(ValueError): clock.item(self.a,self.a.clips[0])

    def test_trend_with_noise_and_bounds(self):
        for sign in (-1,1):
            samples = [(i*600,4+sign*.3*i+noise) for i,noise in enumerate((0,.02,-.01,.03,0))]
            model = clock.fit_drift(samples,True)
            self.assertAlmostEqual(model.rate*3600,sign*1.8,delta=.08)
            self.assertAlmostEqual(model.at(1200),4+sign*.6,delta=.04)
            self.assertEqual(model.at(-10000),model.at(0))
            self.assertEqual(model.at(5000),model.at(2400))
            self.assertIsNone(clock.fit_drift(samples[:4],True))

    def test_reject_reset_sparse_short_and_unstable(self):
        for values in ([0,0,0,2,2],[0,.3,5,.9,1.2],[0,1,2,3,4],[0,.01,.02,.03,.04]):
            self.assertIsNone(clock.fit_drift(list(zip(range(0,3000,600),values)),False))
        for times in ([0,200,400,600,800],[0,100,200,300,6000],[0,600,600,1200,1800]):
            self.assertIsNone(clock.fit_drift([(t,t*.0005) for t in times],True))

    def test_calibrate_and_match_after_drift(self):
        from datetime import datetime,timedelta
        def make(g,base,delay):
            clips = tuple(replace(g.clips[0],sig=(base,i,1,0),duration=20,
                         stamp=(datetime.fromisoformat('2026-01-01T00:00:00+00:00')+
                                timedelta(seconds=600*i+delay)).isoformat()) for i in range(5))
            return replace(g,clips=clips)
        a,b = make(self.a,1,0),make(self.b,2,260)
        def align(a,x,b,y,cancel):
            return dict(score=.91,overlap=18,offset=300*y.sig[1])
        with patch.object(clock,'compare',side_effect=align):
            result = clock.calibrate(a,b)
        self.assertIsNone(result.seconds)
        self.assertEqual(result.drift.count,5)
        self.assertFalse(cross.matches(a,[b]))
        match = cross.matches(a,[b],corrections={id(b):result.drift})[0]
        self.assertAlmostEqual(match.overlap,97)
        self.assertFalse((self.root/clock.FILE).exists())

    def test_drift_ingest_by_clip_and_companion(self):
        import camera_import,sorter
        from test_incoming_shoots import movie
        start = cross.spans(cross.times(self.b),True)[0][0]
        model = cross.Drift(start,start+2400,-60,-.0005,.01,5,True)
        clip = self.b.clips[0]
        path = clip.path.with_name('later.mov')
        path.write_bytes(movie('11:01:00',self.b.camera))
        path.with_suffix('.srt').write_text('original')
        peer = replace(self.b,clips=(clip,replace(clip,path=path,sig=sorter.stamp(path),
                                                stamp=clip.stamp.replace('10:21','11:01'))))
        bundle = cross.Bundle((self.a,peer),(0,model))
        sources = tuple(camera_import.Source(g.root,g.uid,g.camera) for g in bundle.groups)
        import production_templates,ingest
        from operations import ScanControl
        recipe = ingest.flow.Recipe('Combined','Convention',False,0)
        plan = ingest.prepare(self.root,sources,bundle.title,production_templates.PRESETS[4],recipe,
                              [ingest.jobs.folder(self.f.parents[0]),None,None],str,ScanControl(),suggestion=bundle)[0].ingest
        self.assertTrue(any('102000' in line and '-60.000' in line for line in plan.timeline))
        self.assertTrue(any('105958' in line and '-61.200' in line for line in plan.timeline))
        self.assertIn('Drift',plan.review())
        self.assertTrue(any(item.src.suffix=='.srt' for item in plan.copies))
        self.assertFalse(any(self.f.parents[0].iterdir()))
