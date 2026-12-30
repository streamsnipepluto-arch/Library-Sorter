"""Synthetic motion, exposure, alignment and review decisions."""
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import camera_angles as angles
import cross_camera as cross
import duplicates
import shoot_alignment
import sorter
import volumes
from test_shoot_alignment import camera


def metric(value,audio=None):
    return dict(detail=value,steady=value,exposure=value,audio=audio)


def pattern(path,blur=0):
    import av
    from PIL import Image,ImageFilter
    pic = Image.new('RGB',(320,180))
    pic.putdata([(x,)*3 for i in range(320*180)
                 for x in (50+150*((i//320//9+i%320//10)%2),)])
    if blur: pic = pic.filter(ImageFilter.GaussianBlur(blur))
    with av.open(str(path),'w') as out:
        stream = out.add_stream('mpeg4',rate=10)
        stream.width,stream.height = pic.size
        stream.pix_fmt = 'yuv420p'
        for _ in range(20):
            for p in stream.encode(av.VideoFrame.from_image(pic)): out.mux(p)
        for p in stream.encode(): out.mux(p)


def fixture(root):
    groups = []
    for name,blur in [('Canon',0),('DJI',5)]:
        path = root/(name+'.mov')
        pattern(path,blur)
        g = camera(name,[(0,2)])
        groups.append(replace(g,root=root,identity=sorter.folder_id(root),uid=volumes.key(path)[0],
                              clips=(replace(g.clips[0],path=path,sig=sorter.stamp(path)),)))
    bundle = cross.Bundle(tuple(groups))
    return bundle,shoot_alignment.align(bundle)


class Angles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_windows_follow_corrected_clip_edges(self):
        a = camera('A',[(0,15),(15,3),(25,0)])
        b = camera('B',[(4,30)])
        windows = list(angles.windows(shoot_alignment.align(cross.Bundle((a,b),(0,-4)))))
        self.assertEqual([(w.start,w.end) for w in windows],[(0,7500),(7500,15000),(15000,18000)])
        self.assertEqual(windows[-1].clips[0].path.name,'1.mov')

    def test_ranking_and_audio_parity(self):
        rows = [metric(80),metric(80,100)]
        self.assertIsNone(angles.rank(rows)[0])
        self.assertEqual(rows[0]['score'],rows[1]['score'])
        self.assertEqual(angles.rank([metric(80,0),metric(80,100)])[0],1)
        self.assertIsNone(angles.rank([metric(40),metric(10)])[0])
        self.assertIsNone(angles.rank([metric(90),dict(error='offline')])[0])

    def test_exposure_motion_and_audio(self):
        from PIL import Image,ImageChops
        from test_audio_review import make_clip
        from contextlib import ExitStack
        from footage_worker import Reader
        gray = Image.new('RGB',(320,180),'gray')
        white = Image.new('RGB',(320,180),'white')
        self.assertGreater(angles.picture([gray]*5)[1],angles.picture([white]*5)[1])
        gray.paste('black',(0,0,160,180))
        moving = [ImageChops.offset(gray,i*48,0) for i in range(5)]
        self.assertGreater(angles.picture([gray]*5)[2],angles.picture(moving)[2])
        path = self.root/'sound.mov'
        make_clip(path)
        uid,rel = volumes.key(path)
        with ExitStack() as stack:
            reader = Reader(dict(uid=uid,rel=rel,signature=json.dumps(sorter.stamp(path))),stack)
            self.assertEqual(angles.sound(reader,0,900),0)
            self.assertGreater(angles.sound(reader,1100,1900),angles.sound(reader,2100,2900))

    def test_actual_decoder_export_and_stale_source(self):
        bundle,data = fixture(self.root)
        batch = list(angles.windows(data))
        r, = angles.analyze(bundle,batch,str,None)
        self.assertEqual(r.suggested,0,r.rows[0].get('error'))
        self.assertGreater(r.rows[0]['detail'],r.rows[1]['detail'])
        self.assertIsNone(r.rows[0]['audio'])
        r.override = 1
        out = self.root/'angles.json'
        angles.export(out,[r],data.names,data.basis)
        record = json.loads(out.read_text())['windows'][0]
        self.assertEqual(record['camera'],'DJI')
        self.assertEqual(record['source_out_ms'],2000)
        self.assertNotIn('preview',out.read_text())
        with self.assertRaises(FileExistsError): angles.export(out,[r],data.names,data.basis)
        data.clips[0].path.unlink()
        with patch.object(angles.camera_clock,'run_decoder',return_value=[metric(90)]):
            stale, = angles.analyze(bundle,batch,str,None)
        self.assertIsNone(stale.suggested)
        from threading import Event
        stop = Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): angles.analyze(bundle,batch,str,stop)
