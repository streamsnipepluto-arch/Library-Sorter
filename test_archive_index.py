"""Catalog metadata, identity, migration and interruption tests."""
from pathlib import Path
from unittest.mock import patch
import os
import tempfile
import threading
import unittest
import archive_index as idx
import duplicates
import receipts
import sorter as s
import volumes
import weekly


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.logs=self.base/'logs'
        self.root=self.base/'Archive'
        self.logs.mkdir()
        self.root.mkdir()
        self.mounts=volumes.online()
        self.uid,self.rel=volumes.key(self.root)
        block=idx.archive_blocked
        mock=patch.object(idx,'archive_blocked',lambda n,fs:n.lower()!='appdata' and block(n,fs))
        mock.start()
        self.addCleanup(mock.stop)
        blocked=s.blocked
        mock=patch.object(s,'blocked',lambda n:n.lower()!='appdata' and blocked(n))
        mock.start()
        self.addCleanup(mock.stop)

    def write(self,name,data=b'file'):
        p=self.root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        return p

    def scan(self):
        return idx.index_folder(self.logs,self.root,s)

    def search(self,**kw):
        return idx.search(self.logs,self.mounts,**kw)

    def test_unknown_formats_project_and_unicode(self):
        self.write('Work/Main.blend')
        self.write('Work/Textures/CAFÉ.cr3')
        self.write('unknown.abcxyz')
        self.write('noextension',b'')
        self.write('.private/secret.txt')
        with patch.object(s,'digest',side_effect=AssertionError('unexpected hash')):
            self.assertEqual(self.scan(),(4,1))
        self.assertEqual(self.search(query='work café',extensions='.CR3,NEF')[0],1)
        self.assertEqual(self.search(extensions='abcxyz,blend')[0],2)
        self.assertEqual(self.search(query='noextension')[0],1)
        self.assertEqual(self.search(query='secret')[0],0)

    def test_metadata_filters_and_order(self):
        p=self.write('large.mp4',b'x'*1048576)
        os.utime(p,(1640995200,1640995200))
        self.write('2026%_file.txt')
        self.scan()
        self.assertEqual(self.search(minimum='1',order='Largest')[0],1)
        self.assertEqual(self.search(before='2022-01-02',after='2021-12-31')[0],1)
        self.assertEqual(self.search(query='%_')[0],1)
        self.assertEqual(self.search(query="' OR 1=1")[0],0)
        with self.assertRaises(ValueError): self.search(minimum='-1')

    def test_missing_and_rename(self):
        old=self.write('old.txt')
        self.scan()
        old.rename(self.root/'new.txt')
        self.scan()
        self.assertEqual(self.search()[0],1)
        self.assertEqual(self.search(status='Missing')[1][0]['name'],'old.txt')
        self.assertEqual(self.search(status='History')[0],2)
        self.write('old.txt')
        self.scan()
        self.assertEqual(self.search(status='Missing')[0],0)

    def test_offline_search(self):
        self.write('main.blend')
        self.scan()
        self.mounts={}
        self.assertEqual(self.search(status='Online')[0],0)
        row=self.search(status='Offline')[1][0]
        with patch.object(volumes,'online',return_value={'new':Path(self.base.anchor)}):
            with self.assertRaises(ValueError): idx.locate(row,s)
        with self.assertRaises(ValueError):
            idx.index_folder(self.logs,self.root,s,expected=('other',self.rel))

    def test_locate_rechecks(self):
        p=self.write('clip.wav')
        self.scan()
        row=self.search()[1][0]
        self.assertEqual(idx.locate(row,s),p)
        p.write_bytes(b'replacement')
        with self.assertRaises(ValueError): idx.locate(row,s)

    def test_cancel_before_commit(self):
        self.write('old.txt')
        self.scan()
        (self.root/'old.txt').unlink()
        for i in range(505): self.write(f'{i}.txt')
        stop=threading.Event()
        with self.assertRaises(duplicates.Cancelled):
            idx.index_folder(self.logs,self.root,s,lambda msg:stop.set(),stop)
        self.assertEqual(self.search()[0],1)
        self.assertEqual(self.search(query='old')[0],1)
        self.scan()
        self.assertEqual(self.search(page=5)[0],505)
        self.assertEqual(len(self.search(page=5)[1]),5)

    def test_denied_and_missing_root(self):
        self.write('old.txt')
        self.scan()
        with patch.object(os,'scandir',side_effect=PermissionError('access')):
            with self.assertRaises(PermissionError): self.scan()
        self.root.rename(self.base/'Renamed')
        with self.assertRaises(FileNotFoundError): self.scan()
        self.assertEqual(self.search()[0],1)

    def test_weekly_preview_only(self):
        self.write('Resume.pdf')
        with weekly.Index(self.logs) as catalog:
            s.scan([(self.root,self.base/'Library')],index=catalog)
        self.assertEqual(self.search()[1][0]['origin'],'Preview')

    def test_receipt_and_undo(self):
        self.write('Resume.pdf')
        row=s.scan([(self.root,self.base/'Library')])[0][0]
        with receipts.Receipt(self.logs,'COPY') as journal:
            s.transfer(row,False,journal)
        idx.inventory(self.logs)
        self.assertEqual(self.search(query=journal.batch)[0],1)
        self.assertEqual(self.search(query='resume')[0],1)
        with patch.object(s,'rename_new',os.rename):
            self.assertEqual(receipts.undo(self.logs,journal.batch,s.restore_entry)[1],0)
        idx.inventory(self.logs)
        self.assertEqual(self.search()[0],0)

    def test_subfolder_scan_does_not_mark_sibling(self):
        self.write('A/file.txt')
        self.write('AB/other.txt')
        self.scan()
        (self.root/'A/file.txt').unlink()
        idx.index_folder(self.logs,self.root/'A',s)
        self.assertEqual(self.search()[0],1)
        self.assertEqual(self.search()[1][0]['name'],'other.txt')

    def test_local_nickname_persists_offline(self):
        self.write('first.stl')
        self.scan()
        idx.nickname(self.logs,self.uid,'Photo archive')
        with patch.object(volumes,'online',return_value={}):
            drives,mounts,roots=idx.inventory(self.logs)
            self.assertEqual(drives[self.uid]['label'],'Photo archive')
            self.assertEqual(mounts,{})
            self.assertEqual(roots[0]['uid'],self.uid)
        self.assertEqual(self.search()[0],1)

    def test_folder_receipt(self):
        p=self.write('scene/shot.blend')
        sig=s.stamp(p)
        with receipts.Receipt(self.logs,'DRIVE-COPY') as journal:
            entry=journal.plan('drive_copy',self.root,self.base/'origin')
            journal.finish(entry,{'target_files':{'scene/shot.blend':sig}})
        idx.inventory(self.logs)
        self.assertEqual(self.search(query='origin shot.blend')[0],1)
        self.scan()
        self.assertEqual(self.search(query=journal.batch)[0],1)

    def test_unrecognized_volume_blocks_reindex(self):
        self.write('older.stl')
        self.scan()
        with patch.object(volumes,'online',return_value={}):
            with self.assertRaises(ValueError): self.scan()
        self.assertEqual(self.search()[0],1)

    def test_legacy_snapshot(self):
        p=self.write('demo.txt')
        uid,rel=volumes.key(p)
        import json
        from contextlib import closing
        with closing(receipts.connect(self.logs)) as db, db:
            db.execute("INSERT INTO scans VALUES(?,?,?,?,?,?)",(uid,rel,json.dumps(s.stamp(p)),'a','',''))
        idx.inventory(self.logs)
        self.assertIsNone(self.search()[1][0]['seen'])
