"""Exercise recovery on disposable files. Never use the real user's bin."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import archive_index
import manual_bin as binning
import receipts
import sorter
import volumes


class ManualBin(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.folder=self.home/'Downloads'
        self.folder.mkdir()
        self.source=self.folder/'one.pdf'
        self.source.write_bytes(b'one')
        self.other=self.folder/'two.txt'
        self.other.write_bytes(b'two')
        self.uid,self.rel=volumes.key(self.folder)
        def rename(a,b):
            if b.exists(): raise FileExistsError()
            a.rename(b)
        for ctx in (patch.object(Path,'home',return_value=self.home),
                    patch.object(sorter,'rename_new',side_effect=rename),
                    patch.object(volumes,'online',return_value={self.uid:Path(self.folder.anchor)})):
            ctx.start()
            self.addCleanup(ctx.stop)

    def row(self,p):
        sig=sorter.stamp(p)
        return dict(name=p.name,kind='File',size=sig[2],modified=sig[3],issue='')

    def choose(self,*paths):
        return binning.prepare(self.folder,self.uid,[self.row(p) for p in paths],sorter)

    def move(self,choices):
        return binning.move(self.home,choices,sorter,lambda _:None)

    def test_selection_receipt_and_restore(self):
        row=self.row(self.source)
        batch=self.move(self.choose(self.source))
        self.assertFalse(self.source.exists())
        self.assertEqual(self.other.read_bytes(),b'two')
        self.assertTrue((self.home/(batch+'.jsonl')).exists())
        self.assertEqual(binning.in_bin(self.home,self.uid,self.rel,[row]),{'one.pdf'})
        with closing(receipts.connect(self.home)) as db:
            archive_index.sync(db)
            self.assertEqual(db.execute('SELECT count(*) FROM catalog').fetchone()[0],0)
        self.assertEqual(receipts.undo(self.home,batch,sorter.restore_entry),(1,0))
        self.assertEqual(self.source.read_bytes(),b'one')
        self.assertFalse(binning.in_bin(self.home,self.uid,self.rel,[row]))

    def test_changed_batch_blocks_all(self):
        choices=self.choose(self.source,self.other)
        self.other.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.move(choices)
        self.assertTrue(self.source.exists())
        self.assertFalse((self.home/binning.BIN).exists())

    def test_conflict_and_modified_bin_are_never_overwritten(self):
        batch=self.move(self.choose(self.source))
        self.source.write_bytes(b'new')
        self.assertEqual(receipts.undo(self.home,batch,sorter.restore_entry),(0,1))
        self.assertEqual(self.source.read_bytes(),b'new')
        self.source.unlink()
        held=next((self.home/binning.BIN).iterdir())
        held.write_bytes(b'changed')
        self.assertEqual(receipts.undo(self.home,batch,sorter.restore_entry),(0,1))
        self.assertEqual(held.read_bytes(),b'changed')

    def test_exclusions_and_stale_index(self):
        with self.assertRaises(ValueError): self.choose()
        row=self.row(self.source)
        for override in [dict(kind='Directory'),dict(issue='Offline'),dict(name='../file'),dict(size=0)]:
            with self.assertRaises(ValueError):
                binning.prepare(self.folder,self.uid,[dict(row,**override)],sorter)
        with self.assertRaises(ValueError): binning.validate(self.home/'secret',self.uid,sorter)
        with patch.object(volumes,'online',return_value={}):
            with self.assertRaises(ValueError): self.choose(self.source)
        with patch.object(sorter,'unsafe',return_value=True):
            with self.assertRaises(ValueError): self.choose(self.source)

    def test_project_created_after_selection(self):
        choices=self.choose(self.source)
        (self.folder/'scene.blend').touch()
        with self.assertRaises(ValueError): self.move(choices)
        self.assertTrue(self.source.exists())

    def test_interrupted_between_rename_and_receipt_completion(self):
        with patch.object(receipts.Receipt,'finish',side_effect=OSError('power loss')):
            with self.assertRaises(OSError): self.move(self.choose(self.source))
        self.assertFalse(self.source.exists())
        entry=receipts.history(self.home)[0]
        self.assertEqual(entry['uncertain'],1)
        self.assertEqual(receipts.undo(self.home,entry['batch'],sorter.restore_entry),(1,0))
        self.assertEqual(self.source.read_bytes(),b'one')
