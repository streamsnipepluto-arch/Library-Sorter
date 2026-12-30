"""Notification parsing, stabilization, Windows delivery and targeted catalog passes."""
from contextlib import closing
import os
import struct
import time
import unittest
from unittest.mock import patch

import media_batch as batch
import receipts
import test_media_batch
import video_events as events


class Events(unittest.TestCase):
    def setUp(self):
        self.case = case = test_media_batch.Batch()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.root = case.f.card
        self.directory = case.directory
        self.queue = events.Pending()

    def sample(self,now,*changes):
        self.queue.feed(changes,batch.VIDEO)
        return self.queue.sample(self.root,self.directory,'card',now)

    def test_parser_and_exclusions(self):
        def record(action,name,last=False):
            raw = name.encode('utf-16-le')
            return struct.pack('<III',0 if last else 12+len(raw),action,len(raw))+raw
        data = record(4,'take.mov')+record(5,'été.mp4',True)
        self.assertEqual(events.parse(data),[(4,'take.mov'),(5,'été.mp4')])
        for raw in (b'',data[:-1],b'\0'*12):
            with self.assertRaises(ValueError): events.parse(raw)
        for path in ('../a.mp4','.tmp/a.mp4','~foo.mp4','OneDrive/a.mp4','x.txt','C:/x.mp4'):
            self.assertFalse(events.eligible(path,batch.VIDEO))

    def test_copy_with_preserved_timestamp(self):
        self.sample(0,(1,'a.mp4'))
        saved = self.case.a.stat().st_mtime_ns
        self.case.a.write_bytes(b'longer')
        os.utime(self.case.a,ns=(saved,saved))
        self.assertFalse(self.sample(20))
        self.assertFalse(self.sample(39))
        with patch.object(events,'available',return_value=False):
            self.assertFalse(self.sample(40))
        self.assertTrue(self.sample(41))
        self.assertFalse(self.sample(42,(3,'a.mp4')))
        self.assertTrue(self.sample(62))

    def test_targeted_rename_keeps_unrelated_clips_and_schedule(self):
        job = batch.add_watch(self.directory,self.root)
        initial = self.case.execute(job,managed=True)
        self.case.a.rename(self.root/'final.mp4')
        self.sample(0,(4,'a.mp4'),(5,'final.mp4'))
        ready = self.sample(21)
        self.assertEqual(len(ready),2)
        with patch.object(batch.archive_index,'index_folder',side_effect=AssertionError):
            result = self.case.execute(initial,managed=True,watch_pass=True,changes=ready)
        self.assertEqual((result['state'],result['total'],result['new']),('complete',1,1),result)
        self.assertEqual(initial['due'],result['due'])
        with closing(receipts.connect(self.directory)) as db:
            rows = {os.path.basename(r['rel']):r['missing'] for r in db.execute('SELECT * FROM catalog')}
        self.assertEqual((rows['a.mp4'],rows['final.mp4'],rows['b.MOV']),(1,0,0))

    def test_change_after_dispatch_and_stale_ack(self):
        initial = self.case.execute(batch.add_watch(self.directory,self.root),managed=True)
        path = self.root/'extra.mp4'
        path.write_bytes(b'one')
        self.sample(1,(1,path.name))
        ready = self.sample(23)
        path.write_bytes(b'new version')
        result = self.case.execute(initial,managed=True,watch_pass=True,changes=ready)
        self.assertEqual((result['skipped'],result['total']),(1,0),result)
        with patch.object(events.threading.Thread,'start'):
            monitor = events.Monitor(self.directory)
        monitor.readers['id'] = None,self.queue
        self.sample(24,(3,path.name))
        monitor.acknowledge('id',ready)
        self.assertTrue(self.sample(45))

    def test_monitor_coalesces_and_releases_on_pause(self):
        job = batch.add_watch(self.directory,self.root)
        with patch.object(events.threading.Thread,'start'),patch.object(events,'Reader') as reader, \
             patch.object(events.time,'monotonic',return_value=0) as now:
            monitor = events.Monitor(self.directory)
            handle = reader.return_value
            handle.root = self.root
            handle.poll.side_effect = [[(1,'a.mp4'),(3,'a.mp4')],[],[]]
            monitor.cycle()
            self.assertEqual(monitor.snapshot()[job['id']],('Live',1,0))
            now.return_value = 21
            monitor.cycle()
            ready = monitor.take(job['id'])
            self.assertEqual(len(ready),1)
            monitor.acknowledge(job['id'],ready)
            monitor.cycle()
            self.assertFalse(monitor.take(job['id']))
            batch.change_watch(self.directory,job,'pause')
            monitor.cycle()
            handle.close.assert_called_once()

    def test_bounded_queue(self):
        with patch.object(events,'LIMIT',1):
            self.queue.feed([(1,'a.mp4'),(1,'b.mp4')],batch.VIDEO)
        self.assertTrue(self.queue.overflow)
        self.assertEqual(len(self.queue.items),1)

    @unittest.skipUnless(os.name=='nt','Windows directory notifications')
    def test_windows_recursive_delivery_and_writer(self):
        reader = events.Reader(self.root)
        try:
            path = self.case.f.folder/'arrival.mp4'
            with path.open('wb') as f:
                f.write(b'footage')
                f.flush()
                self.assertFalse(events.available(path))
            self.assertTrue(events.available(path))
            deadline = time.monotonic()+5
            while time.monotonic()<deadline:
                if any(name==str(path.relative_to(self.root)) for _,name in reader.poll()): break
                time.sleep(.05)
            else: self.fail('No nested video notification')
        finally:
            reader.close()
