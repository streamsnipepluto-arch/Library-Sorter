"""Search and edit disconnected media records on disposable volumes."""
from pathlib import Path
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import archive_index
import duplicates
import media_catalog as catalog
import media_ratings
import sorter as fs
from test_media_metadata import segment
import volumes


class Catalog(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root/'Media'
        self.folder.mkdir()
        self.path = self.folder/'Photo.JPG'
        self.original = b'\xff\xd8'+segment({271:'Canon',272:'EOS R50',0x9003:'2026:10:01 10:00:01'})+b'\xff\xd9'
        self.path.write_bytes(self.original)
        self.uid = volumes.key(self.path)[0]

    def build(self,decode=lambda *args:b'preview'):
        return catalog.cache_folder(self.root,self.folder,decode,str)

    def test_offline_search_and_tags(self):
        (self.folder/'mic.wav').write_bytes(b'audio')
        (self.folder/'readme.txt').touch()
        self.build()
        self.build(lambda *args:self.fail('decoded unchanged image twice'))
        total,_,items,_ = catalog.search(self.root)
        self.assertEqual(total,2)
        catalog.annotate(self.root,items,'event','LA Comic Con')
        with patch.object(volumes,'online',return_value={}):
            catalog.annotate(self.root,items,'tags','Crowd, Stage, Stage')
            total,_,matches,events = catalog.search(self.root,'canon r50 STAGE 2026','Photos','Offline',event='LA Comic Con')
            self.assertEqual((total,events),(1,['LA Comic Con']))
            self.assertEqual(matches[0]['tags'],'Crowd, Stage')
            self.assertEqual(matches[0]['jpeg'],b'preview')
            self.assertIsNone(matches[0]['mount'])
            self.assertEqual(catalog.search(self.root,state='Online')[0],0)
            catalog.clear(self.root)
            self.assertIsNone(catalog.search(self.root,'stage','Photos')[2][0]['jpeg'])
        self.assertEqual(self.path.read_bytes(),self.original)

    def test_rating_and_replacement(self):
        self.build()
        row = fs.Row(self.path,self.folder,fs.stamp(self.path),'','',volume=self.uid)
        media_ratings.save(self.root,row,stars=5,flag='Pick')
        items = catalog.search(self.root,minimum=4,flag='Pick')[2]
        self.assertEqual(len(items),1)
        catalog.annotate(self.root,items,'tags','selected')
        self.path.write_bytes(b'different')
        self.build(None)
        self.assertEqual(catalog.search(self.root,minimum=1)[0],0)
        self.assertEqual(catalog.search(self.root,'selected')[0],0)
        self.assertIsNone(catalog.search(self.root)[2][0]['jpeg'])
        with self.assertRaises(ValueError): catalog.annotate(self.root,items,'event','stale')
        self.path.unlink()
        self.build()
        self.assertEqual(catalog.search(self.root)[0],0)

    def test_archive_paging_limits_and_cancel(self):
        for i in range(catalog.PAGE): (self.folder/f'clip{i}.mov').touch()
        archive_index.index_folder(self.root,self.folder,fs)
        self.assertEqual(len(catalog.search(self.root,page=1)[2]),1)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(duplicates.Cancelled):
            catalog.cache_folder(self.root,self.folder,None,str,cancel)
        with patch.object(catalog,'CACHE_LIMIT',1): self.build()
        self.assertEqual(catalog.search(self.root,kind='Video')[0],catalog.PAGE)
        self.assertIsNone(catalog.search(self.root,kind='Photos')[2][0]['jpeg'])
