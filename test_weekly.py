from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import os
import sqlite3
import tempfile
import unittest

import receipts
import sorter as s
import volumes
import weekly


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.source=self.base/'Input'
        self.source.mkdir()
        self.library=self.base/'Library'
        self.file=self.source/'Resume.pdf'
        self.file.write_bytes(b'example')
        self.uid,self.rel=volumes.key(self.source)

    def preview(self,full=False):
        with weekly.Index(self.base,full) as idx:
            rows,notes=s.scan([(self.source,self.library)],index=idx)
        self.assertFalse([n for n in notes if '.LibrarySorter-Recovery | excluded folder' not in n])
        return idx,rows

    def copy(self):
        row=self.preview()[1][0]
        with receipts.Receipt(self.base,'COPY') as journal:
            self.assertEqual(s.transfer(row,False,journal),'Verified copy')
        return row,journal.batch

    def test_action_lifecycle_and_nested_defaults(self):
        choice=self.uid,self.rel
        weekly.save(self.base,[choice])
        self.assertFalse(weekly.moves(self.base))
        with self.assertRaises(ValueError):
            weekly.set_action(self.base,[choice],'Delete')
        weekly.set_action(self.base,[choice],'Move')
        nested=self.source/'inside'
        nested.mkdir()
        child=nested/'Resume.pdf'
        child.write_bytes(b'child')
        weekly.save(self.base,[choice,volumes.key(nested)])
        _,rows=self.preview()
        configured={(self.uid,p):'Weekly' for p in (nested,self.source)}
        weekly.bind(rows,configured,weekly.moves(self.base))
        self.assertEqual({r.src:r.operation for r in rows},{self.file:'Move',child:'Copy'})
        weekly.bind(rows,configured,{('another-drive',Path(self.rel))})
        self.assertTrue(all(r.operation=='Copy' for r in rows))
        weekly.save(self.base,[volumes.key(nested)])
        weekly.save(self.base,[choice,volumes.key(nested)])
        self.assertFalse(weekly.moves(self.base))

    def test_restart_uses_cache_and_new_files(self):
        self.assertEqual(self.preview()[0].new,1)
        with patch.object(s,'classify',side_effect=AssertionError('reclassified')):
            idx,rows=self.preview()
            self.assertEqual((idx.cached,len(rows)),(1,1))
        (self.source/'new.pdf').write_text('new')
        idx,rows=self.preview()
        self.assertEqual((idx.cached,idx.new,len(rows)),(1,1,2))

    def test_filed_copy_and_full_override(self):
        row,_=self.copy()
        with patch.object(s,'digest',side_effect=AssertionError('hashed during preview')):
            idx,rows=self.preview()
            self.assertEqual((idx.filed,rows),(1,[]))
            self.assertEqual(self.preview(True)[1][0].src,row.src)
        row.dst.unlink()
        self.assertEqual(len(self.preview()[1]),1)

    def test_changed_source(self):
        self.copy()
        self.file.write_bytes(b'longer version')
        idx,rows=self.preview()
        self.assertEqual((idx.changed,len(rows)),(1,1))

    def test_changed_destination(self):
        row,_=self.copy()
        row.dst.write_bytes(b'replacement data')
        self.assertEqual(len(self.preview()[1]),1)

    def test_undo_reopens_item(self):
        row,batch=self.copy()
        with patch.object(s,'rename_new',os.rename):
            self.assertEqual(receipts.undo(self.base,batch,s.restore_entry)[1],0)
        self.assertEqual(self.preview()[1][0].src,row.src)
        self.assertFalse(weekly.catalog(self.base)[2])

    def test_offline_and_letter_reuse(self):
        row,batch=self.copy()
        with patch.object(volumes,'online',return_value={'other':Path(self.base.anchor)}):
            drives,mounts,results=weekly.catalog(self.base,'resume')
            self.assertNotIn(self.uid,mounts)
            self.assertEqual(results[0][0],self.uid)
            with self.assertRaises(ValueError): volumes.resolve(self.uid,self.rel,mounts)
            with patch.object(s,'restore_entry',side_effect=AssertionError('wrong disk')):
                self.assertGreater(receipts.undo(self.base,batch,s.restore_entry)[1],0)
            self.assertTrue(row.dst.exists())

    def test_new_letter(self):
        row,batch=self.copy()
        new=self.base/'OtherMount'
        with closing(receipts.connect(self.base)) as db:
            entry=db.execute("SELECT * FROM entries WHERE kind='copy'").fetchone()
            with patch.object(volumes,'key',return_value=(self.uid,'unused')):
                mapped=volumes.remap(db,entry,{self.uid:new})
            for field,path in [('source',row.src),('target',row.dst)]:
                self.assertEqual(Path(mapped[field]),new/path.relative_to(path.anchor))
            self.assertTrue(Path(mapped['recovery']).is_relative_to(new))

    def test_legacy_schema(self):
        with closing(sqlite3.connect(self.base/'history.sqlite3')) as db, db:
            db.execute('CREATE TABLE entries(id INTEGER PRIMARY KEY,batch,kind,source,target,signature,sha256,state,detail,recovery)')
            db.execute("INSERT INTO entries(batch,kind,state) VALUES('legacy','copy','done')")
        self.assertEqual(receipts.history(self.base)[0]['ready'],1)
        self.assertEqual(self.preview()[0].new,1)

    def test_save_empty_and_restore(self):
        defaults=[self.source]
        self.assertEqual(weekly.sources(self.base,defaults),[(self.uid,self.rel)])
        weekly.save(self.base,[])
        self.assertEqual(weekly.sources(self.base,defaults),[])

    def test_replaced_drive_blocks_action(self):
        row=self.preview()[1][0]
        with receipts.Receipt(self.base,'COPY') as journal, patch.object(volumes,'identify',return_value='other'):
            with self.assertRaises(ValueError): s.transfer(row,False,journal)
        self.assertFalse(self.library.exists())

    def test_rule_change(self):
        self.preview()
        with weekly.Index(self.base) as idx:
            idx.rules='revised'
            result=idx.lookup(self.file,s.stamp(self.file),lambda *_:('new','rule'),s.existing_signature)
            self.assertEqual(result,('new','rule'))

    def test_existing_duplicate_not_owned(self):
        row=self.preview()[1][0]
        row.dst.parent.mkdir(parents=True)
        row.dst.write_bytes(self.file.read_bytes())
        with receipts.Receipt(self.base,'COPY') as journal:
            self.assertEqual(s.transfer(row,False,journal),'Same bytes - skipped')
        self.assertEqual(self.preview()[0].filed,1)
        self.assertEqual(receipts.undo(self.base,journal.batch,s.restore_entry),(0,0))
        self.assertTrue(row.dst.exists())
