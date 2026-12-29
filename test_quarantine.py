"""Exercise real Windows handles only inside an isolated, disposable profile."""
from contextlib import closing
from datetime import date, timedelta
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

import cleanup_activity
import duplicate_cleanup as dc
import manual_bin
import quarantine as q
import receipts
import sorter
import volumes


def quiet(_):
    pass


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='PurgeFixture-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.logs = self.home/'reports'
        self.logs.mkdir()
        self.bin = self.home/manual_bin.BIN
        self.keep = self.home/'Documents'/'retained.pdf'
        self.src = self.home/'Downloads'/'copy.pdf'
        for path in (self.keep,self.src):
            path.parent.mkdir()
            path.write_bytes(b'disposable test data')
            os.utime(path,(1600000000,1600000000))
        self.patch(Path,'home',return_value=self.home)
        if os.name!='nt':
            self.patch(sorter,'rename_new',side_effect=os.rename)
        uid = volumes.key(self.home)[0]
        choices = tuple(manual_bin.validate(p,uid,sorter) for p in (self.keep,self.src))
        group = dc.Group(1,sorter.digest(self.keep).hex(),choices,choices[0].signature[2])
        self.batch = dc.execute(self.logs,[group],sorter,quiet,review_days=7,minimum=0)
        self.items = cleanup_activity.load(self.logs,sorter,self.batch).items
        self.target = Path(self.items[0].target)
        self.assertEqual(self.target.resolve().parent,self.bin)
        self.assertEqual(self.keep.resolve().parent,self.home/'Documents')
        self.assertFalse(self.preview().ready)
        class Due(date):
            @classmethod
            def today(cls):
                return date.today()+timedelta(days=7)
        self.patch(q,'date',new=Due)
        self.plan = self.preview()
        self.assertEqual(len(self.plan.ready),1,self.plan.blocked)

    def patch(self,obj,name,**kwargs):
        p = patch.object(obj,name,**kwargs)
        p.start()
        self.addCleanup(p.stop)

    def preview(self):
        return q.preview(self.logs,self.batch,self.items,sorter,quiet)

    def execute(self):
        self.assertEqual(Path.home(),self.home)
        return q.execute(self.logs,self.plan,self.plan.phrase,sorter,quiet)

    def state(self):
        with closing(receipts.connect(self.logs)) as db:
            return db.execute('SELECT state,detail FROM entries WHERE batch=?',(self.batch,)).fetchone()

    def blocked(self):
        self.assertIn('0/1',self.execute())
        self.assertTrue(self.target.exists())
        self.assertTrue(self.keep.exists())
        self.assertNotEqual(self.state()[0],'purged')

class PurgeAudit(Fixture):
    def test_hard_link_after_preview(self):
        os.link(self.target,self.home/'alias')
        self.blocked()

    def test_replacement_with_same_bytes_and_time(self):
        self.target.rename(self.home/'old')
        self.target.write_bytes(self.keep.read_bytes())
        os.utime(self.target,ns=(1600000000000000000,)*2)
        self.blocked()

    def test_receipt_redirect_outside_bin(self):
        unrelated = self.home/('a'*32)
        self.target.rename(unrelated)
        with closing(receipts.connect(self.logs)) as db,db:
            db.execute('UPDATE entries SET target=?',(str(unrelated),))
            db.execute('UPDATE locations SET dst_rel=?',(volumes.key(unrelated)[1],))
        with patch.object(q,'locked',side_effect=AssertionError):
            self.assertIn('0/1',self.execute())
        self.assertTrue(unrelated.exists())

    def test_failed_confirmation_never_opens_files(self):
        with patch.object(q,'locked',side_effect=AssertionError):
            for phrase in ('','purge 1','PURGE 2','PURGE 1 '):
                with self.assertRaises(ValueError):
                    q.execute(self.logs,self.plan,phrase,sorter,quiet)
        self.assertEqual(self.state()[0],'done')

    def test_same_stamp_changed_keeper(self):
        self.keep.write_bytes(b'X'*self.keep.stat().st_size)
        os.utime(self.keep,ns=(1600000000000000000,)*2)
        self.assertFalse(self.preview().ready)
        self.blocked()

    def test_missing_keeper_receipt(self):
        with closing(receipts.connect(self.logs)) as db,db:
            db.execute('DELETE FROM cleanup_kept')
        self.blocked()


@unittest.skipUnless(os.name=='nt','Requires native Windows file handles')
class WindowsPurge(Fixture):
    def test_real_disposition_and_no_undo(self):
        untouched = self.bin/('f'*32)
        untouched.write_bytes(b'untracked')
        result = self.execute()
        self.assertEqual(self.state()[0],'purged',tuple(self.state()))
        self.assertIn('1/1',result)
        self.assertFalse(self.target.exists())
        self.assertEqual(untouched.read_bytes(),b'untracked')
        self.assertEqual(self.keep.read_bytes(),b'disposable test data')
        self.assertEqual(receipts.undo(self.logs,self.batch,sorter.restore_entry),(0,0))
        self.assertFalse(self.src.exists())

    def test_alternate_stream(self):
        extra = Path(str(self.target)+':audit')
        before = self.target.stat().st_mtime_ns
        extra.write_bytes(b'unique')
        os.utime(self.target,ns=(before,before))
        self.blocked()
        self.assertEqual(extra.read_bytes(),b'unique')
        self.assertIn('stream',self.state()[1].lower())

    def test_busy_target(self):
        with self.target.open('rb'):
            self.blocked()
        self.assertEqual(self.state()[0],'done')

    def test_readonly(self):
        self.target.chmod(stat.S_IREAD)
        try:
            self.blocked()
        finally:
            if self.target.exists():
                self.target.chmod(stat.S_IWRITE)

    def test_locks_deny_rename_and_write(self):
        c = self.plan.ready[0]
        with q.locked(c.keeper,c.retained,c.digest), q.locked(c.target,c.signature,c.digest,True):
            for path in (c.target,c.keeper):
                with self.assertRaises(OSError):
                    path.rename(self.home/'renamed')
                with self.assertRaises(OSError):
                    with path.open('r+b'):
                        pass
        self.assertTrue(c.target.exists())

    def test_closed_handle_cannot_delete(self):
        c = self.plan.ready[0]
        with q.locked(c.target,c.signature,c.digest,True) as dispose:
            pass
        with self.assertRaises(ValueError):
            dispose()
        self.assertTrue(c.target.exists())

    def test_late_alternate_stream(self):
        c = self.plan.ready[0]
        extra = Path(str(self.target)+':late')
        with q.locked(c.target,c.signature,c.digest,True) as dispose:
            try:
                extra.write_bytes(b'unique')
            except PermissionError:
                # Some filesystems deny creation while the default stream is locked.
                return
            with self.assertRaises((ValueError,OSError)):
                dispose()
        self.assertTrue(self.target.exists())
        self.assertEqual(extra.read_bytes(),b'unique')

    def test_retained_copy_has_no_delete_authority(self):
        c = self.plan.ready[0]
        with q.locked(c.keeper,c.retained,c.digest) as dispose:
            with self.assertRaises(ValueError):
                dispose()
        self.assertTrue(self.keep.exists())
