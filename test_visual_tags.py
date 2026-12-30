"""No network, model downloads or private media needed for the regression suite."""
from io import BytesIO
import threading
import unittest
from unittest.mock import patch,Mock

import asset_library
import duplicates
import media_catalog
import test_media_catalog
import visual_tags as tags
import volumes


class VisualTags(unittest.TestCase):
    def setUp(self):
        f = self.f = test_media_catalog.Catalog()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.root = f.root

    def search(self,query='',scope=''):
        return asset_library.search(self.root,query,scope=scope)

    def test_manual_and_automatic_independent(self):
        self.f.build()
        media_catalog.annotate(self.root,media_catalog.search(self.root)[2],'tags','Stage')
        engine = Mock(return_value=['helmet','cosplay'])
        with patch.object(volumes,'online',return_value={}):
            tags.analyze(self.root,str,None,engine)
            tags.analyze(self.root,str,None,engine)
            engine.assert_called_once_with(b'preview')
            self.assertEqual(self.search('helmet tag:stage','Offline only')[0],1)
            self.assertEqual(self.search('tag:helmet')[0],0)
            item = self.search('visual:HELMET')[-1][0]['locations'][0]
            tags.review(self.root,item,['helmet'])
            with self.assertRaises(ValueError): tags.review(self.root,item,[])
            self.assertEqual(self.search('visual:helmet')[0],0)
            self.assertEqual(self.search('helmet')[0],0)
            item = self.search('visual:cosplay tag:stage','With visual tags')[-1][0]['locations'][0]
            tags.review(self.root,item,[])
            self.assertEqual(self.search('visual:helmet')[0],1)
        self.assertEqual(self.f.path.read_bytes(),self.f.original)

    def test_version_change(self):
        self.f.build()
        tags.analyze(self.root,str,None,lambda _:['workshop'])
        self.assertEqual(self.search('visual:workshop')[0],1)
        self.f.path.write_bytes(b'new content')
        self.f.build()
        self.assertEqual(self.search('visual:workshop')[0],0)

    def test_cancel_and_resume(self):
        (self.f.folder/'other.mov').write_bytes(b'video')
        self.f.build()
        stop = threading.Event()
        def first(_):
            stop.set()
        with self.assertRaises(duplicates.Cancelled):
            tags.analyze(self.root,first,stop,lambda _:['workshop'])
        self.assertEqual(self.search('visual:workshop')[0],1)
        engine = Mock(return_value=['workshop'])
        tags.analyze(self.root,str,None,engine)
        self.assertEqual(engine.call_count,1)
        self.assertEqual(self.search('visual:workshop')[0],2)

    def test_abstain_and_retry(self):
        self.assertEqual(tags.choose({'':.26,'portrait':.265}),[])
        self.assertEqual(tags.choose({'':.1,'helmet':.19}),[])
        self.assertEqual(tags.choose({'':.1,'helmet':.31,'cosplay':.302,'forest':.25}),['helmet','cosplay'])
        self.f.build()
        self.assertIn('1 unreadable',tags.analyze(self.root,str,None,lambda _:None))
        self.assertIn('1 previews',tags.analyze(self.root,str,None,lambda _:[]))
        self.assertIn('No new',tags.analyze(self.root,str,None,setup=self.fail))
        self.assertEqual(self.search(scope='With visual tags')[0],0)

    def test_no_previews_no_setup(self):
        self.f.build(None)
        self.assertIn('No new',tags.analyze(self.root,str,None,setup=self.fail))

    def test_download_validation(self):
        folder = self.root/'model'
        with patch.object(tags,'FILES',{'test':(3,tags.sha256(b'abc').hexdigest())}), \
             patch.object(tags,'urlopen',side_effect=[BytesIO(b'bad'),BytesIO(b'abc')]) as request:
            with self.assertRaises(ValueError): tags.prepare(folder,str,None)
            self.assertEqual(list(folder.iterdir()),[])
            tags.prepare(folder,str,None)
            tags.prepare(folder,str,None)
            self.assertEqual(request.call_count,2)
            self.assertEqual((folder/'test').read_bytes(),b'abc')
