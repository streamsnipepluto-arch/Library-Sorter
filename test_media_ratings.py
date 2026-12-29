"""Culling checks on disposable personal media only."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import media_ratings as ratings
import receipts
import sorter as fs
import volumes


class Ratings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root/'Pictures'
        self.folder.mkdir()
        self.uid = volumes.key(self.folder)[0]
        self.row = self.create(self.folder/'frame.jpg')
        for ctx in (patch.object(Path,'home',return_value=self.root),
                    patch.object(volumes,'online',return_value={self.uid:Path(self.folder.anchor)})):
            ctx.start()
            self.addCleanup(ctx.stop)

    def create(self,path):
        path.write_bytes(b'original')
        return fs.Row(path,self.root,fs.stamp(path),'Photos','test',checked=True,volume=self.uid)

    def test_independent_persistent_fields(self):
        r = self.row
        for n in range(1,6):
            ratings.save(self.root,r,stars=n)
            ratings.save(self.root,r,flag='Pick')
            self.assertEqual(ratings.load(self.root,[r]),{0:(n,'Pick')})
        ratings.save(self.root,r,flag='Reject')
        self.assertTrue(r.checked)
        self.assertEqual(r.src.read_bytes(),b'original')
        self.assertEqual(ratings.save(self.root,r,stars=0),(0,'Reject'))
        ratings.save(self.root,r,flag='')
        self.assertEqual(ratings.load(self.root,[r]),{})
        for bad in [dict(stars=-1),dict(stars=6),dict(flag='delete')]:
            with self.assertRaises(ValueError): ratings.save(self.root,r,**bad)

    def test_replacement_and_volume(self):
        r = self.row
        ratings.save(self.root,r,flag='Reject')
        r.volume = 'wrong'
        self.assertEqual(ratings.load(self.root,[r]),{})
        with self.assertRaises(ValueError): ratings.save(self.root,r,stars=1)
        r.volume = self.uid
        r.src.rename(self.folder/'original.jpg')
        new = self.create(r.src)
        self.assertEqual(ratings.load(self.root,[new]),{})
        with self.assertRaises(ValueError): ratings.prepare(self.root,[r])
        with self.assertRaises(ValueError): ratings.save(self.root,r,stars=1)

    def test_companions_and_holds(self):
        r = self.row
        ratings.save(self.root,r,flag='Reject')
        r.hold = 'Protected'
        with self.assertRaises(ValueError): ratings.prepare(self.root,[r])
        r.hold = ''
        r.partner = r.src.with_suffix('.mov')
        with self.assertRaises(ValueError): ratings.prepare(self.root,[r])
        r.partner = None
        self.create(r.src.with_suffix('.cr3'))
        with self.assertRaises(ValueError): ratings.prepare(self.root,[r])
        self.assertTrue(r.src.exists())

    def test_recheck_and_restore(self):
        r = self.row
        ratings.save(self.root,r,flag='Reject')
        approved = ratings.prepare(self.root,[r])
        ratings.save(self.root,r,flag='Pick')
        with self.assertRaises(ValueError): ratings.move(self.root,[r],approved,str)
        self.assertTrue(r.src.exists())
        ratings.save(self.root,r,flag='Reject')
        with patch.object(fs,'rename_new',side_effect=lambda a,b:a.rename(b)):
            batch = ratings.move(self.root,[r],approved,str)
            self.assertFalse(r.src.exists())
            self.assertEqual(receipts.undo_bin(self.root,batch,fs.restore_entry),(1,0))
        self.assertEqual(r.src.read_bytes(),b'original')
