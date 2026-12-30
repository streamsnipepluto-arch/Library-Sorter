"""Offline gallery, revision membership and fresh copy coverage on disposable media."""
import os
import threading
import unittest
from unittest.mock import patch

import asset_library as assets
import duplicates
import test_camera_import
import test_media_catalog
import test_production_projects
import volumes


class Library(unittest.TestCase):
    def fixture(self,cls):
        f = cls()
        f.setUp()
        self.addCleanup(f.doCleanups)
        return f

    def index(self,f):
        assets.media_identity.index(f.root,f.folder,volumes.key(f.folder),str,None)

    def test_offline_metadata_thumbnail_and_search(self):
        f = self.fixture(test_media_catalog.Catalog)
        self.index(f)
        f.build()
        assets.media_catalog.annotate(f.root,assets.media_catalog.search(f.root)[2],'tags','Stage')
        with patch.object(volumes,'online',return_value={}):
            result = assets.search(f.root,'canon stage','Photos','Offline only')
            self.assertEqual(result[:3],(1,0,1))
            self.assertEqual(result[-1][0]['jpeg'],b'preview')
            self.assertIsNone(result[-1][0]['locations'][0]['mount'])

    def test_content_group_and_renamed_search(self):
        f = self.fixture(test_media_catalog.Catalog)
        other = f.folder/'renamed.jpg'
        other.write_bytes(f.original)
        self.index(f)
        grouped = assets.search(f.root,'renamed',scope='Multiple locations')
        self.assertEqual(grouped[:2],(1,1))
        self.assertEqual(len(grouped[-1][0]['locations']),2)
        self.assertEqual(assets.search(f.root,assets.fs.digest(other).hex())[0],1)
        other.write_bytes(b'new')
        self.index(f)
        self.assertEqual(assets.search(f.root)[:2],(2,0))

    def test_project_versions_are_exact(self):
        f = self.fixture(test_production_projects.Projects)
        assets.projects.save(f.root,'Studio Cut',f.data)
        self.assertEqual(assets.search(f.root,'Studio Cut',scope='In projects')[0],2)
        (f.root/'A.mov').write_bytes(b'updated')
        assets.archive.index_folder(f.root,f.root,assets.fs)
        result = assets.search(f.root,kind='Video')
        self.assertEqual(result[0],2)
        self.assertEqual(sum(bool(i['locations'][0]['projects']) for i in result[-1]),1)
        self.assertEqual(assets.search(f.root,kind='Audio')[0],1)

    def test_receipts_and_disk_verification(self):
        f = self.fixture(test_camera_import.Camera)
        f.run_plan(f.plan())
        result = assets.search(f.root)
        self.assertEqual(result[:2],(1,1))
        item = result[-1][0]
        self.assertEqual(len(item['events']),2)
        with patch.object(assets.card_readiness,'disks',return_value=dict(studio=1,archive=1)):
            self.assertIn('Separate copies unconfirmed',assets.verify(f.root,item,str,None))
        with patch.object(assets.card_readiness,'disks',return_value=dict(studio=1,archive=2)):
            self.assertIn('Separate disks confirmed',assets.verify(f.root,item,str,None))
            target = f.plan().matches[0].dst
            before = target.stat()
            target.write_bytes(b'x'*before.st_size)
            os.utime(target,ns=(before.st_atime_ns,before.st_mtime_ns))
            report = assets.verify(f.root,item,str,None)
            self.assertIn('Separate copies unconfirmed',report)
            self.assertIn('Content mismatch',report)

    def test_no_hash_and_pagination(self):
        f = self.fixture(test_media_catalog.Catalog)
        for i in range(assets.PAGE): (f.folder/f'{i}.wav').write_bytes(b'audio')
        f.build(None)
        result = assets.search(f.root,scope='No hash',page=1)
        self.assertEqual((result[0],len(result[-1])),(assets.PAGE+1,1))
        with patch.object(assets.card_readiness,'disks',return_value={}):
            assets.verify(f.root,result[-1][0],str,None)
        self.assertEqual(assets.search(f.root,scope='No hash')[0],assets.PAGE)

    def test_stop(self):
        f = self.fixture(test_media_catalog.Catalog)
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): assets.search(f.root,stop=stop)

    def test_drive_remapped_during_check(self):
        f = self.fixture(test_camera_import.Camera)
        f.run_plan(f.plan())
        item = assets.search(f.root)[-1][0]
        with patch.object(assets.card_readiness,'disks',side_effect=[dict(studio=1,archive=2),dict(studio=1,archive=3)]):
            with self.assertRaises(ValueError): assets.verify(f.root,item,str,None)
