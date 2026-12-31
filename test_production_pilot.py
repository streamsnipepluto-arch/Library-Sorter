"""Synthetic fixtures only. Never read personal media in CI."""
from contextlib import ExitStack
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import av
import numpy as np

import audio_review
import audio_sync
import edit_proxies as px
import footage_worker as worker
import production_pilot as pilot
import sorter as fs
from test_audio_review import make_clip


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root/'Work'
        self.work.mkdir()
        if os.name!='nt':
            rename = patch.object(fs,'rename_new',side_effect=os.rename)
            rename.start()
            self.addCleanup(rename.stop)

    def test_workflow_on_selected_copies(self):
        clips = [self.root/'Camera A.mov',self.root/'Camera B.mov']
        noise = np.random.default_rng(442).integers(-7000,7000,156000)
        make_clip(clips[0],signal=noise[:144000])
        make_clip(clips[1],signal=noise[12000:])
        before = [fs.digest(path) for path in clips]
        messages = []
        pilot.run(clips,self.work,messages.append)
        self.assertEqual(before,[fs.digest(path) for path in clips])
        self.assertIn('2 waveforms · groups 1',' '.join(messages))
        self.assertNotIn('Camera A.mov',' '.join(messages))
        self.assertIn('Delivery verified · 1080p30 · 90 frames',' '.join(messages))
        self.assertIn('camera mix',' '.join(messages))
        self.assertIn('restored clips reopened',messages[-1])

    def test_delivery_silent_and_incomplete(self):
        import delivery_audit as delivery
        import multitrack as mt
        clips = [self.root/'one.mov',self.root/'two.mov']
        for clip in clips: make_clip(clip)
        messages = []
        delivery.rehearse(self.work,clips,[333,500],[False,False],messages.append)
        self.assertIn('intentional silence',messages[-1])
        data = mt.Store(self.work,SimpleNamespace(project='Delivery rehearsal',number=1),1).read(2)
        data['duration'] += 100
        with self.assertRaisesRegex(ValueError,'Incomplete delivery'):
            delivery.verify(self.work/'Delivery.mp4',data)
        with self.assertRaisesRegex(ValueError,'at least 100 ms'):
            delivery.rehearse(self.work,clips,[30,500],[False,False],messages.append)

    def test_preflight(self):
        clip = self.root/'one.mov'
        clip.write_bytes(b'test')
        for items in ([clip],[clip,clip],[clip,self.root/'other.txt'],[clip]*9):
            with self.assertRaises(ValueError): pilot.run(items,self.work,print)
        self.assertFalse(list(self.work.iterdir()))

    def test_unsupported_first_track(self):
        clip = self.root/'take.mov'
        make_clip(clip)
        item = px.location(clip)
        select = worker.readable_audio
        def companion(streams):
            return select([SimpleNamespace(codec_context=None),*streams])
        with patch.object(worker,'readable_audio',side_effect=companion):
            with ExitStack() as stack:
                reader = worker.Reader(item,stack)
                self.assertEqual(reader.description()['streams'],1)
                self.assertEqual(reader.description()['channels'],2)
                self.assertTrue(len(audio_sync.signal(reader,3000)))
                self.assertTrue(any(b''.join(audio_review.pcm(reader,1400,1500,48000,'stereo'))))
            self.assertEqual(px.generate(item,self.root,960)[0],'Created')
        with patch.object(worker,'readable_audio',return_value=[]):
            with self.assertRaisesRegex(ValueError,'silent proxy'):
                px.generate(item,self.root,1280)

    def test_default_mix_and_unreadable_tracks(self):
        def stream(flag):
            return SimpleNamespace(codec_context=SimpleNamespace(sample_rate=48000,
                layout=SimpleNamespace(channels=(1,2))),disposition=flag)
        other = stream(av.stream.Disposition(0))
        primary = stream(av.stream.Disposition.default)
        tracks = [SimpleNamespace(codec_context=None),other,primary]
        self.assertEqual(worker.readable_audio(tracks),[primary,other])
