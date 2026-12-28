import threading
import unittest
from unittest.mock import patch

import destinations as dest
import discovery as d
import pipelines as pp
import receipts
import sorter as fs
import test_pipelines as fixtures
import weekly


class Discovery(unittest.TestCase):
    file=fixtures.PipelineTests.file
    prepare=fixtures.PipelineTests.prepare

    def setUp(self):
        fixtures.PipelineTests.setUp(self)
        self.rootdir=self.base/'My files'
        self.rootdir.mkdir()
        self.choice=self.paths[0]
        weekly.save(self.base,self.paths)

    def folder(self,name):
        path=self.rootdir/name
        path.mkdir(parents=True)
        return path

    def scan(self,mode=pp.WEEKLY):
        return d.scan(self.base,self.choice,self.rootdir,mode,fs,threading.Event())[0]

    def approve(self,items):
        d.approve(self.base,self.choice,pp.WEEKLY,items,fs)

    def test_discover_select_and_file(self):
        photos=self.folder('05_Media/01_Photography')
        course=self.folder('College/CS_140')
        self.folder('Berserk Studios')
        self.folder('Web Development')
        rows=self.scan()
        self.assertEqual({i.link.phrase or i.link.kind for i in rows},
                         {'Photos','cs 140','berserk studios','web development'})
        self.assertFalse(dest.read(self.base))
        self.approve([i for i in rows if i.path in (photos,course)])
        self.assertEqual(len(self.scan()),2)
        photo=self.file('IMG.jpg')
        hw=self.file('CS140_hw2.pdf',b'homework')
        planned=self.prepare()
        self.assertEqual({r.src:r.dst for r in planned},{photo:photos/photo.name,hw:course/hw.name})
        with receipts.Receipt(self.base,'COPY') as journal:
            for r in planned:
                self.assertTrue(r.checked)
                self.assertEqual(fs.transfer(r,False,journal),'Verified copy')
        self.assertFalse(self.prepare())

    def test_competing_folders_and_saved_match(self):
        self.folder('A/Videos')
        self.folder('B/Videography')
        picks=self.scan()
        self.assertEqual(len(picks),2)
        with self.assertRaises(ValueError):
            self.approve(picks)
        self.assertFalse(dest.read(self.base))
        self.approve(picks[:1])
        self.assertFalse(self.scan())
        self.assertEqual(dest.read(self.base),[picks[0].link])

    def test_atomic_save_on_concurrent_edit(self):
        self.folder('Images')
        self.folder('Audio')
        rows=self.scan()
        self.approve(rows[-1:])
        with self.assertRaises(ValueError):
            self.approve(rows)
        self.assertEqual(dest.read(self.base),[rows[-1].link])

    def test_folder_replaced_and_pipeline_changed(self):
        pics=self.folder('Photos')
        picks=self.scan()
        pics.rename(self.rootdir/'Old')
        pics.mkdir()
        with self.assertRaises(ValueError):
            self.approve(picks)
        picks=self.scan()
        pp.save(self.base,self.paths,pp.PHONE)
        with self.assertRaises(ValueError):
            self.approve(picks)
        self.assertFalse(dest.read(self.base))

    def test_extension_evidence_without_opening_files(self):
        gallery=self.folder('Favorites')
        for i in range(4):
            (gallery/f'IMG_{i}.JPG').write_bytes(b'image')
        (gallery/'note.txt').touch()
        with patch('builtins.open',side_effect=AssertionError('read content')):
            item,=self.scan()
        self.assertIn('4 of 5',item.reason)
        self.assertEqual(item.link.kind,'Photos')
        (gallery/'note2.txt').touch()
        self.assertFalse(self.scan())

    def test_project_protected_and_linked_folders(self):
        self.folder('repo/.git')
        self.folder('repo/Videos')
        self.folder('Animation/Photos')
        (self.rootdir/'Animation/scene.blend').touch()
        self.folder('Backups/Documents')
        self.folder('node_modules/Audio')
        try:
            (self.rootdir/'Images').symlink_to(self.base,target_is_directory=True)
        except OSError:
            pass
        self.assertFalse(self.scan())

    def test_limits_and_cancel(self):
        self.folder('A/B/Photos')
        stop=threading.Event()
        with patch.object(d,'DEPTH',1):
            rows,n,_,limited=d.scan(self.base,self.choice,self.rootdir,pp.WEEKLY,fs,stop)
            self.assertTrue(limited)
            self.assertFalse(rows)
        stop.set()
        with self.assertRaises(InterruptedError):
            d.scan(self.base,self.choice,self.rootdir,pp.WEEKLY,fs,stop)
        self.assertFalse(dest.read(self.base))

    def test_pipeline_filters(self):
        for name in ('Camera Imports','Phone','Archives','3D printing','3D models'):
            self.folder(name)
        self.assertEqual([i.link.kind for i in self.scan(pp.PHONE)],[dest.PHONES])
        for mode in (pp.EVENT,pp.INBOX):
            self.assertEqual([i.link.kind for i in self.scan(mode)],[dest.EVENTS])
        self.assertEqual({i.link.kind for i in self.scan(pp.CLEANUP)},{'Archives','3D printing','3D models'})
        self.assertFalse(self.scan(pp.REVIEW))

    def test_wrong_volume_and_source_ancestor(self):
        parent=self.folder('Documents')
        child=self.folder('Documents/Nested')
        weekly.save(self.base,[self.choice,fs.volumes.key(child)])
        self.assertFalse(self.scan())
        with patch.object(fs.volumes,'key',return_value=('wrong','Documents')),self.assertRaises(ValueError):
            self.scan()
