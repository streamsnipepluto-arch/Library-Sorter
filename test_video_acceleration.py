import os
from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import edit_proxies as px
from footage_worker import Reader
from test_audio_review import make_clip
import video_acceleration as accel
import video_benchmark as bench


class DecodeTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory(
            dir=Path.home() if os.name=='nt' else None)))
        self.clip = self.root/'Camera A.mov'
        make_clip(self.clip)
        self.item = px.location(self.clip)

    def test_policy(self):
        self.assertEqual(accel.candidates('h264','cpu'),[])
        self.assertEqual(accel.candidates('prores','auto'),[])
        with patch('av.codec.hwaccel.hwdevices_available',return_value=['cuda']):
            self.assertEqual(accel.candidates('hevc','cuda'),['cuda'])
            self.assertEqual(accel.candidates('hevc','d3d11va'),[])

    def test_device_open_failure(self):
        with patch.object(accel,'candidates',return_value=['cuda']), patch.object(
                accel,'device',side_effect=RuntimeError):
            r = Reader(self.item,self.stack,accelerate=True)
            self.assertEqual(r.fallback,['cuda'])
            self.assertEqual(r.render(0,120)['decoder'],'CPU')

    def test_cache_size_position_and_signature(self):
        r = Reader(self.item,self.stack)
        first = r.render(0,120)
        self.assertIs(first['jpeg'],r.render(.01,120)['jpeg'])
        self.assertNotEqual(first['jpeg'],r.render(0,90)['jpeg'])
        self.assertNotEqual(first['jpeg'],r.render(1.2,120)['jpeg'])
        with patch('sorter.existing_signature',return_value=None):
            with self.assertRaises(ValueError): r.render(1.2,120)

    def test_midstream_fallback(self):
        r = Reader(self.item,self.stack)
        r.backend = 'CUDA'
        def broken():
            raise RuntimeError()
            yield
        r.frames = broken()
        picture = r.render(.5,120)
        self.assertEqual((picture['at'],picture['decoder']),(.5,'CPU'))

    def test_proxy_restart(self):
        original = px.encode
        calls = []
        def encode(r,stack,path,limit,report):
            calls.append(path)
            if len(calls)==1:
                path.write_bytes(b'partial')
                raise accel.DecodeFailure()
            return original(r,stack,path,limit,report)
        with patch.object(px,'encode',encode):
            status,link = px.generate(self.item,self.root,960)
        self.assertEqual(status,'Created')
        self.assertTrue(px.resolve(self.item,link))
        self.assertFalse(calls[0].parent.exists())
        self.assertNotEqual(calls[0],calls[1])

    def test_cancel_no_retry(self):
        with patch.object(px,'encode',side_effect=px.Cancelled) as encode:
            with self.assertRaises(px.Cancelled): px.generate(self.item,self.root,960)
            encode.assert_called_once()

    def test_report(self):
        lines = []
        bench.compare(self.item,lines.append)
        self.assertIn('30 frames',lines[0])
        self.assertNotIn(self.clip.name,str(lines))
        with patch.object(bench,'sample',side_effect=[([0],'CPU'),([1],'CUDA')]):
            with self.assertRaises(ValueError): bench.compare(self.item,lines.append)
