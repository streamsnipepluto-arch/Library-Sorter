"""Portable media fixtures. These tests require no camera, codec or external program."""
from io import BytesIO
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

import duplicates
import media_metadata as media
import sorter
import volumes


def u(n,width=4):
    return n.to_bytes(width,'big')


def box(key,content):
    return u(len(content)+8)+key+content


def tiff(fields):
    table=b'MM\0*'+u(8)+u(len(fields),2)
    offset=len(table)+len(fields)*12+4
    payload=b''
    for tag,value in fields.items():
        raw=value.encode()+b'\0'
        table+=u(tag,2)+u(2,2)+u(len(raw))
        if len(raw)<=4:
            table+=raw.ljust(4,b'\0')
        else:
            table+=u(offset+len(payload))
            payload+=raw
    return table+u(0)+payload


def segment(tags):
    raw=b'Exif\0\0'+tiff(tags)
    return b'\xff\xe1'+u(len(raw)+2,2)+raw


def apple(fields):
    keys=box(b'keys',u(0)+u(len(fields))+b''.join(
        box(b'mdta',b'com.apple.quicktime.'+name.encode()) for name in fields))
    values=box(b'ilst',b''.join(box(u(i),box(b'data',u(1)+u(0)+value.encode()))
                               for i,value in enumerate(fields.values(),1)))
    return box(b'meta',u(0)+keys+values)


class Media(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def read(self,ext,content):
        path=self.root/('sample.'+ext)
        path.write_bytes(content)
        result=media.extract(path,len(content))
        self.assertEqual(path.read_bytes(),content)
        return result

    def test_original_offset_subseconds_camera(self):
        jpg=b'\xff\xd8'+segment({271:'Canon',272:'Canon EOS R50',0x9003:'2026:12:27 23:59:59',
                                    0x9291:'042',0x9011:'-08:00'})+b'\xff\xd9'
        result=self.read('JPG',jpg)
        self.assertEqual(result.camera,'Canon EOS R50')
        self.assertEqual(result.date,'2026-12-27 23:59:59.042000-08:00')
        self.assertEqual(result.status,'Capture')

    def test_unzoned_and_invalid(self):
        self.assertEqual(self.read('dng',tiff({0x9003:'2024:02:29 04:03:02'})).status,'Local time')
        for date in ('2025:02:29 09:00:00','0000:00:00 00:00:00','2026-01-01T01:00:00+08:70'):
            self.assertEqual(self.read('tif',tiff({0x9003:date})).status,'Invalid')

    def test_phone_date_beats_movie_header(self):
        data=apple(dict(make='Apple',model='iPhone 15',creationdate='2026-12-31T23:55:00-0800'))
        mvhd=box(b'mvhd',u(0)+u(3700000000))
        result=self.read('MOV',box(b'moov',mvhd+data))
        self.assertEqual(result.date,'2026-12-31 23:55:00-08:00')
        self.assertEqual(result.camera,'Apple iPhone 15')

    def test_conflicting_embedded_originals(self):
        raw=b'\xff\xd8'+segment({0x9003:'2026:02:01 10:00:00'})+segment(
            {0x9003:'2026:02:02 10:00:00'})+b'\xff\xd9'
        self.assertEqual(self.read('jpg',raw).status,'Conflict')

    def test_heic_item(self):
        payload=u(6)+b'Exif\0\0'+tiff({272:'iPhone',0x9003:'2026:01:02 03:04:05'})
        info=box(b'iinf',u(0)+u(1,2)+box(b'infe',u(2<<24)+u(7,2)+u(0,2)+b'Exif\0'))
        def meta(offset):
            loc=box(b'iloc',u(0)+b'\x44\0'+u(1,2)+u(7,2)+u(0,2)+u(1,2)+u(offset)+u(len(payload)))
            return box(b'meta',u(0)+info+loc)
        result=self.read('heic',meta(len(meta(0))+8)+box(b'mdat',payload))
        self.assertEqual(result.camera,'iPhone')
        self.assertEqual(result.date,'2026-01-02 03:04:05')

    def test_cr3_camera_and_date(self):
        canon=bytes.fromhex('85c0b687820f11e08111f4ce462b6a48')
        result=self.read('cr3',box(b'moov',box(b'uuid',canon+box(b'CMT1',tiff({272:'EOS R50'}))+
            box(b'CMT2',tiff({0x9003:'2026:12:01 20:00:00'})))))
        self.assertEqual((result.camera,result.status),('EOS R50','Local time'))

    def test_movie_skips_eight_gib_payload(self):
        length=8*1024**3
        tail=box(b'moov',box(b'mvhd',u(1<<24)+u(3800000000,8)))
        class Sparse(BytesIO):
            def seek(self,offset):
                return super().seek(offset-length if offset>=length else offset)
        reader=media.Reader(Sparse(u(1)+b'mdat'+u(length+16,8)+tail),length+16+len(tail))
        reader.movie('mp4',0,reader.size)
        self.assertEqual(reader.finish().status,'Estimate')
        self.assertLess(2*1024*1024-reader.remaining,100)

    def test_wave_and_missing(self):
        bext=b'\0'*320+b'2026-01-03'+b'20:10:09'
        raw=b'WAVEbext'+len(bext).to_bytes(4,'little')+bext
        result=self.read('wav',b'RIFF'+len(raw).to_bytes(4,'little')+raw)
        self.assertEqual(result.date,'2026-01-03 20:10:09')
        self.assertEqual(result.status,'Estimate')
        self.assertEqual(self.read('jpeg',b'\xff\xd8\xff\xd9').status,'Missing')
        self.assertEqual(self.read('mp4',box(b'moov',box(b'mvhd',u(0)+u(0)))).date,'')
        self.assertEqual(self.read('txt',b'').status,'Unsupported')

    def test_truncated_and_excessive_boxes(self):
        for key,data in [('mp4',u(1)+b'mdat'),('mov',box(b'free',b'')*8200),
                         ('jpg',b'\xff\xd8\xff\xe1\xff\xff'),('dng',b'MM\0*'+u(0xffffffff))]:
            self.assertEqual(self.read(key,data).status,'Invalid')

    def test_cache_and_freshness(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        path=self.root/'a.jpg'
        path.write_bytes(b'\xff\xd8'+segment({272:'Test'})+b'\xff\xd9')
        def row():
            return sorter.Row(path,self.root,sorter.stamp(path),'','',volume=volumes.key(path)[0])
        def enrich(r):
            media.enrich([r],db,sorter,lambda _:None)
            return r.media
        original=enrich(row())
        with patch.object(media,'extract',side_effect=AssertionError('unexpected read')):
            self.assertEqual(enrich(row()),original)
        path.write_bytes(b'\xff\xd8\xff\xd9')
        self.assertEqual(enrich(row()).status,'Missing')
        stop=threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled):
            media.enrich([row()],db,sorter,lambda _:None,stop)
