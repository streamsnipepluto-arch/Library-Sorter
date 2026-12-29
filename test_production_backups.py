"""Use disposable archives and simulated disk mappings, never a user's media."""
import shutil
import threading
import unittest
from unittest.mock import patch

import duplicates
import production_backups as b
import test_production_archive as fixtures


def quiet(message):
    pass


class Backups(unittest.TestCase):
    def setUp(self):
        f = fixtures.Archive()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f = f
        self.args = f.root,f.rev
        self.source = b.create(*f.args,f.plan,quiet,None)
        self.copy, = b.copies(*self.args)
        self.target = f.root/'External'
        self.target.mkdir()
        self.mounts = b.volumes.online()
        self.devices = {self.copy.uid:0,'extra':1}
        actual = b.volumes.key
        def key(path):
            if path.is_relative_to(self.target):
                return 'extra',str(path.relative_to(self.target))
            return actual(path)
        self.mounts['extra'] = self.target
        for ctx in (patch.object(b,'disks',return_value=self.devices),
                    patch.object(b.volumes,'key',side_effect=key),
                    patch.object(b.volumes,'online',side_effect=lambda:dict(self.mounts))):
            ctx.start()
            self.addCleanup(ctx.stop)

    def audit(self,full=True):
        return b.audit(*self.args,quiet,None,full)

    def duplicate(self):
        args = self.f.root,self.copy,self.target
        return b.replicate(*args,b.preview(*args),quiet,None)

    def test_replica_without_originals(self):
        (self.f.root/'A.mov').rename(self.f.root/'moved.mov')
        dest = self.duplicate()
        self.assertEqual(b.archive.verify(dest),b.archive.verify(self.source))
        self.assertEqual(b.coverage(self.audit(False)),{self.copy.digest:0})
        self.assertEqual(b.coverage(self.audit()),{self.copy.digest:2})
        self.devices['extra'] = 0
        self.assertEqual(b.coverage(self.audit()),{self.copy.digest:1})
        self.devices['extra'] = None
        self.assertEqual(b.coverage(self.audit()),{self.copy.digest:1})
        del self.mounts['extra']
        rows = self.audit()
        self.assertEqual(b.coverage(rows),{self.copy.digest:1})
        self.assertIn('Offline or ambiguous',[s.state for s in rows])

    def test_duplicate_target_refused(self):
        with self.assertRaises(ValueError): b.preview(self.f.root,self.copy,self.f.root)
        self.devices['extra'] = 0
        with self.assertRaises(ValueError): b.preview(self.f.root,self.copy,self.target)
        self.devices['extra'] = 1
        self.duplicate()
        with self.assertRaises(ValueError): b.preview(self.f.root,self.copy,self.target)

    def test_failed_copy_not_registered(self):
        args = self.f.root,self.copy,self.target
        plan = b.preview(*args)
        next(self.source.rglob('A.mov')).write_bytes(b'modified')
        with self.assertRaises(ValueError): b.replicate(*args,plan,quiet,None)
        self.assertEqual(b.copies(*self.args),[self.copy])
        self.assertEqual(b.coverage(self.audit()),{self.copy.digest:0})
        self.assertFalse(list(self.target.glob('Backup-*')))

    def test_cancel_does_not_publish(self):
        args = self.f.root,self.copy,self.target
        stop = threading.Event()
        with self.assertRaises(duplicates.Cancelled):
            b.replicate(*args,b.preview(*args),lambda msg:stop.set(),stop)
        self.assertFalse(list(self.target.glob('Backup-*')))
        self.assertEqual(len(b.copies(*self.args)),1)

    def test_register_forget_and_wrong_revision(self):
        b.forget(self.f.root,self.copy)
        self.assertTrue(self.source.exists())
        self.assertEqual(b.copies(*self.args),[])
        for _ in range(2): b.add(*self.args,self.source,quiet,None)
        self.assertEqual(len(b.copies(*self.args)),1)
        new = b.projects.save(self.f.root,'Other',b.projects.load(*self.args))
        with self.assertRaises(ValueError): b.add(self.f.root,new,self.source,quiet,None)

    def test_different_manifests(self):
        (self.f.folder/'new.wav').write_bytes(b'different')
        other = b.archive.create(*self.f.args,b.archive.plan(*self.f.args))
        b.add(*self.args,other,quiet,None)
        self.assertEqual(list(b.coverage(self.audit()).values()),[1,1])
        shutil.copyfile(other/b.archive.MANIFEST,self.source/b.archive.MANIFEST)
        self.assertEqual(b.coverage(self.audit())[self.copy.digest],0)

    def test_disk_reporting(self):
        mapping = b.disk_map([('C',0,'NVMe'),('D',0,'NVMe'),('E',1,'USB'),('F',2,'RAID'),
                              ('G',3,'USB'),('G',4,'USB'),('H',5,'Virtual')])
        self.assertEqual(mapping,dict(C=0,D=0,E=1,F=None,G=None,H=None))

    def test_drive_changed_before_copy(self):
        args = self.f.root,self.copy,self.target
        plan = b.preview(*args)
        self.devices['extra'] = 0
        with self.assertRaises(ValueError): b.replicate(*args,plan,quiet,None)
        self.assertEqual(list(self.target.iterdir()),[])


class DeviceCheck(unittest.TestCase):
    def test_local_device_query_or_unknown(self):
        mounts = b.volumes.online()
        mapping = b.disks(mounts)
        self.assertTrue(set(mapping)<=set(mounts))
        self.assertTrue(all(n is None or type(n)==int for n in mapping.values()))
