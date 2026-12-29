"""End-to-end disposable checks for mixed weekly plans and incremental scans."""
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import os
import tempfile
import time
import unittest

import destinations as dest
import discovery
import media_metadata
import pipelines as pp
import receipts
import sorter as fs
import threading
import transfer_recovery
import volumes
import weekly
from test_pipelines import photo
from test_media_metadata import box


class WeeklyIntegration(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.base=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.downloads=self.base/'Downloads'
        self.phone=self.base/'Phone export'
        self.target=self.base/'College'/'CS 140'
        self.library=self.base/'Library'
        self.reports=self.base/'Reports'
        for p in (self.downloads,self.phone,self.target,self.reports):
            p.mkdir(parents=True)
        self.paths=[volumes.key(p) for p in (self.downloads,self.phone)]
        weekly.save(self.reports,self.paths)
        pp.save(self.reports,self.paths[:1],pp.CLEANUP)
        pp.save(self.reports,self.paths[1:],pp.PHONE)
        weekly.set_action(self.reports,self.paths,'Move')
        stack.enter_context(patch.object(fs,'logdir',return_value=self.reports))
        stack.enter_context(patch.object(fs.messagebox,'askyesno',return_value=True))
        if os.name!='nt':
            def rename(src,dst):
                if os.path.lexists(dst): raise FileExistsError(dst)
                os.rename(src,dst)
            stack.enter_context(patch.object(fs,'rename_new',rename))

    def download(self,name,data):
        path=self.downloads/name
        path.write_bytes(data)
        t=time.time()-600
        os.utime(path,(t,t))
        return path

    def plan(self):
        self.settings=weekly.snapshot(self.reports)
        with weekly.Index(self.reports) as idx:
            config=pp.sources(self.paths,idx.mounts,pp.load(self.reports))
            pairs=[(p,self.library) for p in (self.downloads,self.phone)]
            rows,notes=fs.scan(pairs,index=idx,config=config)
            media_metadata.enrich(rows,idx.db,fs,lambda _:None)
        pp.prepare(rows,config,self.reports,idx.mounts,fs,notes)
        weekly.bind(rows,config,weekly.moves(self.reports))
        self.index=idx
        return rows

    def execute(self,rows):
        app=SimpleNamespace(rows=rows,query=MagicMock(),mode=MagicMock(),plan_settings=self.settings,
                            progress=lambda _:None,operations=SimpleNamespace(blocked=lambda:False),work=lambda fn,**options:fn())
        fs.App.run(app,None)

    def test_discovery_cleanup_phone_duplicate_and_undo(self):
        options=discovery.scan(self.reports,self.paths[0],self.target.parent,pp.CLEANUP,fs,threading.Event())[0]
        discovery.approve(self.reports,self.paths[0],pp.CLEANUP,options,fs)
        original=self.download('CS140_Notes.pdf',b'notes')
        duplicate=self.download('z.pdf',b'notes')
        still=self.phone/'IMG_42.jpg'
        video=self.phone/'IMG_42.mov'
        still.write_bytes(photo('2026:12:25 10:30:00'))
        video.write_bytes(box(b'moov',b''))
        before={p:p.read_bytes() for p in (original,duplicate,still,video)}
        rows=self.plan()
        self.assertEqual({r.src:r.operation for r in rows if r.checked},
                         {original:'Move',still:'Copy',video:'Copy'})
        self.assertEqual(next(r.status for r in rows if r.src==duplicate),'Duplicate')
        self.execute(rows)
        self.assertFalse(original.exists())
        self.assertEqual((self.target/original.name).read_bytes(),b'notes')
        self.assertTrue(all(r.dst.read_bytes()==before[r.src] for r in rows if r.result))
        self.assertFalse(any(r.checked for r in self.plan()))
        receipt,=receipts.history(self.reports)
        self.assertEqual(receipts.undo(self.reports,receipt['batch'],fs.restore_entry)[1],0)
        self.assertEqual({p:p.read_bytes() for p in before},before)
        self.assertTrue(all(not r.dst.exists() for r in rows if r.result))
        self.assertEqual(receipts.undo(self.reports,receipt['batch'],fs.restore_entry),(0,0))

    def test_late_conflict_blocks_whole_batch(self):
        a=self.download('a.zip',b'one')
        b=self.download('b.zip',b'two')
        rows=self.plan()
        last=rows[-1].dst
        last.parent.mkdir(parents=True)
        last.write_bytes(b'other')
        with self.assertRaisesRegex(ValueError,'occupied'):
            self.execute(rows)
        self.assertEqual(last.read_bytes(),b'other')
        self.assertTrue(a.exists() and b.exists())
        self.assertFalse(receipts.history(self.reports))

    def test_changed_rules_and_new_project(self):
        original=self.download('a.pdf',b'example')
        rows=self.plan()
        dest.save(self.reports,self.paths[0],'Documents','',self.target,fs)
        with self.assertRaisesRegex(ValueError,'settings changed'):
            self.execute(rows)
        rows=self.plan()
        (self.downloads/'new.sln').touch()
        with self.assertRaisesRegex(ValueError,'Project'):
            self.execute(rows)
        self.assertTrue(original.exists())
        self.assertFalse(receipts.history(self.reports))

    def test_transfer_lock(self):
        f=self.download('a.zip',b'example')
        rows=self.plan()
        with transfer_recovery.exclusive(self.reports),self.assertRaisesRegex(ValueError,'running'):
            self.execute(rows)
        self.assertTrue(f.exists())
        self.assertFalse(receipts.history(self.reports))

    def test_retry_undo_after_conflict(self):
        first=self.download('a.zip',b'a')
        other=self.download('b.zip',b'b')
        rows=self.plan()
        self.execute(rows)
        receipt,=receipts.history(self.reports)
        first.write_bytes(b'new file')
        undo=lambda:receipts.undo(self.reports,receipt['batch'],fs.restore_entry)
        self.assertGreater(undo()[1],0)
        self.assertEqual(first.read_bytes(),b'new file')
        self.assertEqual(other.read_bytes(),b'b')
        first.unlink()
        self.assertEqual(undo()[1],0)
        self.assertEqual(first.read_bytes(),b'a')

    def test_incremental_thousand_files(self):
        for i in range(1000):
            self.download(f'{i:04}.zip',i.to_bytes(4,'big'))
        initial=self.plan()
        self.assertEqual(sum(r.checked for r in initial),1000)
        self.assertEqual(len(self.plan()),1000)
        self.assertEqual(self.index.cached,1000)
        # Seed real receipt entries without running 1,000 separate transfers.
        initial[0].dst.parent.mkdir(parents=True)
        with receipts.Receipt(self.reports,'FIXTURE') as log:
            for r in initial:
                r.dst.write_bytes(r.src.read_bytes())
                key=log.plan('copy',r.dst,r.src,r.sig,fs.digest(r.src).hex())
                log.finish(key,fs.stamp(r.dst))
        self.download('new.zip',b'new-size')
        with patch.object(fs,'digest',wraps=fs.digest) as digest:
            new,=self.plan()
            self.assertTrue(new.checked)
            self.assertEqual(self.index.filed,1000)
            digest.assert_not_called()
        self.download('renamed.zip',initial[0].src.read_bytes())
        rows=self.plan()
        self.assertEqual({r.src.name:r.status for r in rows},{'new.zip':'Ready','renamed.zip':'Duplicate'})
