"""Known source trims, PCM lengths and output-driven cut playback."""
from dataclasses import replace
from pathlib import Path
import os
import tempfile
import unittest

import audio_review
import cut_playback
import rough_cut
import shoot_alignment
import sorter
from test_camera_angles import fixture
from test_audio_review import make_clip


def example(root):
    bundle,_ = fixture(root)
    g = bundle.groups[1]
    c = g.clips[0]
    make_clip(c.path)
    g = replace(g,clips=(replace(c,sig=sorter.stamp(c.path),duration=3),))
    bundle = replace(bundle,groups=(bundle.groups[0],g))
    a,b = shoot_alignment.align(bundle).clips
    parts = [rough_cut.Part(500,700,a,'Manual'),rough_cut.Part(700,900,a,'Manual'),
             rough_cut.Part(900,1000,None,'Manual gap'),rough_cut.Part(1000,1300,b,'Manual'),
             rough_cut.Part(1300,1500,None,'Review')]
    return bundle,parts


class Playback(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        self.bundle,self.parts = example(Path(temp.name))
        self.seq = cut_playback.Sequence(self.bundle,self.parts)

    def test_half_open_and_trim(self):
        self.assertEqual(self.seq.starts,[0,400,500,800])
        self.assertEqual(self.seq.locate(0)[2],500)
        self.assertEqual(self.seq.locate(399)[2],899)
        self.assertIsNone(self.seq.locate(400)[1]['item'])
        self.assertEqual(self.seq.locate(500)[2],1000)
        self.assertEqual(self.seq.locate(777)[2],1277)
        self.assertEqual(self.seq.locate(self.seq.duration)[1]['label'],'Review')

    def test_silence_and_seek(self):
        notes = []
        pcm = b''.join(cut_playback.soundtrack(self.seq.rows,0,notes.append))
        self.assertEqual(notes,[0])
        self.assertEqual(len(pcm),192000)
        self.assertFalse(any(pcm[:500*192]))
        self.assertTrue(any(pcm[500*192:800*192]))
        self.assertFalse(any(pcm[800*192:]))
        tail = b''.join(cut_playback.soundtrack(self.seq.rows,620,notes.append))
        self.assertEqual(tail,pcm[620*192:])

    def test_stale_source_silent(self):
        self.parts[3].clip.path.write_bytes(b'changed')
        notes = []
        pcm = b''.join(cut_playback.soundtrack(self.seq.rows,500,notes.append))
        self.assertEqual(notes,[500])
        self.assertEqual(pcm,bytes(500*192))

    def test_audio_clock(self):
        import miniaudio as ma
        marks = []
        audio_review.play(cut_playback.soundtrack(self.seq.rows,370,lambda _:None),
                          370,self.seq.duration,marks.append,[ma.Backend.NULL])
        self.assertEqual(marks,sorted(set(marks)))
        self.assertGreaterEqual(marks[0],370)
        self.assertEqual(marks[-1],1000)
