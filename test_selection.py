"""Temporary fixtures for folder rules, scan boundaries and transfer choices."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import selection
import sorter
import volumes
import weekly


class SelectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.src = self.base/'Input'
        self.dst = self.base/'Library'
        self.pairs = [(self.src,self.dst)]
        for name in ['Resume.pdf','A/one.wav','A/Keep/two.wav','AB/three.wav',
                     'B/unknown.txt','Studio/scene.blend','Studio/assets/texture.jpg']:
            p = self.src/name
            p.parent.mkdir(exist_ok=True,parents=True)
            p.write_bytes(b'example')
        self.uid,rel = volumes.key(self.src)
        self.rel = Path(rel)
        self.scope = selection.Scope()
        block = sorter.blocked
        mock = patch.object(sorter,'blocked',lambda n:n.lower()!='appdata' and block(n))
        mock.start()
        self.addCleanup(mock.stop)

    def paths(self):
        rows,_ = sorter.scan(self.pairs,scope=self.scope)
        return {p.src.name for p in rows}

    def test_nested_exception_and_restart(self):
        self.scope.set(self.uid,self.rel,False)
        self.scope.set(self.uid,self.rel/'A/Keep',True)
        self.scope.save(self.base)
        self.scope = selection.Scope.load(self.base)
        self.assertEqual(self.scope.state(self.uid,self.rel),'partial')
        self.assertEqual(self.paths(),{'two.wav'})
        self.assertEqual(self.scope.state('replacement',self.rel),'on')
        self.scope.set(self.uid,self.rel,True)
        self.assertEqual(self.scope.rules,{})
        self.assertEqual(self.paths(),{'Resume.pdf','one.wav','two.wav','three.wav','unknown.txt'})

    def test_exclusion_prunes_and_matches_whole_names(self):
        self.scope.set(self.uid,self.rel/'A',False)
        original = Path.iterdir
        def checked(p):
            if p==self.src/'A': raise AssertionError('Excluded directory was listed')
            return original(p)
        with patch.object(Path,'iterdir',checked):
            self.assertEqual(self.paths(),{'Resume.pdf','three.wav','unknown.txt'})

    def test_future_children_and_overlap(self):
        self.scope.set(self.uid,self.rel/'A',False)
        self.pairs.insert(0,(self.src/'A/Keep',self.dst))
        (self.src/'A/new').mkdir()
        (self.src/'A/new/later.pdf').write_text('hi')
        self.assertEqual(self.paths(),{'Resume.pdf','three.wav','unknown.txt'})
        self.scope.set(self.uid,self.rel/'A',True)
        rows,_ = sorter.scan(self.pairs,scope=self.scope)
        self.assertEqual(len(rows),6)
        self.assertIn('later.pdf',self.paths())

    def test_full_preview_respects_scope(self):
        self.scope.set(self.uid,self.rel,False)
        with weekly.Index(self.base,True) as index:
            self.assertEqual(sorter.scan(self.pairs,index=index,scope=self.scope)[0],[])

    def test_scope_cancel(self):
        self.scope.set(self.uid,self.rel,False)
        self.assertEqual(selection.Scope.load(self.base).rules,{})

    def test_picker_children_and_protected_projects(self):
        self.assertEqual([x.name for x in sorter.selectable_children(self.src)],['A','AB','B','Studio'])
        with self.assertRaises(ValueError): sorter.selectable_children(self.src/'Studio')
        self.assertNotIn('texture.jpg',self.paths())

    def test_transfer_preview_commit_and_cancel(self):
        rows,_ = sorter.scan(self.pairs)
        batch = selection.Batch(rows)
        self.assertEqual(len(batch.files),4)
        batch.toggle(self.src/'A')
        self.assertEqual(batch.state(self.src),'partial')
        self.assertEqual(batch.state(self.src/'A'),'on')
        self.assertEqual(batch.state(self.src/'AB'),'off')
        batch.toggle(self.src/'A/one.wav')
        self.assertEqual(batch.state(self.src/'A'),'partial')
        self.assertFalse(any(r.checked for r in rows))
        batch.apply()
        self.assertEqual([r.src.name for r in rows if r.checked],['two.wav'])
        draft = selection.Batch(rows)
        draft.toggle(self.src)
        self.assertEqual(len(draft.chosen),4)
        draft.toggle(self.src)
        self.assertFalse(draft.chosen)
        self.assertEqual([r.src.name for r in rows if r.checked],['two.wav'])
        self.assertFalse(self.dst.exists())

    def test_completed_rows_are_unavailable(self):
        rows,_ = sorter.scan(self.pairs)
        for row in rows: row.result='Moved'
        self.assertFalse(selection.Batch(rows).files)
