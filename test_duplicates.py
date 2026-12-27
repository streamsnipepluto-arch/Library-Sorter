"""Duplicate comparisons use disposable files and simulated mount changes."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import duplicates as d
import receipts
import selection
import sorter as s
import volumes


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.src=self.base/'Input'
        self.logs=self.base/'reports'
        self.src.mkdir()
        self.logs.mkdir()
        self.paths=[volumes.key(self.src)]
        block=s.blocked
        mock=patch.object(s,'blocked',lambda n:n.lower()!='appdata' and block(n))
        mock.start()
        self.addCleanup(mock.stop)

    def write(self,rel,data=b'test'):
        p=self.src/rel
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        return p

    def run_scan(self,targets=False):
        return s.duplicate_scan(self.paths,self.logs,targets)[0]

    def test_content_not_names(self):
        a=self.write('a/Resume.pdf')
        b=self.write('b/renamed.txt')
        c=self.write('b/Resume.pdf',b'else')
        groups=self.run_scan()
        self.assertEqual(len(groups),1)
        self.assertEqual({f.path for f in groups[0].files},{a,b})
        self.assertEqual(groups[0].excess,4)
        self.assertFalse(groups[0].across)
        self.assertEqual(c.read_bytes(),b'else')
        report=next(self.logs.glob('duplicates-*.jsonl')).read_text(encoding='utf8').splitlines()
        self.assertEqual(json.loads(report[0])['extra_bytes'],4)
        self.assertEqual(json.loads(report[1])['sha256'],s.digest(a).hex())

    def test_size_filter_empty_and_overlap(self):
        self.write('one/a.pdf')
        self.write('empty.txt',b'')
        self.write('also-empty.txt',b'')
        self.write('unique.wav',b'a')
        self.paths.append(volumes.key(self.src/'one'))
        with patch.object(s,'digest',side_effect=AssertionError('Unexpected hashing')):
            self.assertEqual(self.run_scan(),[])

    def test_scope_and_projects(self):
        self.write('one.pdf')
        self.write('skip/two.pdf')
        self.write('project/main.blend')
        self.write('project/assets/three.wav')
        scope=selection.Scope()
        uid,rel=volumes.key(self.src/'skip')
        scope.set(uid,Path(rel),False)
        scope.save(self.logs)
        self.assertFalse(self.run_scan())

    def test_recorded_copy_and_offline(self):
        self.write('Resume.pdf')
        row=s.scan([(self.src,self.base/'Library')])[0][0]
        with receipts.Receipt(self.logs,'COPY') as journal:
            s.transfer(row,False,journal)
        self.assertFalse(self.run_scan())
        groups=self.run_scan(True)
        self.assertEqual(sum(f.recorded for f in groups[0].files),1)
        with patch.object(volumes,'online',return_value={}):
            groups,summary=s.duplicate_scan(self.paths,self.logs,True)
            self.assertFalse(groups)
            self.assertIn('1 offline',summary)
        row.dst.write_bytes(b'else')
        self.assertFalse(self.run_scan(True))

    def test_cross_volume_same_file_ids(self):
        files=[d.File(Path(name),uid,(0,1,4,0)) for name,uid in
               [('a','first'),('alias','first'),('b','second'),('c','third')]]
        with patch.object(volumes,'key',side_effect=lambda p:({'a':'first','b':'second','c':'third'}[str(p)],'')):
            groups=d.compare(files,lambda p:(0,1,4,0),lambda p:b'x',[])
        self.assertEqual(len(groups),1)
        self.assertTrue(groups[0].across)
        self.assertEqual(groups[0].excess,8)

    def test_changed_mid_hash(self):
        self.write('a.pdf')
        self.write('b.pdf')
        original=s.digest
        def change(p):
            result=original(p)
            if p.name=='a.pdf': p.write_bytes(b'modified')
            return result
        with patch.object(s,'digest',change):
            self.assertFalse(self.run_scan())

    def test_late_disconnect(self):
        paths=[self.write(n) for n in ('a.pdf','b.pdf','c.pdf')]
        uid=self.paths[0][0]
        files=[d.File(p,uid,s.stamp(p)) for p in paths]
        notes=[]
        def digest(p):
            if p==paths[-1]: paths[0].unlink()
            return s.digest(p)
        result=d.compare(files,s.existing_signature,digest,notes)
        self.assertEqual(result[0].excess,4)
        self.assertEqual(len(notes),1)

    def test_unchecks_are_staged_only(self):
        for n in ('a.wav','b.wav','c.wav'): self.write(n)
        rows=s.scan([(self.src,self.base/'Library')])[0]
        rows[0].checked=rows[1].checked=True
        group=self.run_scan()[0]
        plan=d.Decisions(rows)
        plan.choose(group)
        self.assertEqual(len(plan.skipped),2)
        self.assertEqual(sum(r.checked for r in rows),2)
        keep=next(f for f in group.files if f.path==rows[1].src)
        plan.choose(group,keep)
        plan.apply()
        self.assertEqual([r.checked for r in rows],[False,True,False])
        self.assertTrue(all(r.src.read_bytes()==b'test' for r in rows))

    def test_read_failure_not_duplicate(self):
        self.write('a.pdf')
        self.write('b.pdf')
        with patch.object(s,'digest',side_effect=PermissionError('locked')):
            groups,summary=s.duplicate_scan(self.paths,self.logs,False)
            self.assertFalse(groups)
            self.assertIn('2 exclusions',summary)

    def test_cancel_during_hash(self):
        import threading
        flag=threading.Event()
        self.write('a.pdf')
        self.write('b.pdf')
        with self.assertRaises(d.Cancelled):
            s.duplicate_scan(self.paths,self.logs,False,lambda msg:flag.set(),flag)
        self.assertFalse(list(self.logs.glob('duplicates-*.jsonl')))
