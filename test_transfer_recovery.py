"""Crash points deliberately bypass the normal exception handler."""
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

import receipts
import sorter as s
import test_drive_transfer as fixtures
import transfer_recovery as recovery


class Crash(BaseException):
    pass


class Restart(unittest.TestCase):
    setUp=fixtures.FolderTransfer.setUp
    transfer=fixtures.FolderTransfer.transfer
    undo=fixtures.FolderTransfer.undo

    def job(self):
        jobs=recovery.pending(self.logs)
        self.assertEqual(len(jobs),1)
        return jobs[0]['batch']

    def resume(self,move=False):
        return recovery.resume(self.logs,self.job(),s,confirm_move=move)

    def interrupt(self,move=False):
        def fail(msg):
            if msg.startswith('Copying 2/'): raise Crash()
        with self.assertRaises(Crash): self.transfer(move,fail)
        return self.b/('.LibrarySorter-stage-'+self.job())

    def test_resume_reuses_verified_file(self):
        self.interrupt()
        batch=self.job()
        with patch.object(s,'apply',wraps=s.apply) as copy:
            self.resume()
            self.assertEqual(copy.call_count,1)
        self.assertEqual(recovery.pending(self.logs),[])
        self.assertEqual(receipts.history(self.logs)[0]['batch'],batch)
        with self.assertRaises(ValueError): recovery.resume(self.logs,batch,s)
        self.assertEqual(self.undo(),(1,0))

    def test_corrupt_complete_file_stops(self):
        stage=self.interrupt()
        p=next(p for p in stage.rglob('*') if p.is_file())
        p.write_bytes(b'x'*p.stat().st_size)
        with self.assertRaises(ValueError): self.resume()
        self.assertTrue(self.source.exists())
        self.assertFalse(self.target.exists())

    def test_partial_file_preserved(self):
        stage=self.interrupt()
        p=next(p for p in stage.rglob('*') if p.is_file())
        p.write_bytes(b'part')
        self.resume()
        self.assertEqual(next(self.b.glob('.LibrarySorter-partial-*')).read_bytes(),b'part')
        self.assertEqual((self.target/'record.txt').read_bytes(),b'notes')

    def test_unexpected_file_refused(self):
        stage=self.interrupt()
        (stage/'other.txt').write_text('extra')
        with self.assertRaises(ValueError): self.resume()
        self.assertTrue((stage/'other.txt').is_file())

    def test_changed_source_blocks_resume(self):
        self.interrupt(True)
        (self.source/'record.txt').write_bytes(b'new version')
        with self.assertRaises(ValueError): self.resume(True)
        self.assertTrue(self.source.exists())

    def test_offline_then_new_letter(self):
        self.interrupt()
        self.mounts.pop('b')
        with self.assertRaises(ValueError): self.resume()
        new=self.base/'Remounted'
        self.b.rename(new)
        self.mounts['b']=new
        self.resume()
        self.assertTrue((new/'Session'/'record.txt').exists())

    def test_move_requires_confirmation(self):
        self.interrupt(True)
        with self.assertRaises(ValueError): self.resume()
        self.assertTrue(self.source.exists())
        self.resume(True)
        self.assertFalse(self.source.exists())
        self.assertEqual(self.undo(),(1,0))

    def crash_rename(self,n):
        rename=s.rename_new
        count=0
        def crash(a,b):
            nonlocal count
            rename(a,b)
            count+=1
            if count==n: raise Crash()
        with patch.object(s,'rename_new',crash),self.assertRaises(Crash):
            self.transfer()

    def test_crash_after_publication(self):
        self.crash_rename(1)
        self.assertTrue(self.target.is_dir())
        self.assertTrue(self.source.is_dir())
        self.resume(True)
        self.assertFalse(self.source.exists())
        self.assertEqual(self.undo(),(1,0))

    def test_crash_after_holding_rename(self):
        self.crash_rename(2)
        self.assertFalse(self.source.exists())
        self.resume(True)
        self.assertEqual(recovery.pending(self.logs),[])
        self.assertEqual(self.undo(),(1,0))

    def test_cleanup_resume(self):
        def crash(msg):
            if msg.startswith('Releasing verified original 2/'): raise Crash()
        with self.assertRaises(Crash): self.transfer(True,crash)
        self.assertEqual(recovery.pending(self.logs)[0]['phase'],'cleanup')
        with self.assertRaises(ValueError): self.resume()
        self.resume(True)
        self.assertFalse(list(self.a.glob('.LibrarySorter-hold-*')))
        self.assertEqual(self.undo(),(1,0))

    def test_changed_target_before_cleanup(self):
        self.crash_rename(2)
        (self.target/'record.txt').write_text('changed')
        with self.assertRaises(ValueError): self.resume(True)
        self.assertEqual(next(self.a.glob('.LibrarySorter-hold-*/record.txt')).read_bytes(),b'notes')

    def test_pause_then_stop(self):
        paused=threading.Event()
        control=recovery.Controls(lambda msg:paused.set())
        control.pause()
        result=[]
        def worker():
            try: control('file')
            except recovery.Stopped: result.append('stopped')
        thread=threading.Thread(target=worker)
        thread.start()
        try:
            self.assertTrue(paused.wait(2))
            self.assertTrue(thread.is_alive())
        finally:
            control.cancel()
            thread.join(2)
        self.assertEqual(result,['stopped'])

    def test_stop_and_resume(self):
        control=recovery.Controls(lambda msg:None)
        control.cancel()
        self.assertIn('Stopped',self.transfer(False,control))
        self.resume()
        self.assertTrue(self.source.exists())
        self.assertTrue(self.target.exists())

    def test_concurrent_resume_blocked(self):
        self.interrupt()
        with recovery.exclusive(self.logs),self.assertRaises(ValueError):
            self.resume()
        self.resume()
