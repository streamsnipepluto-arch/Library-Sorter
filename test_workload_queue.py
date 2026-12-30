"""Queue recovery against temporary databases, volumes and generated footage."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import workload_queue as q
from operations import ScanControl
from test_audio_review import make_clip


class Queue(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root/'Reports'
        self.db.mkdir()
        self.cancel = ScanControl()

    def drain(self):
        return q.drain(self.db,lambda msg:None,self.cancel)

    def test_order_lock_recovery(self):
        first = q.add(self.db,'Inventory',{})
        second = q.add(self.db,'Duplicates',dict(minimum=0))
        with self.assertRaises(ValueError): q.add(self.db,'Inventory',{})
        with self.assertRaises(ValueError): q.add(self.db,'Delete',{})
        q.edit(self.db,second,'Up')
        with q.owner(self.db):
            self.assertEqual(q.claim(self.db)['id'],second)
            with self.assertRaises(ValueError): self.drain()
            q.recover(self.db)
            self.assertEqual(q.rows(self.db)[0]['state'],'Running')
            with self.assertRaises(ValueError): q.edit(self.db,second,'Remove')
        q.recover(self.db)
        self.assertEqual(q.rows(self.db)[0]['state'],'Interrupted')
        q.edit(self.db,second,'Remove')
        self.assertEqual(q.rows(self.db)[0]['id'],first)

    def test_failed_job_does_not_loop_or_block(self):
        first = q.add(self.db,'Archive',{})
        q.add(self.db,'Backups',dict(revision=1))
        with patch.object(q,'execute',side_effect=[ValueError('offline'),'verified']) as execute:
            self.drain()
            self.drain()
            self.assertEqual(execute.call_count,2)
        self.assertEqual([j['state'] for j in q.rows(self.db)],['Failed','Done'])
        q.edit(self.db,first,'Retry')
        self.assertEqual(q.rows(self.db)[0]['state'],'Pending')

    def test_stop_retains_pending_order(self):
        q.add(self.db,'Inventory',{})
        q.add(self.db,'Duplicates',dict(minimum=0))
        with patch.object(q,'execute',side_effect=q.Cancelled):
            with self.assertRaises(q.Cancelled): self.drain()
        self.assertEqual([j['state'] for j in q.rows(self.db)],['Interrupted','Pending'])

    def test_scan_checkpoint_is_bound_to_job(self):
        token = q.add(self.db,'Inventory',{})
        with patch.object(q.volumes,'online',return_value={'test':self.root}), patch.object(
                q.scan_jobs.index,'scan',side_effect=[q.Cancelled(),[]]):
            with self.assertRaises(q.Cancelled): self.drain()
            self.assertEqual(q.scan_jobs.read(self.db)['id'],token)
            with self.assertRaises(ValueError): q.edit(self.db,token,'Remove')
            def finish(*args,**kwargs):
                (self.db/q.scan_jobs.STAGE/q.scan_jobs.index.CACHE).touch()
                return []
            with patch.object(q.scan_jobs.index,'scan',side_effect=finish): self.drain()
            self.assertIsNone(q.scan_jobs.read(self.db))
            self.assertEqual(q.rows(self.db)[0]['state'],'Done')

    def test_unrelated_checkpoint_left_alone(self):
        q.add(self.db,'Inventory',{})
        with patch.object(q.scan_jobs,'read',return_value={'id':'manual'}),patch.object(q.scan_jobs,'run') as run:
            self.drain()
            run.assert_not_called()
        self.assertEqual(q.rows(self.db)[0]['state'],'Failed')

    def test_proxy_interruption_and_reuse(self):
        items = []
        for name in ('a.mov','b.mov'):
            clip = self.root/name
            make_clip(clip)
            items.append(q.proxies.location(clip))
        q.add(self.db,'Proxies',dict(folder=q.folder(self.root),items=items,limit=960))
        def stop(msg):
            if '2/2' in msg: self.cancel.set()
        with self.assertRaises(q.Cancelled): q.drain(self.db,stop,self.cancel)
        self.cancel = ScanControl()
        self.drain()
        job = q.rows(self.db)[0]
        self.assertEqual(job['state'],'Done',job['note'])
        self.assertIn('1 reused',job['note'])

    def test_changed_destination(self):
        folder = self.root/'output'
        folder.mkdir()
        record = q.folder(folder)
        folder.rename(self.root/'old')
        folder.mkdir()
        with self.assertRaises(ValueError): q.resolve(record)

    def test_archive_real_verification(self):
        import test_production_archive
        fixture = test_production_archive.Archive()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        path = fixture.package()
        data = dict(folder=q.folder(path),manifest=list(q.fs.stamp(path/q.archive.MANIFEST)))
        q.add(self.db,'Archive',data)
        self.drain()
        self.assertEqual(q.rows(self.db)[0]['state'],'Done')
        q.add(self.db,'Archive',data)
        (path/q.archive.MANIFEST).write_text('{}')
        self.drain()
        self.assertEqual(q.rows(self.db)[0]['state'],'Failed')
