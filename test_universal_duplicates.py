"""Private trees with simulated mount identities. No real volume enumeration."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import scan_jobs
import deep_storage
import duplicates
import sorter
import universal_duplicates as ud
import universal_index
import volumes


class WholeDuplicates(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p=Path(tmp.name)
        self.a=p/'a'
        self.b=p/'b'
        self.logs=p/'reports'
        self.mounts={'private-a':self.a,'private-b':self.b}
        for d in (self.a,self.b,self.logs): d.mkdir()
        for cm in [patch.object(volumes,'online',side_effect=lambda:dict(self.mounts)),
                   patch.object(volumes,'identify',side_effect=lambda r:next(k for k,v in self.mounts.items() if r==v))]:
            cm.start()
            self.addCleanup(cm.stop)

    def make(self,root,rel,content=b'hello'):
        path=root/rel
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(content)
        return path

    def index(self):
        universal_index.scan(self.logs,lambda _:None,project=sorter.project_reason)

    def scan(self,**kwargs):
        return ud.scan(self.logs,sorter,**kwargs)

    def test_inventory_restart_preserves_published_index_and_completed_drive(self):
        self.index()
        self.make(self.a,'first')
        self.make(self.b,'second')
        stop=threading.Event()
        def progress(msg):
            if msg.startswith('Indexing '+str(self.b)): stop.set()
        with self.assertRaises(duplicates.Cancelled):
            scan_jobs.run(self.logs,sorter,progress,stop,'index')
        job=scan_jobs.read(self.logs)
        self.assertEqual(job['completed'],['private-a'])
        self.assertEqual(sum(d['files'] for d in universal_index.drives(self.logs)),0)
        stop.clear()
        del self.mounts['private-b']
        with self.assertRaisesRegex(ValueError,'Drives'):
            scan_jobs.run(self.logs,sorter,progress,stop,'index',resume=job)
        self.mounts['private-b']=self.b
        messages=[]
        scan_jobs.run(self.logs,sorter,messages.append,stop,'index',resume=job)
        self.assertFalse(any(m.startswith('Indexing '+str(self.a)) for m in messages))
        self.assertEqual(sum(d['files'] for d in universal_index.drives(self.logs)),2)
        self.assertIsNone(scan_jobs.read(self.logs))

    def test_comparison_restart_flushes_tail_and_rechecks_metadata(self):
        for name in ('a','b','c','d'): self.make(self.a,name)
        self.index()
        before=self.scan(mode='Directory')
        stop=threading.Event()
        real=ud.Run.fingerprint
        seen=[]
        def interrupt(run,uid,path,expected=None):
            result=real(run,uid,path,expected)
            seen.append(path)
            if len(seen)==2: stop.set()
            return result
        with patch.object(ud.Run,'fingerprint',interrupt),self.assertRaises(duplicates.Cancelled):
            scan_jobs.run(self.logs,sorter,lambda _:None,stop,'compare',('File',0,False))
        self.assertEqual(ud.summary(self.logs),before)
        job=scan_jobs.read(self.logs)
        self.assertEqual(job['args'],['File',0,False])
        seen[0].write_bytes(b'changed')
        stop.clear()
        result=scan_jobs.run(self.logs,sorter,lambda _:None,stop,'compare',resume=job)
        self.assertEqual(result['counts']['cached'],1)
        self.assertEqual(result['counts']['hashed'],2)
        self.assertEqual(result['verified'],0)
        self.assertIsNone(scan_jobs.read(self.logs))

    def test_bad_scan_never_executes_or_replaces_results(self):
        self.index()
        scan_jobs.write(self.logs,dict(kind='move',version=1,args=[]))
        self.assertEqual(scan_jobs.read(self.logs),{})
        with self.assertRaises(ValueError):
            scan_jobs.run(self.logs,sorter,print,None,'index',resume={})
        scan_jobs.discard(self.logs,{})
        self.assertIsNone(scan_jobs.read(self.logs))
        self.assertEqual(len(universal_index.drives(self.logs)),2)

    def test_real_scan_pauses_resumes_and_cancels_without_replacing_results(self):
        from operations import ScanControl
        from concurrent.futures import ThreadPoolExecutor
        self.make(self.a,'first/file')
        self.make(self.b,'second/file')
        self.index()
        with ThreadPoolExecutor(max_workers=1) as pool:
            for cancel in (False,True):
                gate=ScanControl()
                gate.toggle()
                future=pool.submit(self.scan,cancel=gate,fresh=True)
                try:
                    self.assertTrue(gate.waiting.wait(3))
                    self.assertFalse(future.done())
                    if cancel:
                        gate.set()
                        with self.assertRaises(duplicates.Cancelled):
                            future.result(timeout=5)
                        self.assertEqual(ud.summary(self.logs),saved)
                    else:
                        gate.toggle()
                        saved=future.result(timeout=5)
                        self.assertEqual(saved['verified'],5)
                finally:
                    gate.set()

    def test_cross_volume_cache_and_rehash(self):
        self.make(self.a,'secretOne/file.mov')
        self.make(self.b,'secretTwo/file.mov')
        self.make(self.b,'different',b'other')
        self.make(self.b,'unique',b'much longer')
        self.index()
        first=self.scan()
        self.assertEqual(first['groups'],{'File':1,'Directory':1})
        self.assertEqual(first['verified'],5)
        self.assertEqual(first['counts']['read'],15)
        row=ud.groups(self.logs,'File')[0]
        self.assertEqual(row['drives'],2)
        self.assertEqual(len(ud.paths(self.logs,row)),2)
        raw=ud.share(self.logs)
        for sensitive in ('private-a','secretOne','secretTwo','file.mov',row['digest']):
            self.assertNotIn(sensitive,raw)
        cached=self.scan()
        self.assertEqual(cached['counts']['cached'],3)
        self.assertEqual(cached['verified'],0)
        self.assertEqual(ud.groups(self.logs,'Directory')[0]['cached'],1)
        self.assertEqual(self.scan(fresh=True)['verified'],5)

    def test_different_bytes_and_stale_index(self):
        self.make(self.a,'first/file',b'1234')
        p=self.make(self.b,'second/file',b'5678')
        self.index()
        self.assertFalse(self.scan()['groups'])
        p.write_bytes(b'12')
        result=self.scan()
        self.assertFalse(result['groups'])
        self.assertTrue(result['skipped'])

    def test_structure_and_empty_folders_matter(self):
        self.make(self.a,'first/doc')
        self.make(self.b,'second/doc')
        (self.b/'second'/'empty').mkdir()
        self.make(self.b,'third/renamed')
        self.index()
        self.assertEqual(self.scan()['groups'],{'File':1})
        self.assertEqual(self.scan(mode='Directory')['groups'],{})

    def test_focused_project_and_unrelated_pair(self):
        for root,folder,content in [(self.a,'privateProject',b'one'),(self.b,'other',b'one'),
                                    (self.a,'third',b'two'),(self.b,'fourth',b'two')]:
            self.make(root,folder+'/scene.blend',content)
        self.index()
        focus=deep_storage.Entry('private-a','.','privateProject','Directory',3,1,True,'Folder')
        result=self.scan(focus=focus,fresh=True)
        self.assertEqual(result['groups'],{'Directory':1})
        row=ud.groups(self.logs,'Directory')[0]
        self.assertEqual(row['guard'],'Project')
        self.assertEqual(row['copies'],2)
        self.assertEqual(self.scan(fresh=True)['verified'],0)

    def test_focus_unreadable_and_missing(self):
        self.make(self.a,'Big/scene')
        self.make(self.b,'Other/scene')
        self.index()
        focus=deep_storage.Entry('private-a','.','Big','Directory',5,1,False,'Folder')
        (self.a/'Big'/'scene').unlink()
        with self.assertRaisesRegex(ValueError,'Selected folder could not be verified'):
            self.scan(focus=focus)
        self.index()
        with self.assertRaisesRegex(ValueError,'selected folder changed'):
            self.scan(focus=focus)

    def test_stale_cache_is_rehashed_after_size_change(self):
        self.make(self.a,'first')
        p=self.make(self.b,'second')
        self.index()
        self.scan()
        p.write_bytes(b'changed')
        self.make(self.a,'third',b'changed')
        self.index()
        data=self.scan()
        self.assertEqual(data['counts']['hashed'],2)
        self.assertEqual(data['verified'],7)

    def test_backup_guard_and_threshold(self):
        self.make(self.a,'Original/file')
        self.make(self.b,'Backups/file')
        self.index()
        self.assertFalse(self.scan(minimum=6)['groups'])
        data=self.scan(mode='File')
        self.assertEqual(data['extra'],5)
        self.assertEqual(data['verified'],0)
        self.assertEqual(ud.groups(self.logs,'File')[0]['guard'],'Backup')

    def test_cancel_and_drive_change_preserve_last_results(self):
        self.make(self.a,'one')
        self.make(self.b,'two')
        self.index()
        old=self.scan()
        event=threading.Event()
        def cancel(msg): event.set()
        with self.assertRaises(duplicates.Cancelled): self.scan(cancel=event,notify=cancel)
        self.assertEqual(old,ud.summary(self.logs))
        with patch.object(volumes,'online',side_effect=[dict(self.mounts),{}]):
            with self.assertRaises(ValueError): self.scan()
        self.assertEqual(old,ud.summary(self.logs))
        del self.mounts['private-b']
        offline=self.scan()
        self.assertEqual(offline['offline'],1)
        self.assertFalse(offline['groups'])

    def test_changes_before_recheck(self):
        self.make(self.a,'first/a')
        p=self.make(self.b,'second/a')
        self.index()
        def change(msg):
            if msg.startswith('Rechecking'): p.write_bytes(b'modified')
        result=self.scan(notify=change)
        self.assertFalse(result['groups'])
        self.assertTrue(result['skipped'])

    def test_excluded_child_prevents_whole_tree_match(self):
        self.make(self.a,'first/a')
        self.make(self.b,'second/a')
        self.index()
        with patch.object(sorter,'unsafe',side_effect=lambda s:s.st_size==5):
            data=self.scan()
        self.assertFalse(data['groups'])
        self.assertTrue(data['skipped'])

    def test_hard_links_are_excluded(self):
        p=self.make(self.a,'one')
        try: os.link(p,self.a/'two')
        except OSError as ex:
            self.skipTest(f'Hard links unavailable: {ex}')
        self.index()
        data=self.scan()
        self.assertFalse(data['groups'])
        self.assertEqual(sum(data['skipped'].values()),2)

    def test_duplicate_groups_page_without_double_counting(self):
        for i in range(55):
            self.make(self.a,'Folder/'+str(i),str(i).encode())
            self.make(self.b,'Folder/'+str(i),str(i).encode())
        self.index()
        data=self.scan()
        self.assertEqual(data['groups'],{'Directory':1,'File':55})
        self.assertEqual(data['extra'],sum(len(str(i)) for i in range(55)))
        self.assertEqual(len(ud.groups(self.logs,'File',50)),5)

    def test_final_phase_counts_and_cancel_before_publication(self):
        self.make(self.a,'one')
        self.make(self.b,'two')
        self.index()
        messages=[]
        saved=self.scan(notify=messages.append)
        self.assertEqual(saved['counts']['rechecked'],2)
        self.assertTrue(any('Grouping equal' in m for m in messages))
        event=threading.Event()
        def stop(msg):
            if 'Saving group paths' in msg: event.set()
        with self.assertRaises(duplicates.Cancelled): self.scan(notify=stop,cancel=event)
        self.assertEqual(ud.summary(self.logs),saved)
