"""Integration tests on disposable directory trees with simulated drive identities."""
from pathlib import Path
import json
import os
import tempfile
import unittest
from unittest.mock import patch
import drive_transfer as dt
import transfer_plan as tp
import transfer_recovery as recovery
import receipts
import sorter as s
import volumes


class FolderTransfer(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.a,self.b,self.logs=[self.base/n for n in ('A','B','Reports')]
        for p in (self.a,self.b,self.logs): p.mkdir()
        self.source=self.a/'Session'
        self.target=self.b/'Session'
        (self.source/'sub').mkdir(parents=True)
        (self.source/'empty').mkdir()
        (self.source/'sub/image.jpg').write_bytes(b'picture')
        (self.source/'record.txt').write_bytes(b'notes')
        self.mounts={'a':self.a,'b':self.b}
        def key(p):
            for uid,root in self.mounts.items():
                if p.is_relative_to(root): return uid,str(p.relative_to(root))
            raise ValueError('Volume unavailable')
        def rename(a,b):
            dt.vacant(b)
            os.rename(a,b)
        blocked=s.blocked
        for module,attr,fn in [(volumes,'online',lambda:self.mounts),(volumes,'key',key),
                 (s,'rename_new',rename),(s,'blocked',lambda n:n.casefold()!='appdata' and blocked(n))]:
            obj=patch.object(module,attr,fn)
            obj.start()
            self.addCleanup(obj.stop)

    def transfer(self,move=True,progress=lambda msg:None):
        return dt.execute(dt.plan(self.source,self.b,s),move,self.logs,s,progress)

    def undo(self):
        return receipts.undo(self.logs,receipts.history(self.logs)[0]['batch'],s.restore_entry)

    def test_move_and_undo_after_remount(self):
        self.transfer()
        self.assertFalse(self.source.exists())
        self.assertTrue((self.target/'empty').is_dir())
        other=self.base/'new_letter'
        self.b.rename(other)
        self.mounts['b']=other
        self.assertEqual(self.undo(),(1,0))
        self.assertEqual((self.source/'sub/image.jpg').read_bytes(),b'picture')
        self.assertTrue((self.source/'empty').is_dir())
        self.assertFalse((other/'Session').exists())
        self.assertEqual(self.undo(),(0,0))

    def test_copy_and_undo(self):
        self.transfer(False)
        self.assertTrue(self.source.exists())
        self.assertEqual(self.undo(),(1,0))
        self.assertFalse(self.target.exists())
        self.assertTrue(self.source.exists())

    def test_decline_changed_target(self):
        self.transfer()
        f=self.target/'record.txt'
        t=f.stat().st_mtime_ns
        f.write_bytes(b'other')
        os.utime(f,ns=(t,t))
        self.assertEqual(self.undo(),(0,1))
        self.assertEqual(f.read_bytes(),b'other')
        self.assertFalse(self.source.exists())

    def test_occupied_restore_and_retry(self):
        self.transfer()
        self.source.mkdir()
        self.assertEqual(self.undo(),(0,1))
        self.source.rmdir()
        self.assertEqual(self.undo(),(1,0))

    def test_application_resource_makes_folder_copy_only(self):
        (self.source/'sub/preset.fst').write_bytes(b'preset')
        self.assertTrue(dt.plan(self.source,self.b,s).copy_only)
        with self.assertRaises(ValueError): self.transfer()
        self.assertTrue(self.source.exists())

    def test_project_move_refused(self):
        (self.source/'sub/edit.blend').write_bytes(b'project')
        with self.assertRaises(ValueError): self.transfer()
        self.transfer(False)
        self.assertEqual((self.target/'sub/edit.blend').read_bytes(),b'project')
        self.assertTrue(self.source.exists())

    def test_same_volume_and_collision(self):
        parent=self.a/'elsewhere'
        parent.mkdir()
        with self.assertRaises(ValueError): dt.plan(self.source,parent,s)
        self.target.mkdir()
        with self.assertRaises(ValueError): self.transfer()

    def test_preflight_capacity(self):
        with patch.object(dt.shutil,'disk_usage') as usage:
            usage.return_value.free=0
            with self.assertRaises(ValueError): self.transfer()
        self.assertFalse(self.target.exists())
        self.assertTrue(self.source.is_dir())

    def test_interrupted_copy(self):
        def interrupt(msg):
            if msg.startswith('Copying 2/'): raise OSError('disconnected')
        with self.assertRaises(ValueError): self.transfer(progress=interrupt)
        self.assertTrue(self.source.exists())
        self.assertFalse(self.target.exists())
        self.assertEqual(receipts.history(self.logs)[0]['uncertain'],1)

    def test_corrupt_staging(self):
        apply=s.apply
        def damage(row,**kw):
            result=apply(row,**kw)
            row.dst.write_bytes(b'corrupt')
            return result
        with patch.object(s,'apply',damage), self.assertRaises(ValueError): self.transfer()
        self.assertFalse(self.target.exists())
        self.assertEqual((self.source/'record.txt').read_bytes(),b'notes')

    def test_source_change_mid_copy(self):
        def modify(msg):
            if msg.startswith('Copying 2/'): (self.source/'new.txt').touch()
        with self.assertRaises(ValueError): self.transfer(progress=modify)
        self.assertFalse(self.target.exists())
        self.assertTrue((self.source/'new.txt').exists())

    def test_retirement_failure(self):
        def interrupt(msg):
            if msg.startswith('Releasing verified original 2/'): raise OSError('offline')
        self.assertIn('incomplete',self.transfer(progress=interrupt))
        self.assertTrue(self.target.exists())
        self.assertEqual(self.undo(),(1,0))
        self.assertEqual((self.source/'record.txt').read_bytes(),b'notes')
        self.assertEqual((self.source/'sub/image.jpg').read_bytes(),b'picture')

    def test_missing_drive(self):
        self.transfer()
        self.mounts.pop('b')
        self.assertEqual(self.undo(),(0,1))
        self.assertTrue(self.target.exists())

    def test_rename_failure_retracts_destination(self):
        rename=s.rename_new
        def locked(a,b):
            if a==self.source: raise PermissionError('in use')
            rename(a,b)
        with patch.object(s,'rename_new',locked), self.assertRaises(ValueError): self.transfer()
        self.assertFalse(self.target.exists())
        self.assertTrue(self.source.exists())

    def test_catalog_and_duplicate_sources(self):
        import weekly,duplicates
        self.transfer(False)
        self.assertEqual(len(weekly.catalog(self.logs,'image.jpg')[2]),1)
        rows=s.scan([(self.source,self.a/'Library')])[0]
        files=duplicates.candidates(rows,self.logs,self.mounts,s.existing_signature,[],set())
        groups=duplicates.compare(files,s.existing_signature,s.digest,[])
        self.assertEqual(len(groups),2)
        self.assertTrue(all(g.across for g in groups))
        self.assertEqual(self.undo(),(1,0))
        self.assertEqual(weekly.catalog(self.logs)[2],[])

    def test_disconnect_before_source_removal(self):
        def unplug(msg):
            if msg.startswith('Releasing verified original'): self.mounts.pop('b',None)
        self.assertIn('incomplete',self.transfer(progress=unplug))
        self.assertTrue(self.target.exists())
        self.mounts['b']=self.b
        self.assertEqual(self.undo(),(1,0))
        self.assertTrue((self.source/'sub/image.jpg').exists())

    def route(self):
        self.second=self.a/'Second'
        self.second.mkdir()
        (self.second/'notes.txt').write_bytes(b'abc')
        sources=[tp.endpoint(p,s) for p in (self.source,self.second)]
        return tp.inspect(sources,tp.endpoint(self.b,s),s,self.logs)

    def test_plan_is_read_only_and_projects_both_actions(self):
        route=self.route()
        self.assertEqual(route.size,15)
        self.assertEqual(route.remaining(False),(route.source.free,route.dest.free-15))
        self.assertEqual(route.remaining(True),(route.source.free+15,route.dest.free-15))
        self.assertFalse(list(self.b.iterdir()))
        self.assertFalse(list(self.logs.iterdir()))

    def test_overlap_and_duplicate_destinations(self):
        src=tp.endpoint(self.source,s)
        other=self.a/'other'/'SESSION'
        other.mkdir(parents=True)
        for bad in [self.source,self.source/'sub',other]:
            with self.assertRaises(ValueError):
                tp.validate([src,tp.endpoint(bad,s)],tp.endpoint(self.b,s))
        with self.assertRaises(ValueError):
            tp.validate([src],tp.endpoint(self.a,s))
        with self.assertRaises(ValueError):
            tp.endpoint(self.source,s,'previous-drive')

    def test_full_route_rechecked_before_first_copy(self):
        route=self.route()
        (self.second/'notes.txt').write_text('changed')
        with self.assertRaises(ValueError):
            tp.execute(route,False,self.logs,s,lambda _:None)
        self.assertFalse(list(self.b.iterdir()))
        self.assertFalse(list(self.logs.iterdir()))

    def test_combined_reserve(self):
        from types import SimpleNamespace
        disk=SimpleNamespace(free=dt.RESERVE+14,total=dt.RESERVE*2)
        with patch.object(tp.shutil,'disk_usage',return_value=disk):
            route=self.route()
        self.assertFalse(route.allowed)
        with self.assertRaises(ValueError):
            tp.execute(route,False,self.logs,s,lambda _:None)
        self.assertFalse(list(self.b.iterdir()))

    def test_missing_link_keeps_transfer_copy_only(self):
        (self.source/'helmet.obj').write_text('mtllib lost.mtl')
        route=self.route()
        self.assertEqual(route.nodes[0].links[0].state,'Missing')
        self.assertTrue(route.copy_only)
        with self.assertRaises(ValueError):
            tp.execute(route,True,self.logs,s,lambda _:None)
        self.assertFalse(list(self.b.iterdir()))
        self.assertFalse(list(self.logs.iterdir()))

    def test_protected_folder_locks_plan_to_copy(self):
        (self.source/'model.blend').write_bytes(b'project')
        route=self.route()
        self.assertTrue(route.copy_only)
        with self.assertRaises(ValueError):
            tp.execute(route,True,self.logs,s,lambda _:None)
        self.assertFalse(list(self.b.iterdir()))

    def test_multi_move_undo_each_receipt(self):
        route=self.route()
        tp.execute(route,True,self.logs,s,lambda _:None)
        self.assertFalse(self.source.exists())
        self.assertFalse(self.second.exists())
        history=receipts.history(self.logs)
        self.assertEqual(len(history),2)
        for receipt in history:
            self.assertEqual(receipts.undo(self.logs,receipt['batch'],s.restore_entry),(1,0))
        self.assertEqual((self.second/'notes.txt').read_bytes(),b'abc')
        self.assertEqual((self.source/'record.txt').read_bytes(),b'notes')

    def test_stop_prevents_next_folder(self):
        route=self.route()
        def stop(msg):
            if 'Copying 1/' in msg:
                raise recovery.Stopped('Stopped')
        with self.assertRaisesRegex(ValueError,'0/2 completed'):
            tp.execute(route,False,self.logs,s,stop)
        self.assertTrue(self.second.exists())
        self.assertFalse((self.b/'Second').exists())
        self.assertEqual(len(recovery.pending(self.logs)),1)

    def test_partial_cleanup_halts_plan(self):
        route=self.route()
        def stop(msg):
            if 'Releasing verified original 2/' in msg:
                raise OSError('offline')
        with self.assertRaisesRegex(ValueError,'cleanup incomplete'):
            tp.execute(route,True,self.logs,s,stop)
        self.assertFalse((self.b/'Second').exists())
        self.assertTrue(self.second.exists())
        self.assertEqual(len(recovery.pending(self.logs)),1)
