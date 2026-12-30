"""Local grouping, uncertain lines, streaming positions and profile lifecycle."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
import speaker_groups as voices


class SpeakerTests(unittest.TestCase):
    def test_groups_and_ambiguous(self):
        x,y = np.eye(2)
        self.assertEqual(voices.group([x,None,y,x,y,voices.unit(x+y)]),[1,None,2,1,2,None])
        self.assertEqual(voices.group([None,None]),[None,None])

    def test_profile_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            self.assertFalse(voices.profiles(d))
            self.assertFalse(list(d.iterdir()))
            x,y = np.eye(2)
            self.assertRaises(ValueError,voices.enroll,d,'Invalid',[x,y])
            self.assertRaises(ValueError,voices.enroll,d,'Short',[x])
            voices.enroll(d,'Host',[x,x])
            self.assertRaises(ValueError,voices.enroll,d,'host',[y,y])
            self.assertEqual(voices.suggest([x,x],voices.profiles(d)),'Host')
            self.assertIsNone(voices.suggest([y,y],voices.profiles(d)))
            voices.enroll(d,'Similar',[x,x])
            self.assertIsNone(voices.suggest([x,x],voices.profiles(d)))
            for name in ('Host','Similar'): voices.remove(d,name)
            self.assertFalse(voices.profiles(d))

    def test_clock_and_short_lines(self):
        pcm = np.random.default_rng(58).normal(0,2000,96*2000).astype('int16').tobytes()
        raw = bytes(192*2000)+pcm
        chunks = [raw[i:i+3851] for i in range(0,len(raw),3851)]
        cues = [[0,1500],[1600,1900],[2000,4000]]
        seen = []
        features = voices.extract(chunks,cues,lambda s:len(s),lambda *args:seen.append(args))
        self.assertEqual(features,[None,None,32000])
        self.assertEqual(seen[-1],(3,3))
        self.assertRaises(ValueError,list,voices.segments([raw],[[3000,4100]]))

    def test_bad_model_and_vectors(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/voices.FILE).write_bytes(b'partial')
            self.assertFalse(voices.ready(tmp))
        for v in ([0,0],[1,float('nan')],[1,float('inf')]):
            self.assertRaises(ValueError,voices.unit,v)
