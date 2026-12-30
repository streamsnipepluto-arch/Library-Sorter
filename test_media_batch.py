"""Disposable video batches with simulated drive removal and remounting."""
import threading
import unittest
from unittest.mock import patch

import asset_library
import duplicates
import media_batch as batch
import test_camera_import
import test_scene_tags


class Batch(unittest.TestCase):
    def setUp(self):
        self.f = f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.directory = f.root
        self.job = batch.choose(f.card)
        self.a = f.card/'a.mp4'
        self.b = f.folder/'b.MOV'
        self.a.write_bytes(b'a')
        self.b.write_bytes(b'b')
        self.seen = []
        self.models = 0

    def setup_model(self,*args):
        self.models += 1
        return lambda picture:[picture.decode()]

    def decode(self,item,*args,**kwargs):
        self.seen.append(item['rel'])
        return test_scene_tags.decode(item,*args,**kwargs)

    def execute(self,previous=None,decode=None,stop=None,**kwargs):
        return batch.run(self.directory,previous or self.job,previous,str,stop,self.setup_model,
                         decode or self.decode,**kwargs)

    def test_watch_policy_and_stop(self):
        job = self.execute()
        self.assertFalse(batch.due(job,100))
        on = batch.set_watch(self.directory,job,True)
        self.assertTrue(batch.due(batch.read(self.directory),100))
        with self.assertRaises(ValueError): batch.set_watch(self.directory,job,False)
        for state in ('stopped','attention'):
            self.assertFalse(batch.due(dict(on,state=state),100))
        with patch('workload_schedule.idle_enough',return_value=False):
            import operations
            control = operations.ScanControl()
            control.gate = batch.WatchGate()
            waiting = self.execute(on,stop=control,watch_pass=True)
        self.assertEqual(waiting['state'],'waiting')
        off = batch.set_watch(self.directory,waiting,False)
        self.assertEqual(off['state'],'stopped')
        self.assertFalse(batch.due(off,100))

    def test_watch_incremental_and_review(self):
        import os
        job = batch.set_watch(self.directory,self.execute(),True)
        self.a.write_bytes(b'new content')
        os.utime(self.a,(1600000000,1600000000))
        recent = self.f.folder/'incoming.mp4'
        recent.write_bytes(b'in progress')
        def bad(*args,**kwargs):
            raise ValueError('invalid clip')
        first = self.execute(job,decode=bad,watch_pass=True)
        self.assertEqual((first['failed'],first['deferred'],first['reused']),(1,1,1),first)
        self.assertFalse(batch.due(first,first['due']-1))
        self.assertTrue(batch.due(first,first['due']))
        os.utime(recent,(1600000000,1600000000))
        second = self.execute(first,watch_pass=True)
        self.assertEqual((second['failed'],second['new'],second['reused']),(1,1,1),second)
        manual = self.execute(second)
        self.assertEqual((manual['failed'],manual['new'],manual['reused']),(0,1,2))

    def test_watch_pressure_yields(self):
        now = [0]
        gate = batch.WatchGate(lambda:now[0])
        with patch('workload_schedule.idle_enough',return_value=True),patch('workload_schedule.Sensors') as sensors:
            sensors.return_value.read.return_value = {'CPU':95}
            with self.assertRaisesRegex(batch.YieldToUser,'CPU'):
                gate.check(lambda:False,lambda dt:now.__setitem__(0,now[0]+dt))
            sensors.return_value.close.assert_called_once()

    def test_multiple_folder_priority_age_offline_and_pause(self):
        one = batch.add_watch(self.directory,self.f.card,'Low',5)
        folder = self.f.mounts['studio']/'DCIM'
        folder.mkdir()
        two = batch.add_watch(self.directory,folder,'High',60)
        jobs = batch.watches(self.directory)
        self.assertIsNone(batch.read(self.directory))
        now = two['queued']
        self.assertEqual(batch.next_watch(jobs,self.f.mounts,now),two)
        self.assertEqual(batch.next_watch(jobs,{'card':1},now),one)
        old = dict(one,queued=now-1900)
        self.assertEqual(batch.next_watch([two,old],self.f.mounts,now),old)
        paused = batch.change_watch(self.directory,two,'pause')
        self.assertEqual(batch.next_watch(batch.watches(self.directory),self.f.mounts,now),one)
        with self.assertRaises(ValueError): batch.change_watch(self.directory,two,'remove')
        batch.change_watch(self.directory,paused,'resume')
        self.assertFalse(batch.watches(self.directory)[1]['paused'])

    def test_previous_watch_survives_manual_change(self):
        old = batch.set_watch(self.directory,self.execute(),True)
        folder = self.f.mounts['studio']/'Footage'
        folder.mkdir()
        new = batch.run(self.directory,batch.choose(folder),old,str,None,self.setup_model,self.decode)
        self.assertEqual(batch.read(self.directory),new)
        self.assertEqual(batch.watches(self.directory),[old])
        run = self.execute(old,managed=True,watch_pass=True)
        self.assertEqual(run['reused'],2)
        self.assertEqual(batch.read(self.directory),new)
        changed = batch.change_watch(self.directory,run,'schedule','Low',60)
        self.assertEqual(changed['due'],changed['last']+3600)
        batch.forget(self.directory,new)
        self.assertEqual(batch.watches(self.directory),[changed])
        batch.change_watch(self.directory,changed,'remove')
        self.assertEqual(batch.watches(self.directory),[])
        self.assertTrue(self.a.exists())

    def test_watch_overlaps_and_corrupt_schedule(self):
        batch.add_watch(self.directory,self.f.folder)
        for path in [self.f.folder,self.f.card]:
            with self.assertRaises(ValueError): batch.add_watch(self.directory,path)
        sibling = self.f.folder.with_name('100CANON-B')
        sibling.mkdir()
        batch.add_watch(self.directory,sibling)
        mark = self.directory/batch.MARK
        mark.write_text('{"version":2,"folders":[null]}')
        with self.assertRaises(ValueError): batch.add_watch(self.directory,self.f.card)
        self.assertEqual(mark.read_text(),'{"version":2,"folders":[null]}')

    def test_watch_stop_isolated(self):
        first = batch.add_watch(self.directory,self.f.card)
        folder = self.f.mounts['studio']/'Clips'
        folder.mkdir()
        second = batch.add_watch(self.directory,folder)
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled):
            self.execute(first,managed=True,watch_pass=True,stop=stop)
        jobs = batch.watches(self.directory)
        self.assertEqual(jobs[0]['state'],'stopped')
        self.assertEqual(batch.next_watch(jobs,self.f.mounts,second['queued']),second)
        self.assertEqual(self.execute(second,managed=True,watch_pass=True)['state'],'complete')
        self.assertEqual(batch.watches(self.directory)[0],jobs[0])

    def test_incremental(self):
        one = self.execute()
        self.assertEqual((one['state'],one['new'],self.models),('complete',2,1),one)
        two = self.execute(one)
        self.assertEqual((two['new'],two['reused'],self.models),(0,2,1))
        self.a.write_bytes(b'replacement')
        (self.f.folder/'extra.mkv').write_bytes(b'new')
        (self.f.folder/'unsupported.braw').touch()
        (self.f.card/'.ignore.mp4').touch()
        three = self.execute(two)
        self.assertEqual((three['total'],three['new'],three['reused'],three['failed']),(4,2,1,1))
        self.assertEqual(len(self.seen),4)
        self.assertIn('unsupported.braw',three['issues'][0])
        self.assertEqual(self.a.read_bytes(),b'replacement')
        batch.forget(self.directory,three)
        self.assertIsNone(batch.read(self.directory))
        self.assertEqual(asset_library.search(self.directory,'scene:flowers')[0],3)

    def test_stop_and_resume(self):
        stop = threading.Event()
        def interrupt(*a,**kw):
            if self.seen: stop.set()
            return self.decode(*a,**kw)
        with self.assertRaises(duplicates.Cancelled): self.execute(decode=interrupt,stop=stop)
        job = batch.read(self.directory)
        self.assertEqual((job['state'],job['new']),('stopped',1))
        result = self.execute(job)
        self.assertEqual((result['new'],result['reused']),(1,1))
        self.assertEqual(self.seen[1],self.seen[2])
        self.assertNotEqual(self.seen[0],self.seen[2])

    def test_exit_resume_policy(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): self.execute(stop=stop,closing_app=lambda:True)
        saved = batch.read(self.directory)
        self.assertEqual(saved['state'],'running')
        batch.forget(self.directory,saved)
        self.job['auto'] = False
        with self.assertRaises(duplicates.Cancelled): self.execute(stop=stop,closing_app=lambda:True)
        self.assertEqual(batch.read(self.directory)['state'],'stopped')

    def test_disconnect_remap(self):
        def remove(*a,**kw):
            if self.seen: self.f.mounts.pop('card')
            return self.decode(*a,**kw)
        job = self.execute(decode=remove)
        self.assertEqual((job['state'],job['new']),('waiting',1))
        root = self.f.card.parent
        self.f.mounts['wrong'] = root
        self.assertEqual(self.execute(job)['state'],'waiting')
        self.f.mounts.pop('wrong')
        new = root.with_name('mounted')
        root.rename(new)
        self.f.mounts['card'] = new
        final = self.execute(batch.read(self.directory))
        self.assertEqual((final['state'],final['reused'],final['new']),('complete',1,1),final)
        self.assertEqual(final['path'],str(new/'DCIM'))

    def test_replaced_root_and_stale_job(self):
        self.f.card.rename(self.f.card.with_name('old'))
        self.f.card.mkdir()
        self.a.touch()
        job = self.execute()
        self.assertEqual(job['state'],'attention')
        self.assertFalse(self.seen)
        with self.assertRaises(ValueError): self.execute()
        with self.assertRaises(ValueError): batch.forget(self.directory,self.job)

    def test_errors_isolated_and_no_sibling(self):
        sibling = self.f.card.with_name('DCIM-other')
        sibling.mkdir()
        (sibling/'excluded.mp4').touch()
        batch.archive_index.index_folder(self.directory,sibling,batch.fs)
        def broken(item,*args,**kw):
            if item['rel'].endswith('a.mp4'): return dict(error='Bad video')
            return self.decode(item,*args,**kw)
        job = self.execute(decode=broken)
        self.assertEqual((job['total'],job['new'],job['failed']),(2,1,1))
        self.assertIn('Bad video',job['issues'][0])
        self.assertEqual(self.execute(job)['reused'],1)

    def test_large_pagination(self):
        for i in range(202): (self.f.folder/f'clip_{i}.mp4').touch()
        with patch.object(batch.scene_tags,'scan') as scan:
            job = self.execute()
        self.assertEqual((job['total'],scan.call_count),(204,204))
        self.assertEqual(len({call.args[1]['rel'] for call in scan.call_args_list}),204)
