"""Deterministic retrieval, legacy scan upgrades and cleanup without model downloads."""
from contextlib import closing
import threading
import unittest
from unittest.mock import patch

import numpy as np
import asset_library
import duplicates
import media_catalog
import receipts
import scene_tags
import semantic_video as search
import test_media_catalog
import test_scene_tags
import volumes


class Model:
    def __init__(self):
        self.images = 0

    def encode(self,phrases):
        return np.eye(2,512,dtype=np.float32)[[int(q=='a tall tower') for q in phrases]]

    def image(self,picture):
        self.images += 1
        return self.encode(['a tall tower' if picture==b'architecture' else 'garden'])[0]

    def classify(self,picture):
        return [],self.image(picture)


class Retrieval(unittest.TestCase):
    def setUp(self):
        f = self.f = test_media_catalog.Catalog()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.root = f.root
        self.path = f.folder/'neutral.mp4'
        self.path.write_bytes(b'first')
        f.build()
        self.item = asset_library.search(self.root,kind='Video')[-1][0]['locations'][0]
        self.engine = Model()

    def scan(self,old=False,decode=test_scene_tags.decode):
        scene_tags.scan(self.root,self.item,decode,(lambda _:[]) if old else self.engine,str,None)

    def run_query(self,text='a tall tower',stop=None,**kwargs):
        return search.search(self.root,text,str,stop,encoder=self.engine,**kwargs)

    def test_offline_without_thumbnails_or_tags(self):
        self.scan()
        media_catalog.clear(self.root)
        with patch.object(volumes,'online',return_value={}):
            hits,n,count,missed = self.run_query()
            self.assertEqual((n,count,missed),(1,2,0))
            self.assertEqual(hits[0]['at'],.5)
            self.assertFalse(hits[0]['online'])
            self.assertIsNone(hits[0]['jpeg'])
            self.assertEqual(self.run_query('garden')[0][0]['at'],0)
            self.assertEqual(self.engine.images,2)

    def test_backfill_once_and_remove(self):
        self.scan(old=True)
        with patch.object(volumes,'online',return_value={}):
            self.assertEqual(self.run_query()[0][0]['jpeg'],b'architecture')
        rev,data,_ = scene_tags.load(self.root,self.item)
        scene_tags.update(self.root,self.item,rev,data)
        self.run_query()
        self.assertEqual(self.engine.images,2)
        scene_tags.update(self.root,self.item,scene_tags.load(self.root,self.item)[0],None)
        self.assertFalse(self.run_query()[0])
        with closing(receipts.connect(self.root)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM scene_vectors').fetchone()[0],0)

    def test_old_scan_without_frames(self):
        self.scan(old=True)
        media_catalog.clear(self.root)
        self.assertEqual(self.run_query(),([],0,0,1))

    def test_replacement(self):
        self.scan()
        self.path.write_bytes(b'replacement')
        self.f.build()
        self.assertFalse(self.run_query()[0])

    def test_cancellation_and_query_validation(self):
        self.scan(old=True)
        stop = threading.Event()
        def image(_):
            stop.set()
            return self.engine.encode(['garden'])[0]
        with patch.object(self.engine,'image',side_effect=image):
            with self.assertRaises(duplicates.Cancelled): self.run_query(stop=stop)
        self.assertEqual(self.run_query()[0][0]['at'],.5)
        self.assertEqual(self.engine.images,2)
        for q in ('  ','x'*513):
            with self.assertRaises(ValueError): self.run_query(q)

    def test_scene_diversity(self):
        def one(*args,**kwargs):
            data = test_scene_tags.decode(*args,**kwargs)
            data['frames'][1]['scene'] = 1
            return data
        self.scan(decode=one)
        hits = self.run_query()[0]
        self.assertEqual([h['index'] for h in hits],[1])
        self.assertEqual(len(self.run_query(all_frames=True)[0]),2)

    def test_across_clips(self):
        (self.f.folder/'second.mp4').write_bytes(b'second')
        self.f.build()
        for group in asset_library.search(self.root,kind='Video')[-1]:
            self.item = group['locations'][0]
            self.scan()
        hits,n,count,missed = self.run_query()
        self.assertEqual((n,count,missed),(2,4,0))
        self.assertEqual(len({h['rel'] for h in hits[:2]}),2)
        with patch.object(search,'LIMIT',1):
            self.assertEqual(self.run_query()[0],hits[:1])
