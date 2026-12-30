"""Coverage, distinct cameras and calibrated placement without media access."""
from datetime import datetime,timedelta
from pathlib import Path
import unittest

from cross_camera import Bundle,Drift
from incoming_shoots import Clip,Suggestion
from shoot_alignment import align


def camera(name,values,zone='+00:00'):
    clips = []
    for i,(seconds,length) in enumerate(values):
        dt = datetime(1970,1,1)+timedelta(seconds=seconds)
        clips.append(Clip(Path(name)/f'{i}.mov',(1,i,1,0),dt.isoformat()+zone,'Capture',False,length))
    return Suggestion('w','vol',Path(name),(1,2),'Shoot',name,'Standard',tuple(clips))


class Alignment(unittest.TestCase):
    def test_distinct_angles_and_touching_edges(self):
        a = camera('A',[(0,10),(2,6),(10,5),(20,3)])
        b = camera('B',[(5,5),(10,5)])
        c = camera('C',[(7,4)])
        data = align(Bundle((a,b,c)))
        self.assertEqual([s.cameras for s in data.intervals],[(0,),(0,1),(0,1,2),(0,1),(),(0,)])
        self.assertEqual(data.duration('Overlap'),10000)
        self.assertEqual(data.duration('Gap'),5000)
        self.assertEqual(data.duration('Single'),8000)
        self.assertEqual(len(data.clips),7)

    def test_unknown_ends(self):
        a = camera('A',[(0,2),(5,0),(10,10)])
        b = camera('B',[(13,5)])
        data = align(Bundle((a,b)))
        self.assertEqual(data.duration('Gap'),3000)
        self.assertEqual(data.duration('Uncertain'),10000)
        self.assertEqual(data.duration('Overlap'),5000)
        other = align(Bundle((camera('A',[(1,0)]),camera('B',[(1,0)]))))
        self.assertFalse(other.intervals)
        self.assertEqual(len(other.clips),2)

    def test_clock_basis_and_midnight(self):
        a = camera('A',[(3600,10)],'+01:00')
        b = camera('B',[(2,10)])
        c = camera('C',[(3600,10)],'')
        data = align(Bundle((a,b),(0,-3)))
        self.assertEqual(data.clips[0].start,-1000)
        self.assertEqual(data.duration('Overlap'),9000)
        mixed = align(Bundle((a,b,c),(0,-2,0)))
        self.assertEqual(mixed.duration('Overlap'),10000)
        self.assertEqual(mixed.intervals[0].cameras,(0,1,2))
        self.assertIn('verify',mixed.basis)

    def test_drift_preserves_lengths(self):
        model = Drift(10,2010,-10,-.0005,.03,6,True)
        data = align(Bundle((camera('A',[(0,5),(1999,5)]),camera('B',[(10,5),(2010,5)])),(0,model)))
        self.assertEqual(data.duration('Overlap'),10000)
        self.assertEqual([c.adjustment for c in data.clips if c.track],[-10000,-11000])
        self.assertTrue(all(c.end-c.start==5000 for c in data.clips))
        with self.assertRaises(ValueError):
            align(Bundle((camera('A',[(0,5)],''),camera('B',[(10,5)])),(0,model)))

    def test_large_and_invalid_selection(self):
        a = camera('A',[(i,1) for i in range(5000)])
        b = camera('B',[(i+.25,.5) for i in range(5000)])
        data = align(Bundle((a,b)))
        self.assertEqual(data.duration('Overlap'),2500000)
        self.assertFalse(data.duration('Gap'))
        with self.assertRaises(ValueError): align(Bundle((a,a)))
        with self.assertRaises(ValueError): align(Bundle((a,b),(0,)))
