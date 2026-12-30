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
