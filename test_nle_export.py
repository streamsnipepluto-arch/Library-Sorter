"""Inspect both interchange dialects without needing an installed editor."""
from fractions import Fraction as F
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import nle_export as nle
import sorter
import volumes


class Interchange(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        items = []
        for name in ('日本 & A #1.mov','Mic.wav','Other.mov'):
            path = self.root/name
            path.write_bytes(b'fixture')
            uid,rel = volumes.key(path)
            items.append(dict(uid=uid,rel=rel,signature=json.dumps(sorter.stamp(path))))
        self.state = dict(items=items,group=0,groups=[[[0,0],[1,-500]],[[2,0]]],
                          labels=['A & B','Recorder','Excluded'],durations=[3000,2500,2000],
                          favorites=[[[250,500]],[],[]])
        self.info = [dict(width=1920,height=1080,rate='24',streams=1,channels=2,hz=48000),
                     dict(streams=1,channels=1,hz=44100),{}]
        self.rate = F(30000,1001)

    def export(self,ext):
        path = self.root/('review'+ext)
        nle.write(path,self.state,self.info,'Shoot <1>',self.rate)
        root = ET.parse(path).getroot()
        self.assertNotIn('Excluded',path.read_text(encoding='utf8'))
        self.assertIn('%23',path.read_text(encoding='utf8'))
        return root

    def test_legacy_mixed_rate(self):
        seq = self.export('.xml').find('sequence')
        self.assertEqual(seq.findtext('rate/ntsc'),'TRUE')
        self.assertEqual(seq.findtext('duration'),'105')
        self.assertEqual(seq.findtext('marker/in'),'22')
        v = seq.find('media/video/track/clipitem')
        self.assertEqual([v.findtext(k) for k in ('name','start','end','out')],['A & B','15','105','72'])
        self.assertEqual(len(v.findall('link')),3)
        audio = seq.findall('media/audio/track/clipitem')
        self.assertEqual([c.findtext('start') for c in audio],['15','15','0'])
        self.assertEqual(audio[2].findtext('file/media/audio/samplecharacteristics/samplerate'),'44100')

    def test_connected_clips(self):
        root = self.export('.fcpxml')
        clips = root.findall('project/sequence/spine/gap/asset-clip')
        self.assertEqual([c.get('lane') for c in clips],['1','-2'])
        self.assertEqual(F(clips[0].get('offset')[:-1]),15/self.rate)
        self.assertEqual(clips[0].find('marker').get('value'),'Favorite 1')
        self.assertEqual(root.find('resources/asset/media-rep').get('src'),(self.root/'日本 & A #1.mov').as_uri())
        self.assertEqual(root.findall('resources/asset')[1].get('audioChannels'),'1')

    def test_no_overwrite_or_stale_paths(self):
        dest = self.root/'out.xml'
        dest.write_bytes(b'previous')
        with self.assertRaises(FileExistsError): nle.write(dest,self.state,self.info,'Cut',self.rate)
        self.assertEqual(dest.read_bytes(),b'previous')
        target = self.root/'out.fcpxml'
        with patch('volumes.online',return_value={}):
            with self.assertRaises(ValueError): nle.write(target,self.state,self.info,'Cut',self.rate)
        (self.root/'Mic.wav').write_bytes(b'replaced')
        with self.assertRaises(ValueError): nle.write(target,self.state,self.info,'Cut',self.rate)
        self.assertFalse(target.exists())

    def test_silent_camera_and_unusual_rate(self):
        self.info[0].update(streams=0,hz=0,channels=0,rate='2997/100')
        self.assertIsNone(self.export('.fcpxml').find('resources/asset').get('hasAudio'))
        with self.assertRaises(ValueError): self.export('.xml')
        self.assertFalse((self.root/'review.xml').exists())
