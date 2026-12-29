"""Disposable integrity checks, including stale indexes and disconnected media."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import threading
import unittest
from unittest.mock import patch

import duplicates
import production_recovery as r
import test_production_projects as fixtures


class Recovery(unittest.TestCase):
    def setUp(self):
        f = fixtures.Projects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.root = f.root
        self.src = self.root/'A.mov'
        self.new = self.root/'Copies'
        self.new.mkdir()
        self.copy = self.new/'Renamed.MOV'
        self.data = f.data
        self.data['proxies'] = f.data['items'].copy()
        self.rev = r.projects.save(self.root,'Test',self.data)
        self.args = self.root,self.rev

    def move(self):
        self.src.rename(self.copy)
        (self.new/'A.mov').write_bytes(b'wrong!!!')
        r.archive_index.index_folder(self.root,self.new,r.fs)

    def test_verified_choice_and_preservation(self):
        self.assertEqual(r.scan(*self.args)[1][0].status,'Baseline recorded')
        self.move()
        (self.new/'Second.mov').write_bytes(b'original')
        r.archive_index.index_folder(self.root,self.new,r.fs)
        result = r.scan(*self.args)
        matches = result[1][0].matches
        self.assertEqual(len(matches),2)
        with self.assertRaises(ValueError): r.recover(*self.args,result,{})
        picked = next(m for m in matches if Path(m['rel']).name==self.copy.name)
        new = r.recover(*self.args,result,{0:picked})
        saved = r.projects.load(self.root,new)
        self.assertEqual(saved['proxies'],[None,self.data['proxies'][1]])
        self.assertEqual(saved['groups'],self.data['groups'])
        self.assertEqual(saved['favorites'],self.data['favorites'])
        self.assertFalse(r.projects.unavailable(saved))
        self.assertEqual(r.projects.load(*self.args),self.data)
        self.assertEqual(r.scan(self.root,new)[1][0].status,'Verified')

    def test_no_baseline(self):
        self.move()
        t = r.scan(*self.args)[1][0]
        self.assertFalse(t.digest)
        self.assertFalse(t.matches)

    def test_stale_selection(self):
        r.scan(*self.args)
        self.move()
        result = r.scan(*self.args)
        before = self.copy.stat()
        self.copy.write_bytes(b'impostor')
        os.utime(self.copy,ns=(before.st_atime_ns,before.st_mtime_ns))
        with self.assertRaises(ValueError):
            r.recover(*self.args,result,{0:result[1][0].matches[0]})
        self.assertEqual(len(r.projects.history(self.root)),1)

    def test_changed_content_same_stamp(self):
        r.scan(*self.args)
        before = self.src.stat()
        self.src.write_bytes(b'impostor')
        os.utime(self.src,ns=(before.st_atime_ns,before.st_mtime_ns))
        for _ in range(2): self.assertEqual(r.scan(*self.args)[1][0].status,'Content changed')

    def test_prior_hash_and_whole_pc(self):
        uid,rel = r.volumes.key(self.src)
        with closing(sqlite3.connect(self.root/r.hashes.CACHE)) as db,db:
            db.execute('CREATE TABLE hashes(uid,rel,sig,digest)')
            db.execute('INSERT INTO hashes VALUES(?,?,?,?)',(uid,rel,json.dumps(r.hashes.signature(self.src.stat())),r.fs.digest(self.src).hex()))
        self.src.rename(self.copy)
        parent = r.volumes.key(self.new)[1]
        with closing(sqlite3.connect(self.root/r.universal_index.CACHE)) as db,db:
            db.execute('CREATE TABLE items(uid,parent,name,kind,size,issue)')
            for drive in (uid,'offline'):
                db.execute('INSERT INTO items VALUES(?,?,?,?,?,?)',(drive,parent,self.copy.name,'File',8,''))
        t = r.scan(*self.args)[1][0]
        self.assertEqual(t.evidence,'Duplicate scan')
        self.assertEqual(len(t.matches),1)
        self.assertEqual(len(t.offline),1)

    def test_archive_evidence(self):
        args = *self.args,[],self.new
        with patch.object(r.fs,'rename_new',side_effect=os.rename):
            package = r.production_archive.create(*args,r.production_archive.plan(*args))
        self.src.rename(self.copy)
        other = self.root/'Other'
        other.mkdir()
        self.copy.rename(other/self.copy.name)
        r.archive_index.index_folder(self.root,other,r.fs)
        t = r.scan(*self.args,package=package)[1][0]
        self.assertEqual(t.evidence,'Archive manifest')
        self.assertEqual(len(t.matches),1)

    def test_cancel(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): r.scan(*self.args,cancel=stop)
        self.assertEqual(r.lookup(self.root,self.data['items'][0]),('',''))

    def test_excluded(self):
        for path in ('../file.mov','.LibrarySorter-bin/file.mov','Windows/file.mov','file.mov:stream'):
            self.assertFalse(r.allowed(Path(path)))

    def test_manual_unindexed(self):
        r.scan(*self.args)
        self.src.rename(self.copy)
        result = r.scan(*self.args)
        wrong = self.new/'wrong.mov'
        wrong.write_bytes(b'impostor')
        with self.assertRaises(ValueError): r.manual(result,0,wrong)
        self.assertEqual(result[1][0].matches,[])
        r.manual(result,0,self.copy)
        self.assertEqual(len(result[1][0].matches),1)
