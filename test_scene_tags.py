"""Time sampling, file guards and corrections with disposable sources."""
import base64
import threading
import unittest
from unittest.mock import patch

import asset_library
import duplicates
import media_catalog
import scene_tags
import test_media_catalog
import video_analysis
import visual_tags
import volumes


def decode(item,progress,cancel,*,recognize):
    assert recognize
    return dict(count=2,duration=1,frames=[
        dict(at=i*.5,scene=i+1,jpeg=base64.b64encode(x).decode())
        for i,x in enumerate((b'flowers',b'architecture'))])


class Scenes(unittest.TestCase):
    def setUp(self):
        f = test_media_catalog.Catalog()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.root = f.root
        self.path = f.folder/'test.mp4'
        self.path.write_bytes(b'video')
        f.build()
        self.item = asset_library.search(self.root,kind='Video')[-1][0]['locations'][0]

    def scan(self,engine=lambda b:[b.decode()],stop=None):
        return scene_tags.scan(self.root,self.item,decode,engine,str,stop)

    def count(self,query):
        return asset_library.search(self.root,query)[0]

    def test_offline_search_edit_and_remove(self):
        visual_tags.analyze(self.root,str,None,lambda _:['flowers'])
        self.scan()
        with patch.object(volumes,'online',return_value={}):
            self.assertEqual(self.count('scene:flowers scene:architecture'),1)
            self.assertEqual(self.count('visual:architecture'),1)
            self.assertEqual(self.count('architecture'),1)
            self.assertEqual(self.count('tag:architecture'),0)
            self.assertEqual(self.count('scene:flowers -scene:architecture'),0)
            rev,data,images = scene_tags.load(self.root,self.item)
            self.assertEqual(len(images),2)
            data['frames'][1]['hidden'] = ['architecture']
            scene_tags.update(self.root,self.item,rev,data)
            self.assertEqual(self.count('scene:architecture'),0)
            self.assertEqual(self.count('scene:flowers'),1)
            with self.assertRaises(ValueError): scene_tags.update(self.root,self.item,rev,None)
            rev,data,_ = scene_tags.load(self.root,self.item)
            data['frames'][1]['hidden'] = []
            scene_tags.update(self.root,self.item,rev,data)
            self.assertEqual(self.count('scene:architecture'),1)
            scene_tags.update(self.root,self.item,scene_tags.load(self.root,self.item)[0],None)
            self.assertEqual(self.count('scene:flowers'),0)
            self.assertGreater(self.count('visual:flowers'),0)
        self.assertEqual(self.path.read_bytes(),b'video')

    def test_cancel_atomic(self):
        stop = threading.Event()
        def engine(frame):
            if frame==b'architecture': stop.set()
            return ['flowers']
        with self.assertRaises(duplicates.Cancelled): self.scan(engine,stop)
        self.assertEqual(self.count('scene:flowers'),0)

    def test_file_changed_before_commit(self):
        def engine(frame):
            self.path.write_bytes(b'changed')
            return ['helmet']
        with self.assertRaises(ValueError): self.scan(engine)
        self.assertEqual(self.count('scene:helmet'),0)

    def test_cache_limit_and_clear(self):
        with patch.object(scene_tags,'CACHE_LIMIT',0): self.scan()
        rev,_,pics = scene_tags.load(self.root,self.item)
        self.assertFalse(pics)
        scene_tags.update(self.root,self.item,rev,None)
        self.scan()
        media_catalog.clear(self.root)
        self.assertFalse(scene_tags.load(self.root,self.item)[2])
        self.assertEqual(self.count('scene:flowers'),1)

    def test_bound_and_tail(self):
        for n in (1,24,25,49,50000):
            pool = video_analysis.FramePool()
            for i in range(n): pool.add(i,i)
            points = [s for s,_ in pool.selected()]
            self.assertEqual(points,sorted(set(points)))
            self.assertEqual((points[0],points[-1]),(0,n-1))
            self.assertLessEqual(len(points),24)
