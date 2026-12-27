import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sorter as s
import receipts


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.src = self.base/'Input'
        self.dst = self.base/'Library'
        self.logs = self.base/'Reports'
        self.archive = self.base/'External'
        for p in (self.src,self.logs,self.archive): p.mkdir()
        def rename(a,b):
            if os.path.lexists(b): raise FileExistsError()
            os.rename(a,b)
        # Windows temp paths can be under AppData. Exempt only that ancestor in fixtures.
        block=s.blocked
        for name,fn in [('blocked',lambda n:n.lower()!='appdata' and block(n)),('logdir',lambda:self.logs),('rename_new',rename)]:
            mock = patch.object(s,name,fn)
            mock.start()
            self.addCleanup(mock.stop)

    def write(self,name):
        path = self.src/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b'original')
        return path

    def scan(self):
        return s.scan([(self.src,self.dst)])[0]

    def run_one(self,move=False):
        self.write('sample.CR3')
        row = self.scan()[0]
        with receipts.Receipt(self.logs,'MOVE' if move else 'COPY') as j:
            s.transfer(row,move,j)
        return row

    def undo(self):
        batch = receipts.history(self.logs)[0]['batch']
        return receipts.undo(self.logs,batch,s.restore_entry)

    def test_media(self):
        for ext in 'mov MP4 CR3 wav flac stl 3mf svg'.split(): self.write(ext+'-sample.'+ext)
        rows = self.scan()
        self.assertEqual(len(rows),8)
        self.assertTrue(all(r.folder in s.DIRS and not r.checked for r in rows))

    def test_raw_and_jpeg_pair(self):
        self.write('shot.CR3')
        self.write('shot.jpg')
        self.assertFalse(self.scan())

    def test_project_boundaries(self):
        self.write('film/main.blend')
        self.write('film/assets/frame.png')
        self.write('raw/a.xmp')
        self.write('raw/a.cr3')
        self.write('model/mesh.obj')
        self.write('model/print.stl')
        self.assertFalse(self.scan())
        self.assertFalse(s.scan([(self.src/'film/assets',self.dst)])[0])

    def test_new_sidecar(self):
        self.write('a.cr3')
        row=self.scan()[0]
        self.write('a.xmp')
        with receipts.Receipt(self.logs,'MOVE') as j, self.assertRaises(ValueError):
            s.transfer(row,True,j)
        self.assertTrue(row.src.exists())

    def test_persistent_move_collision_and_retry(self):
        row=self.run_one(True)
        row.src.write_bytes(b'new')
        self.assertGreater(self.undo()[1],0)
        self.assertEqual(row.src.read_bytes(),b'new')
        row.src.unlink()
        self.assertEqual(self.undo()[1],0)
        self.assertEqual(row.src.read_bytes(),b'original')
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.undo(),(0,0))

    def test_copy_undo(self):
        row=self.run_one()
        self.assertEqual(self.undo()[1],0)
        self.assertFalse(self.dst.exists())
        self.assertTrue(row.src.exists())
        held=list((self.src/'.LibrarySorter-Recovery').rglob('sample.CR3'))
        self.assertEqual(len(held),1)
        self.assertEqual(held[0].read_bytes(),b'original')

    def test_changed_destination_same_stat(self):
        row=self.run_one(True)
        row.dst.write_bytes(b'modified')
        os.utime(row.dst,ns=(row.sig[3],row.sig[3]))
        self.assertGreater(self.undo()[1],0)
        self.assertFalse(row.src.exists())
        self.assertTrue(row.dst.exists())

    def test_missing_original(self):
        row=self.run_one()
        row.src.unlink()
        self.assertGreater(self.undo()[1],0)
        self.assertTrue(row.dst.exists())

    def test_project_copy_and_undo(self):
        self.write('model.blend')
        self.write('textures/fabric.jpg')
        self.write('data/file.unknown')
        (self.src/'empty').mkdir()
        plan=s.project_plan(self.src,self.archive)
        s.copy_project(self.src,self.archive,plan)
        target=plan[0]
        self.assertTrue((target/'empty').is_dir())
        self.assertTrue((target/'textures/fabric.jpg').is_file())
        with self.assertRaises(ValueError): s.project_plan(self.src,self.archive)
        self.assertEqual(self.undo()[1],0)
        self.assertFalse(target.exists())
        self.assertTrue((self.src/'model.blend').exists())
        self.assertEqual(len(list(self.archive.glob('.LibrarySorter-Recovery/*/Input/textures/fabric.jpg'))),1)

    def test_project_changed(self):
        self.write('file.blend')
        plan=s.project_plan(self.src,self.archive)
        self.write('extra.wav')
        with self.assertRaises(ValueError): s.copy_project(self.src,self.archive,plan)
        self.assertFalse(plan[0].exists())
        with self.assertRaises(ValueError): s.project_plan(self.src,self.src)

    def test_incomplete_entry(self):
        path=self.write('clip.mov')
        with receipts.Receipt(self.logs,'COPY') as j: j.plan('copy',path)
        self.assertEqual(self.undo(),(0,0))
        self.assertEqual(receipts.history(self.logs)[0]['uncertain'],1)
        self.assertTrue(path.exists())

    def test_folder_setup_retains_user_data(self):
        with patch.object(s,'DIRS',['one','two']): s.setup([self.dst])
        (self.dst/'one/private').write_text('keep')
        self.assertGreater(self.undo()[1],0)
        self.assertTrue((self.dst/'one/private').exists())
        self.assertFalse((self.dst/'two').exists())
