from pathlib import Path
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import duplicates
import filing_rules
import pipelines as pp
import receipts
import sorter as fs
import volumes
import weekly


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.src=self.base/'LA COMIC CON'
        self.src.mkdir()
        self.root=self.base/'Library'
        self.uid,self.rel=volumes.key(self.src)
        self.paths=[(self.uid,self.rel)]

    def file(self,name,data=b'abc'):
        p=self.src/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        return p

    def prepare(self,rules=(),cancel=None):
        with weekly.Index(self.base) as index:
            rows,notes=fs.scan([(self.src,self.root)],index=index,rules=rules)
        config=pp.sources(self.paths,index.mounts,pp.load(self.base))
        pp.prepare(rows,config,self.base,index.mounts,fs,notes,cancel=cancel)
        self.notes=notes
        self.filed=index.filed
        return rows

    def test_real_event_copy_rerun_and_undo(self):
        original=self.file('R50/take.mp4')
        pp.save(self.base,self.paths,pp.EVENT)
        row,=self.prepare()
        self.assertTrue(row.checked)
        self.assertEqual(row.dst,self.root/pp.EVENT_ROOT/'LA COMIC CON/Video/R50/take.mp4')
        self.assertFalse(self.root.exists())
        with receipts.Receipt(self.base,'COPY') as log:
            self.assertEqual(fs.transfer(row,False,log),'Verified copy')
        self.assertEqual(row.dst.read_bytes(),original.read_bytes())
        self.assertEqual(self.prepare(),[])
        self.assertEqual(self.filed,1)
        self.file('phone/renamed.mp4')
        other,=self.prepare()
        self.assertEqual(other.status,'Duplicate')
        self.assertFalse(other.checked)
        with patch.object(fs,'rename_new',os.rename):
            self.assertEqual(receipts.undo(self.base,log.batch,fs.restore_entry)[1],0)
        self.assertFalse(row.dst.exists())
        self.assertEqual(original.read_bytes(),b'abc')
        self.assertEqual(sum(r.checked for r in self.prepare()),1)

    def test_overlap_most_specific_wins(self):
        file=self.file('sub/test.mov')
        nested=volumes.key(file.parent)
        pp.save(self.base,self.paths,pp.EVENT)
        pp.save(self.base,[nested],pp.REVIEW)
        self.paths.insert(0,nested)
        row,=self.prepare()
        self.assertEqual(row.status,'Review')
        self.assertFalse(row.checked)
        self.assertEqual(pp.sources([nested],{self.uid:Path('Other')},pp.load(self.base)),
                         {(self.uid,Path('Other')/nested[1]):pp.REVIEW})

    def test_protected_project_and_live_pair(self):
        for name in ('model/scene.blend','model/x.jpg','phone/img.jpg','phone/img.mov','clip/x.mp4'):
            self.file(name)
        row,=self.prepare()
        self.assertEqual(row.src.name,'x.mp4')
        self.assertEqual(len(self.notes),2)

    def test_rule_precedence_and_nonmedia(self):
        pp.save(self.base,self.paths,pp.EVENT)
        for i,name in enumerate(['x.mp4','y.jpg','z.wav','Resume.pdf']):
            self.file(name,bytes([i]))
        rules=[filing_rules.Rule('Manual','Review',extensions='jpg'),
               filing_rules.Rule('Leave','Exclude',extensions='wav'),
               filing_rules.Rule('Send','Suggest folder','00_Inbox',extensions='mp4')]
        rows={r.src.name:r for r in self.prepare(rules)}
        self.assertEqual(rows['x.mp4'].folder,'00_Inbox')
        self.assertTrue(rows['x.mp4'].checked)
        self.assertFalse(rows['y.jpg'].checked)
        self.assertFalse(rows['Resume.pdf'].checked)
        self.assertNotIn('z.wav',rows)

    def test_weekly_checks_only_unambiguous_files(self):
        for i,name in enumerate(['Resume.pdf','travel.mov','unknown.txt','passport.jpg','blank.jpg']):
            self.file(name,b'' if i==4 else bytes([i]))
        rows=self.prepare()
        self.assertEqual({r.src.name for r in rows if r.checked},{'Resume.pdf','travel.mov'})
        self.assertFalse(self.root.exists())

    def test_hash_failures_held(self):
        self.file('one.mov')
        self.file('two.mov')
        with patch.object(fs,'digest',side_effect=OSError('read failure')):
            self.assertEqual([r.status for r in self.prepare()],['Unchecked','Unchecked'])

    def test_same_name_different_bytes(self):
        self.file('R50/IMG.jpg',b'aaa')
        self.file('DJI/IMG.jpg',b'bbb')
        rows=self.prepare()
        self.assertTrue(all(r.status=='Conflict' and not r.checked for r in rows))
        pp.save(self.base,self.paths,pp.EVENT)
        self.assertEqual(sum(r.checked for r in self.prepare()),2)

    def test_existing_target_and_changed_input(self):
        src=self.file('test.mov')
        row,=self.prepare()
        row.dst.parent.mkdir(parents=True)
        row.dst.write_bytes(b'xxx')
        self.assertEqual(self.prepare()[0].status,'Conflict')
        row.dst.write_bytes(b'abc')
        self.assertEqual(self.prepare()[0].status,'Duplicate')
        row.dst.unlink()
        src.write_bytes(b'changed')
        with receipts.Receipt(self.base,'COPY') as log,self.assertRaises(ValueError):
            fs.transfer(row,False,log)
        self.assertFalse(row.dst.exists())

    def test_event_destination_tampering(self):
        self.file('x.mov')
        pp.save(self.base,self.paths,pp.EVENT)
        row,=self.prepare()
        row.folder+='/../Other'
        with self.assertRaises(ValueError):
            fs.apply(row)
        self.assertFalse(self.root.exists())

    def test_cancel(self):
        self.file('x.mov')
        cancel=threading.Event()
        cancel.set()
        with self.assertRaises(duplicates.Cancelled):
            self.prepare(cancel=cancel)
        self.assertFalse(self.root.exists())
