"""Run only with temporary fixtures. Never targets the user's actual Libraries."""
import tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
import sorter as s

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.top=self.base/'Documents'
        self.top.mkdir()
        self.lib=self.base/'Library'
        self.report=self.base/'reports'; self.report.mkdir()
        p=patch.object(s,'logdir',return_value=self.report)
        p.start(); self.addCleanup(p.stop)
    def write(self,rel,data=b'sample'):
        f=self.top/rel; f.parent.mkdir(exist_ok=True,parents=True); f.write_bytes(data)
        return f
    def scan(self):
        return s.scan([(self.top,self.lib)])[0]
    def test_setup_idempotent(self):
        roots=[self.lib,self.base/'other'/'Library']
        s.setup(roots)
        p=self.lib/'00_Inbox'/'user.txt'; p.write_text('retain')
        self.assertIn('Created 0 ',s.setup(roots))
        self.assertEqual(p.read_text(),'retain')
        for root in roots:
            for d in s.DIRS: self.assertTrue((root/d).is_dir())
    def test_categories(self):
        for t,sub in [('Acme Studios Invoice 002','02_Financial'),('PHYS_105_Lab 2','04_Labs'),('CS101 HW3','03_Assignments'),('Fall 2026 MATH 202 notes','02_Notes'),('Pokémon inventory','01_Pokemon'),('Resume','Resume'),('SideProject','02_SideProject'),('Acme Studios/Invoice','02_Financial'),('Freelance/Project','03_Freelance')]:
            d,why=s.classify(t)
            self.assertIn(d,s.DIRS,t); self.assertTrue(d.endswith(sub),t)
        for t in ['Invoice','document123','CS101 PHYS105','MATH 202','Summer 2026 CS101','State University PHYS105','Acme passport','insurance','Resume tax return']:
            self.assertFalse(s.classify(t)[0],t)
    def test_application_and_repository_subtrees_stay_out_of_weekly_sort(self):
        for rel in ['Image-Line/FL Studio/sound.wav','Website/assets/icon.jpg',
                    'Game/Saved Games/manual.pdf','Site/index.html','Site/img/banner.jpg',
                    'Repo/pyproject.toml','Repo/Docs/report.pdf']:
            self.write(rel)
        safe=self.write('Coursework/Resume.pdf')
        self.assertEqual([r.src for r in self.scan()],[safe])

    def test_scope_preview(self):
        self.write('Resume.pdf')
        for f in ['Code/.git/config','Code/Resume.pdf','OneDrive/Resume.pdf','Backup/Resume.pdf','test.exe','~$Resume.docx','Unity/x.doc','App/.gitignore','App/package.json','App/Resume.doc']:
            self.write(f)
        self.assertEqual(len(self.scan()),1)
        self.assertFalse(self.lib.exists())
        self.assertFalse(self.scan()[0].checked)
    def test_collision(self):
        a=self.write('one/Resume.pdf'); self.write('two/Resume.pdf',b'other!')
        r,q=self.scan(); self.assertEqual(s.apply(r),'Verified copy')
        self.assertEqual(s.apply(r),'Same bytes - skipped')
        self.assertEqual(s.apply(q),'Name conflict - skipped')
        self.assertEqual(a.read_bytes(),r.dst.read_bytes())
    def test_changed(self):
        a=self.write('Resume.pdf'); r=self.scan()[0]; a.write_bytes(b'changed here')
        with self.assertRaises(ValueError): s.apply(r)
    def test_paths(self):
        self.write('Resume.pdf'); r=self.scan()[0]; r.folder='../bad'
        with self.assertRaises(ValueError): s.apply(r)
    def test_move_and_undo(self):
        def fake_rename(a,b):
            if b.exists(): raise FileExistsError()
            os.rename(a,b)
        with patch.object(s,'rename_new',fake_rename):
            a=self.write('Resume.pdf'); r=self.scan()[0]
            self.assertEqual(s.apply(r,True),'Moved')
            self.assertFalse(a.exists())
            a.write_bytes(b'new file')
            with self.assertRaises(FileExistsError): s.reverse(r,r.sig)
            a.unlink()
            self.assertEqual(s.reverse(r,r.sig),'Restored')
            self.assertEqual(a.read_bytes(),b'sample')
    def test_dual_drive(self):
        self.write('Resume.pdf')
        second=self.base/'D'/'Coursework'; second.mkdir(parents=True)
        (second/'CS101 lab.docx').write_bytes(b'lab')
        rows,notes=s.scan([(self.top,self.lib),(second,second.parent/'Library'),(self.top,self.lib)])
        self.assertEqual(len(rows),2)
        for r in rows: self.assertEqual(r.root.parent,r.src.parent.parent)
    def test_reparse(self):
        for attr in [2,4,0x400,0x1000,0x4000,0x40000,0x400000]:
            self.assertTrue(s.unsafe(type('St',(),dict(st_mode=0,st_file_attributes=attr))))
if __name__=='__main__': unittest.main()
