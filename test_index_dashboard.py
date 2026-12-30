"""Coverage on local catalog copies and timing without the video model."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

import archive_index
import index_dashboard as stats
import media_catalog
import operations
import receipts
import scene_tags
import test_media_catalog
import visual_tags
import volumes


class Dashboard(unittest.TestCase):
    def setUp(self):
        f = test_media_catalog.Catalog()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.root = f.root

    def test_empty_and_earlier_catalog(self):
        self.assertEqual(stats.coverage(self.root),[])
        path = self.root/'history.sqlite3'
        self.assertFalse(path.exists())
        with closing(receipts.connect(self.root)) as db,db:
            archive_index.schema(db)
            self.add(db,'a','movie')
        before = path.read_bytes()
        record, = stats.coverage(self.root)
        self.assertEqual((record.total,record.unscanned,record.ready),(1,1,0))
        self.assertEqual(before,path.read_bytes())

    def add(self,db,uid,key,ext='mp4',missing=0):
        db.execute('INSERT INTO catalog(uid,pathkey,signature,ext,missing) VALUES(?,?,?,?,?)',
                   (uid,key,'current',ext,missing))

    def scan(self,db,uid,key,sig='current',preview=None,vectors=None):
        data = json.dumps(dict(frames=[{},{}],duration=12.5))
        db.execute('INSERT INTO scene_tags VALUES(?,?,?,?,?,?,?,?)',
                   (uid,key,sig,'model','r','',data,preview))
        if vectors is not None:
            db.execute('INSERT INTO scene_vectors VALUES(?,?,?,?,?)',
                       (uid,key,sig,visual_tags.REV,vectors))

    def test_counts(self):
        with closing(receipts.connect(self.root)) as db,db:
            media_catalog.schema(db)
            scene_tags.schema(db)
            db.execute("INSERT INTO volume_names VALUES('b','Vault')")
            for key in ['indexed','legacy','bad','missing preview','replaced']:
                self.add(db,'a',key)
            self.add(db,'a','raw','braw')
            self.add(db,'a','gone',missing=1)
            self.add(db,'a','other','wav')
            self.add(db,'b','indexed')
            for uid in ['a','b']:
                self.scan(db,uid,'indexed',vectors=b'x'*4096)
            self.scan(db,'a','legacy',preview=b'previews')
            self.scan(db,'a','bad',vectors=b'short')
            self.scan(db,'a','missing preview')
            self.scan(db,'a','replaced',sig='old',vectors=b'x'*4096)
            self.scan(db,'a','gone',vectors=b'x'*4096)
        with patch.object(volumes,'online',return_value={'a':self.root}):
            a,b = stats.coverage(self.root)
        self.assertEqual((a.total,a.ready,a.legacy,a.unscanned,a.review),(6,1,1,1,3))
        self.assertTrue(a.online)
        self.assertFalse(b.online)
        self.assertEqual((b.name,b.ready,b.frames,b.duration),('Vault',1,2,12.5))
        media_catalog.clear(self.root)
        rows = {r.uid:r for r in stats.coverage(self.root)}
        self.assertEqual((rows['a'].ready,rows['a'].legacy,rows['a'].review),(1,0,4))

    def test_speed_and_eta(self):
        now = [0]
        pace = stats.Pace(lambda:now[0])
        control = operations.ScanControl()
        job = dict(total=100,reused=80,failed=1,new=0,stage='scanning')
        self.assertEqual(stats.performance(job,True),(None,None))
        for i in range(3):
            pace.start(control)
            now[0] += 10
            pace.finish(control)
            job.update(new=i+1,**pace.metrics())
            if i<2: self.assertEqual(stats.performance(job,True),(6,None))
        self.assertEqual(stats.performance(job,True),(6,160))
        self.assertEqual(stats.performance(job,True,elapsed_in_clip=3),(6,157))
        self.assertEqual(stats.performance(job,False),(6,None))
        self.assertEqual(stats.performance(job,True,True),(None,None))
        pace.start(control)
        control.toggle()
        now[0] += 900
        control.toggle()
        pace.finish(control)
        self.assertEqual(pace.metrics(),dict(measured=3,seconds=30))
        self.assertEqual(stats.performance(dict(job,new=19),True),(6,None))

    def test_limit_window(self):
        times = iter(range(50))
        pace = stats.Pace(lambda:next(times))
        for _ in range(20):
            pace.start(None)
            pace.finish(None)
        self.assertEqual(pace.metrics(),dict(measured=12,seconds=12))
