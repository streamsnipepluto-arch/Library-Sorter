"""Deterministic speech boundary and subtitle checks without a model download."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace as Obj
import unittest
import numpy as np

import cut_speech as speech


class Speech(unittest.TestCase):
    def test_overlap_and_clock(self):
        class Model:
            calls = 0
            def transcribe(self,x,**options):
                self.calls += 1
                assert options['language']=='en'
                words = [(23,23.6,' First.'),(23.9,24.3,' Next.')] if self.calls==1 else [
                    (1,1.6,' First.'),(1.9,2.3,' Next.'),(4.5,5.5,' Last.')]
                return [Obj(words=[Obj(start=a,end=b,word=s) for a,b,s in words])],None
        chunks = [b'\x01\x08\xff\xf7'*4800]*270
        seen = []
        result = speech.recognize(Model(),chunks,27000,'en',lambda at,_:seen.append(at))
        self.assertEqual(result,[(23000,23600,'First.'),(23900,24300,'Next.'),(26500,27000,'Last.')])
        self.assertEqual(seen,[0,24000])

    def test_silence_and_lengths(self):
        for ms in (1,25788,26000,49000,50000,52000):
            chunks = list(speech.windows([bytes(ms*192)]))
            self.assertEqual(sum(end-start for _,start,end,_ in chunks),ms)
            self.assertTrue(all(len(b)<=28000*192 for _,_,_,b in chunks))
        self.assertFalse(speech.recognize(None,[bytes(192000)],1000,None,lambda *_:None))
        self.assertRaises(ValueError,speech.recognize,None,[bytes(192)],10,None,lambda *_:None)
        x = np.array([16000,-16000]*480,dtype='int16')
        mono = speech.mono16(x.tobytes())
        self.assertEqual(len(mono),160)
        self.assertGreater(mono.mean(),.4)

    def test_export(self):
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as tmp:
            cues = [(50,1200,'Take <2> & café'),(3600300,3600800,'End.')]
            for ext,point in [('srt',','),('vtt','.')]:
                dest = Path(tmp)/('out.'+ext)
                speech.export(dest,cues)
                result = dest.read_text(encoding='utf-8')
                self.assertTrue(result.startswith('WEBVTT\n\n' if ext=='vtt' else '1\n'))
                self.assertIn('01:00:00'+point+'300 --> 01:00:00'+point+'800',result)
                self.assertIn('Take &lt;2&gt; &amp; café',result)
                self.assertRaises(FileExistsError,speech.export,dest,cues)

    def test_caption_breaks(self):
        self.assertEqual(list(speech.captions([(50,200,' My'),(250,640,' camera'),(1500,2210,' Now.')])),
                         [(50,640,'My camera'),(1500,2210,'Now.')])
