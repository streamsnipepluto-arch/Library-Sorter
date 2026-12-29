import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from fractions import Fraction
from xml.etree import ElementTree as ET

import av
from PIL import Image
import edit_proxies as px
import nle_export
from test_audio_review import make_clip


class ProxyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.clip = self.root/'A.mov'
        make_clip(self.clip)
        self.item = px.location(self.clip)

    def test_audio_reuse_and_fallback(self):
        self.assertEqual(px.generate(self.item,self.root,0),('Already small',None))
        result,link = px.generate(self.item,self.root,960)
        self.assertEqual(result,'Created')
        path = px.resolve(self.item,link)
        self.assertEqual(px.location(self.clip),self.item)
        with av.open(str(path)) as f:
            self.assertEqual(f.streams.video[0].codec_context.codec_tag,'apco')
            self.assertEqual(sum(a.samples for a in f.decode(audio=0)),144000)
        self.assertEqual(px.generate(self.item,self.root,960),('Reused',link))
        state = dict(items=[self.item],group=0,groups=[[[0,0]]],labels=['Cam'],durations=[3000],
                     favorites=[[]],proxies=[link])
        info = [dict(width=160,height=120,streams=1,hz=48000,channels=2,rate='10')]
        def export(suffix):
            rate = Fraction(25)
            return ET.fromstring(nle_export.render(nle_export.plan(state,info,rate),'Review',rate,suffix))
        reps = export('.fcpxml').findall('resources/asset/media-rep')
        self.assertEqual([r.get('src') for r in reps],[self.clip.as_uri(),path.as_uri()])
        self.assertEqual(export('.xml').find('.//pathurl').text,self.clip.as_uri())
        path.write_bytes(b'changed')
        self.assertIsNone(px.resolve(self.item,link))
        self.assertEqual(len(export('.fcpxml').findall('resources/asset/media-rep')),1)
        with self.assertRaises(ValueError): px.generate(self.item,self.root,960)
        self.assertEqual(path.read_bytes(),b'changed')

    def test_cancel_and_storage(self):
        cancelled = [False]
        with self.assertRaises(px.Cancelled):
            px.generate(self.item,self.root,960,lambda *_:cancelled.__setitem__(0,True),lambda:cancelled[0])
        with patch('edit_proxies.shutil.disk_usage') as disk:
            disk.return_value.free = 0
            with self.assertRaisesRegex(ValueError,'256 MiB'): px.generate(self.item,self.root,960)
        self.assertEqual(list((self.root/px.FOLDER/'Proxies').iterdir()),[])
        self.assertEqual(px.location(self.clip),self.item)

    def test_auto_silent_variable_timing(self):
        path = self.root/'camera.mov'
        with av.open(str(path),'w') as out:
            v = out.add_stream('mpeg4',rate=Fraction(30000,1001))
            v.width,v.height = 1920,1080
            v.pix_fmt = 'yuv420p'
            v.time_base = Fraction(1,30000)
            for i in range(12):
                f = av.VideoFrame.from_image(Image.new('RGB',(1920,1080),'red'))
                f.pts = (i+(i>=7))*1001
                f.time_base = Fraction(1,30000)
                for packet in v.encode(f): out.mux(packet)
            for packet in v.encode(): out.mux(packet)
        item = px.location(path)
        link = px.generate(item,self.root,0)[1]
        movie = px.resolve(item,link)
        with av.open(str(movie)) as f:
            v = f.streams.video[0]
            self.assertEqual((v.width,v.height),(1280,720))
            self.assertFalse(f.streams.audio)
            self.assertEqual([frame.pts*frame.time_base for frame in f.decode(v)],
                             [(i+(i>=7))*Fraction(1001,30000) for i in range(12)])
        path.rename(self.root/'renamed.mov')
        self.assertIsNone(px.resolve(item,link))
