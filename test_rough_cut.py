"""Source trims, gap preservation, manual decisions and real decoder verification."""
from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
import os
import unittest

import camera_angles as angles
import cross_camera
import nle_export
import rough_cut as cut
import shoot_alignment
from test_camera_angles import fixture,metric
from test_shoot_alignment import camera


class RoughCut(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        data = shoot_alignment.align(cross_camera.Bundle((camera('A',[(0,30)]),camera('B',[(0,30)]))))
        self.windows = list(angles.windows(data,include_all=True))
        self.reviews = {}
        for i,w in enumerate(self.windows):
            rows = [metric(v) for v in [(90,60),(50,90),(90,60)][i]]
            self.reviews[w.start] = angles.Review(w,rows,*angles.rank(rows))

    def test_continuity_and_manual_priority(self):
        parts = cut.assemble(self.windows,self.reviews,{},11000)
        self.assertEqual(len(cut.shots(parts)),1)
        self.assertEqual(parts[1].reason,'Continuity')
        self.assertEqual(len(cut.shots(cut.assemble(self.windows,self.reviews,{},3000))),3)
        self.reviews[10000].override = 1
        parts = cut.assemble(self.windows,self.reviews,{},11000)
        self.assertEqual(parts[1].clip.track,1)
        self.assertEqual(parts[2].clip.track,1)
        self.assertIsNone(cut.assemble(self.windows,self.reviews,{10000:None})[1].clip)
        self.assertEqual(self.reviews[10000].override,1)

    def test_narrow_lead_and_pending(self):
        self.reviews[10000].rows[0]['score'] = 84
        self.assertEqual(cut.assemble(self.windows,self.reviews,{})[1].reason,'Continuity')
        parts = cut.assemble(self.windows,{}, {})
        self.assertTrue(all(p.reason=='Review' for p in parts))
        with self.assertRaises(ValueError): cut.prepare(None,parts,F(30),'.xml',str,None)

    def test_single_and_gap(self):
        data = shoot_alignment.align(cross_camera.Bundle((camera('A',[(0,2)]),camera('B',[(4,3)]))))
        parts = cut.assemble(list(angles.windows(data,include_all=True)),{}, {})
        self.assertEqual([p.reason for p in parts],['Single','Gap','Single'])
        with self.assertRaises(ValueError):
            cut.assemble(list(angles.windows(data,include_all=True)),{},{4000:data.clips[0]})

    def test_serial_xml_with_audio_links(self):
        info = dict(width=320,height=180,channels=2,hz=48000)
        c = nle_export.Clip(self.root/'test.mov','Test',0,30,100,F(25),info,[],source_in=10,source_out=35)
        tree = ET.fromstring(nle_export.render([c,replace(c,start=60)],'A & B',F(30),'.xml',sequence_length=120))
        self.assertEqual(len(tree.findall('.//sequence/media/video/track')),1)
        self.assertEqual(len(tree.findall('.//sequence/media/audio/track')),2)
        links = tree.findall('.//sequence/media/video/track/clipitem')[1].findall('link')
        self.assertEqual([x.findtext('clipindex') for x in links],['2']*3)
        self.assertEqual([x.findtext('trackindex') for x in links],['1','1','2'])

    def test_real_trim_gap_tail_and_revalidation(self):
        bundle,data = fixture(self.root)
        a,b = data.clips
        parts = [cut.Part(0,500,a,'Manual'),cut.Part(500,900,None,'Manual gap'),
                 cut.Part(900,1700,b,'Manual'),cut.Part(1700,2000,None,'Manual gap')]
        def build(ext): return cut.prepare(bundle,parts,F(30),ext,str,None)
        xml = build('.xml')
        tree = ET.fromstring(xml)
        self.assertEqual(tree.findtext('sequence/duration'),'60')
        clips = tree.findall('./sequence/media/video/track/clipitem')
        self.assertEqual([clips[1].findtext(k) for k in ('start','end','in','out')],['27','51','9','17'])
        spine = ET.fromstring(build('.fcpxml')).find('./project/sequence/spine')
        self.assertEqual([x.tag for x in spine],['asset-clip','gap','asset-clip','gap'])
        self.assertEqual(spine[2].get('start'),'9/10s')
        self.assertEqual(spine[2].get('duration'),'4/5s')
        self.assertEqual(spine[3].get('duration'),'3/10s')
        dest = self.root/'edit.xml'
        cut.write(dest,xml)
        with self.assertRaises(FileExistsError): cut.write(dest,b'new')
        self.assertEqual(dest.read_bytes(),xml)
        a.path.write_bytes(b'changed')
        with self.assertRaises(ValueError): build('.xml')
