import csv
from datetime import date
from pathlib import Path
import tempfile
import unittest

import content_calendar as cal
import cover_frames as covers
import test_content_calendar


def sample(path,count=48):
    import av
    from PIL import Image,ImageDraw
    with av.open(str(path),'w') as output:
        stream = output.add_stream('libx264',rate=30)
        stream.width,stream.height = 1080,1920
        stream.pix_fmt = 'yuv420p'
        stream.options = {'preset':'ultrafast'}
        for n in range(count):
            image = Image.new('RGB',(1080,1920),'black' if n<12 else '#808080')
            if n>=12:
                draw = ImageDraw.Draw(image)
                draw.rectangle((100+n*10,500,400+n*10,1400),fill='white')
            for packet in stream.encode(av.VideoFrame.from_image(image)): output.mux(packet)
        for packet in stream.encode(): output.mux(packet)


class Covers(unittest.TestCase):
    def test_rank_and_manual(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/'fixture.mp4'
            sample(path)
            data = covers.scan(path,root,lambda _:None)
            self.assertEqual(data['count'],48)
            self.assertTrue(12<=data['frames'][0]<48)
            self.assertLessEqual(len(data['frames']),6)
            covers.scan(path,root,lambda _:None,0)
            with Image.open(root/'0.png') as frame:
                self.assertEqual(frame.size,(1080,1920))
                self.assertFalse(frame.getbbox())
            self.assertRaises(ValueError,covers.scan,path,root,lambda _:None,48)

    def test_diversity(self):
        samples = [(0,.9,bytes([1])),(2,.8,bytes([200])),(20,.7,bytes([3])),(36,.6,bytes([77]))]
        self.assertEqual(covers.shortlist(samples),[0,36])

    def test_attachment_lifecycle(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            root = Path(tmp)
            receipt = test_content_calendar.fixture(root/'Batch',1)
            start = date(2026,12,30)
            cal.schedule(root,receipt,start)
            def current(): return cal.week(root,start)[0]
            old = current()
            cover = cal.set_cover(root,old,1,37,b'fixture')
            self.assertRaises(ValueError,cal.set_cover,root,old,1)
            p = current()
            self.assertEqual(p['state'],'Draft')
            cal.change(root,p,p['slot'],'Test','','Ready')
            folder = cal.prepare(root,start,root)
            with (folder/'Publishing.csv').open(encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r['Cover frame (0-based)'] for r in rows],['','','37'])
            path = receipt.parent/cover['name']
            self.assertEqual(Path(rows[-1]['Cover JPEG']),path)
            path.write_bytes(b'changed file')
            self.assertRaises(ValueError,cal.prepare,root,start,root)
            cal.set_cover(root,current(),1)
            self.assertTrue(path.exists())
            self.assertFalse(cal.check(current()))
