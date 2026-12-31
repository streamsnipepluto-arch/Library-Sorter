"""Synthetic diagnostic pulses for beat phase, gain, seek and source checks."""
from pathlib import Path
import tempfile
import unittest
import wave
import numpy as np
import short_music as music


class MusicTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'Pulse.wav'
        self.pcm = np.zeros((4*48000,2),np.int16)
        for at in range(120,4000,500):
            self.pcm[at*48:(at+20)*48] = 16000
        self.write()
        self.rows = [dict(start=i,end=i+1000) for i in range(0,3000,1000)]

    def write(self):
        with wave.open(str(self.path),'wb') as f:
            f.setparams((2,2,48000,0,'NONE','NONE'))
            f.writeframes(self.pcm.tobytes())

    def test_phase_and_cut_consensus(self):
        track = music.analyze(self.path)
        self.assertEqual((track['period'],track['phase']),(500,120))
        self.assertEqual(music.plan(track,self.rows,[])['offset'],120)
        shifted = [dict(start=0,end=1050),dict(start=1050,end=2050),dict(start=2050,end=3000)]
        self.assertEqual(music.plan(track,shifted,[])['offset'],70)
        self.assertEqual(music.plan(dict(track,auto=False,offset=40),shifted,[])['offset'],40)

    def test_mix_and_seek(self):
        spec = music.plan(dict(music.analyze(self.path),level=0),self.rows,[(900,1200,'Speech')])
        def render(start):
            return b''.join(music.mix([bytes((3000-start)*192)],spec,start,self.fail))
        result = render(0)
        self.assertEqual(result[750*192:],render(750))
        samples = np.frombuffer(result,np.int16).reshape(-1,2)
        self.assertEqual(samples[500*48,0],16000)
        self.assertEqual(samples[1000*48,0],4000)
        self.pcm[:] = 0
        self.write()
        self.assertRaises(ValueError,render,0)
        self.assertRaises(ValueError,music.analyze,self.path)

    def test_weak_signal_and_end(self):
        self.pcm[:] = 100
        self.write()
        track = music.analyze(self.path)
        self.assertEqual(track['period'],0)
        spec = music.plan(dict(track,auto=False,offset=3000),self.rows,[])
        output = b''.join(music.mix([bytes(3000*192)],spec,0,self.fail))
        self.assertEqual(output[1000*192:],bytes(2000*192))

    def test_fractional_period(self):
        from unittest.mock import patch
        signal = np.zeros((48000*30,2),np.int16)
        for t in np.arange(120,30000,60000/128):
            signal[round(t*48):round(t*48)+960] = 16000
        with patch('short_music.decode',return_value=signal):
            spec = music.analyze('fixture')
        self.assertAlmostEqual(spec['period'],468.75,delta=.15)
        self.assertAlmostEqual(spec['phase'],120,delta=10)
