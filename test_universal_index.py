"""Disposable local trees only. Never enumerate actual PC volumes."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import os
import stat
import tempfile
import threading
import unittest

import duplicates
import sorter
import universal_index as index


class IndexTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.root=self.base/'drive'
        self.root.mkdir()
        self.mounts={'a':self.root}
        for name,side in [('online',lambda:dict(self.mounts)),
                          ('identify',lambda path:next(k for k,v in self.mounts.items() if v==path))]:
            ctx=patch.object(index.volumes,name,side_effect=side)
            ctx.start()
            self.addCleanup(ctx.stop)

    def scan(self,cancel=None):
        index.scan(self.base,lambda _:None,cancel,sorter.project_reason)
        return index.drives(self.base)[0]

    def read(self,rel='.',uid='a'):
        return {r['name']:r for r in index.page(self.base,uid,rel)}

    def test_full_tree_without_opening_files(self):
        project=self.root/'Windows'/'VFX'
        project.mkdir(parents=True)
        (project/'scene.blend').write_bytes(b'ab')
        (project/'texture.unknown').write_bytes(b'xyz')
        (self.root/'Empty').mkdir()
        (self.root/'.hidden').touch()
        with patch.object(Path,'open',side_effect=AssertionError),patch.object(sorter,'scan',side_effect=AssertionError):
            d=self.scan()
        self.assertEqual((d['files'],d['folders'],d['size'],d['issues']),(3,3,5,0))
        self.assertEqual(self.read()['Empty']['files'],0)
        self.assertEqual(self.read()['Windows']['size'],5)
        self.assertTrue(self.read('Windows')['VFX']['project'])
        self.assertEqual(set(self.read(project.relative_to(self.root))),{'scene.blend','texture.unknown'})

    def test_incremental_edit_delete_rename_and_type_change(self):
        sub=self.root/'Sub'
        sub.mkdir()
        f=sub/'sample'
        f.write_bytes(b'a')
        # Fix both clocks after creating the child, before testing exact reuse.
        for path in (f,sub): os.utime(path,(1700000000,1700000000))
        self.scan()
        def metadata():
            return [dict(self.read()['Sub']),dict(self.read('Sub')['sample'])]
        before=metadata()
        reused=self.scan()['reused']
        self.assertEqual(reused,2,f'Before {before!r}, after {metadata()!r}')
        f.write_bytes(b'abcd')
        self.assertEqual(self.scan()['size'],4)
        sub.rename(self.root/'Changed')
        self.scan()
        self.assertFalse(self.read('Sub'))
        self.assertEqual(self.read('Changed')['sample']['size'],4)
        (self.root/'Changed'/'sample').unlink()
        (self.root/'Changed').rmdir()
        (self.root/'Changed').touch()
        self.assertEqual(self.scan()['folders'],0)
        self.assertFalse(self.read('Changed'))
        self.assertEqual(self.read()['Changed']['kind'],'File')

    def test_directory_and_file_timestamps_change_independently(self):
        sub=self.root/'Sub'
        sub.mkdir()
        f=sub/'sample'
        f.write_bytes(b'x')
        for path in (f,sub): os.utime(path,(1700000000,1700000000))
        self.scan()
        os.utime(sub,(1700000100,1700000100))
        self.assertEqual(self.scan()['reused'],1)
        self.assertEqual(self.read()['Sub']['modified'],sub.stat().st_mtime_ns)
        os.utime(f,(1700000200,1700000200))
        os.utime(sub,(1700000100,1700000100))
        self.assertEqual(self.scan()['reused'],1)
        self.assertEqual(self.read('Sub')['sample']['modified'],f.stat().st_mtime_ns)

    def test_cancel_and_drive_swap_keep_saved_state(self):
        (self.root/'original').touch()
        self.scan()
        (self.root/'new').touch()
        event=threading.Event()
        def swap(root):
            event.set()
            return 'a'
        with patch.object(index.volumes,'identify',side_effect=swap):
            with self.assertRaises(duplicates.Cancelled): self.scan(event)
        with patch.object(index.volumes,'identify',return_value='wrong'):
            with self.assertRaises(ValueError): self.scan()
        self.assertEqual(set(self.read()),{'original'})

    def test_offline_and_reassigned_mount(self):
        (self.root/'original').touch()
        self.scan()
        (self.root/'original').unlink()
        (self.root/'replacement').touch()
        self.mounts={'b':self.root}
        self.scan()
        self.assertEqual(set(self.read()),{'original'})
        self.assertEqual(set(self.read(uid='b')),{'replacement'})
        self.assertEqual(len(index.drives(self.base)),2)

    def test_access_denied_is_visible_and_stale_children_removed(self):
        sub=self.root/'secret'
        sub.mkdir()
        (sub/'old').touch()
        self.scan()
        original=os.scandir
        def restricted(path):
            if path==sub: raise PermissionError('Access denied')
            return original(path)
        with patch.object(os,'scandir',side_effect=restricted):
            self.assertEqual(self.scan()['issues'],1)
        self.assertFalse(self.read('secret'))
        self.assertIn('Access denied',index.page(self.base,'a','.',issues=True)[0]['issue'])

    def test_reparse_and_link_policy(self):
        for mode,attr in [(stat.S_IFDIR,stat.FILE_ATTRIBUTE_REPARSE_POINT),(stat.S_IFLNK,0)]:
            obj=SimpleNamespace(st_mode=mode,st_file_attributes=attr,st_dev=1)
            self.assertIn('not followed',index.blocked(obj,1))

    def test_denied_root_keeps_snapshot_and_other_drives_update(self):
        (self.root/'original').touch()
        self.scan()
        second=self.base/'other'
        second.mkdir()
        (second/'test.obj').touch()
        self.mounts['second']=second
        original=os.scandir
        def restricted(path):
            if path==self.root: raise PermissionError('Denied')
            return original(path)
        with patch.object(os,'scandir',side_effect=restricted):
            skipped=index.scan(self.base,lambda _:None)
        self.assertEqual(len(skipped),1)
        self.assertEqual(set(self.read()),{'original'})
        self.assertEqual(set(self.read(uid='second')),{'test.obj'})

    def test_paging_and_empty_drive(self):
        self.assertEqual(self.scan()['files'],0)
        for i in range(index.PAGE+4): (self.root/str(i)).touch()
        self.scan()
        first=index.page(self.base,'a','.')
        second=index.page(self.base,'a','.',index.PAGE)
        self.assertEqual(len(first),index.PAGE+1)
        self.assertEqual(len(second),4)
        self.assertEqual(first[-1]['name'],second[0]['name'])

    def test_batch_edges_deleted_ranges_and_project_markers(self):
        with patch.object(index,'BATCH',4):
            folder=self.root/'wide'
            folder.mkdir()
            for i in range(20): (folder/f'{i:02}.raw').write_bytes(b'abc')
            (folder/'00.xmp').touch()
            (folder/'99.blend').touch()
            self.scan()
            self.assertEqual(self.scan()['reused'],23)
            for i in range(1,17): (folder/f'{i:02}.raw').unlink()
            self.assertEqual(self.scan()['files'],6)
            self.assertEqual(len(self.read('wide')),6)
            self.assertEqual(self.scan()['reused'],7)
            self.assertTrue(self.read()['wide']['project'])

    def test_cancel_during_reconcile_rolls_back_flushed_batches(self):
        for i in range(15): (self.root/str(i)).touch()
        self.scan()
        (self.root/'1').unlink()
        (self.root/'new').touch()
        event=threading.Event()
        def stop(msg):
            if 'Reconciling' in msg: event.set()
        with patch.object(index,'BATCH',3),self.assertRaises(duplicates.Cancelled):
            index.scan(self.base,stop,event)
        self.assertEqual(set(self.read()),{str(i) for i in range(15)})
