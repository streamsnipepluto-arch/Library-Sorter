import struct

def dng():
    w,h=160,120
    data=bytearray()
    fields=[]
    def tag(code,t,values):
        if t==2: raw=values
        else: raw=struct.pack('<'+{1:'B',3:'H',4:'I',5:'I',10:'i'}[t]*len(values),*values)
        cnt=len(values)//(2 if t in (5,10) else 1)
        fields.append((code,t,cnt,raw))
    tag(254,4,[0])
    tag(256,4,[w])
    tag(257,4,[h])
    tag(258,3,[16])
    tag(259,3,[1])
    tag(262,3,[32803])
    tag(271,2,b'Test\0')
    tag(272,2,b'Camera\0')
    tag(273,4,[1024])
    tag(277,3,[1])
    tag(278,4,[h])
    tag(279,4,[w*h*2])
    tag(284,3,[1])
    tag(33421,3,[2,2])
    tag(33422,1,[0,1,1,2])
    tag(50706,1,[1,4,0,0])
    tag(50707,1,[1,1,0,0])
    tag(50708,2,b'Test Camera\0')
    tag(50714,3,[0])
    tag(50717,4,[4095])
    tag(50721,10,[1,1,0,1,0,1,0,1,1,1,0,1,0,1,0,1,1,1])
    tag(50728,5,[1,2,1,1,2,3])
    tag(50778,3,[21])
    start=14+len(fields)*12
    header=bytearray(b'II*\x00\x08\x00\x00\x00')+struct.pack('<H',len(fields))
    for code,t,cnt,raw in fields:
        header+=struct.pack('<HHI',code,t,cnt)
        if len(raw)<=4: header+=raw.ljust(4,b'\0')
        else:
            header+=struct.pack('<I',start+len(data))
            data+=raw+b'\0'*(len(raw)%2)
    return (header+bytes(4)+data).ljust(1024,b'\0')+b''.join(
        struct.pack('<H',150+x*5+y*3) for y in range(h) for x in range(w))


import json
import tempfile
import sys
import unittest
import importlib.util
from pathlib import Path
import raw_engine
import sorter
import volumes


@unittest.skipUnless(importlib.util.find_spec('rawpy'),'Requires optional rawpy')
class RawTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if sys.platform=='win32' else None)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'IMG_001.DNG'
        self.path.write_bytes(dng())
        uid,rel = volumes.key(self.path)
        self.item = dict(uid=uid,rel=rel,signature=json.dumps(sorter.stamp(self.path)))

    def test_companions(self):
        self.assertEqual(raw_engine.pair(self.item),[self.item]*2)
        jpeg = self.path.with_name('img_001.JpEg')
        jpeg.write_bytes(b'example')
        self.assertEqual(raw_engine.pair(self.item)[1]['rel'],volumes.key(jpeg)[1])
        self.path.with_suffix('.jpg').touch()
        with self.assertRaisesRegex(ValueError,'Multiple'):
            raw_engine.pair(self.item)

    def test_thumbnail_exposure_and_stale_file(self):
        from media_decoder import decode
        req = dict(uid=self.item['uid'],path=str(self.path),sig=sorter.stamp(self.path),thumb=True)
        self.assertTrue(decode(req)['data'])
        a = decode(req,original=True)
        self.assertEqual(a.size,(160,120))
        self.assertIn('2.00 / 1.00 / 1.50',a.info['raw'])
        b = decode(req,original=True,adjustments=dict(ev=-1))
        self.assertLess(sum(b.getpixel((80,60))),sum(a.getpixel((80,60))))
        self.path.write_bytes(b'changed')
        self.assertIn('changed',decode(req)['error'])
        path = self.path.rename(self.path.with_suffix('.CR3'))
        self.assertIn('unsupported',decode(dict(req,path=str(path),sig=sorter.stamp(path)))['error'])
