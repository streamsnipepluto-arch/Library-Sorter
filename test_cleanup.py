"""Disposable, inert fixtures for Downloads and Desktop organization."""
from pathlib import Path
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import cleanup
import filing_rules
import pipelines as pp
import receipts
import sorter as fs
import volumes
import weekly


class Cleanup(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.src=self.base/'Downloads'
        self.src.mkdir()
        self.root=self.base/'Library'
        self.paths=[volumes.key(self.src)]
        pp.save(self.base,self.paths,pp.CLEANUP)

    def file(self,name,data=None,age=900):
        path=self.src/name
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(name.encode() if data is None else data)
        t=time.time()-age
        os.utime(path,(t,t))
        return path

    def prepare(self,rules=()):
        with weekly.Index(self.base) as index:
            config=pp.sources(self.paths,index.mounts,pp.load(self.base))
            rows,self.notes=fs.scan([(self.src,self.root)],index=index,rules=rules,config=config)
            self.filed=index.filed
        pp.prepare(rows,config,self.base,index.mounts,fs,self.notes)
        return {r.src.name:r for r in rows}

    def test_routes(self):
        destinations={'CS101 homework 1.pdf':'03_Assignments','report.pdf':'13_Documents',
                      'book.epub':'01_Books','deck.pptx':'15_Presentations','data.csv':'14_Spreadsheets',
                      'Photo.PNG':'09_Reference Images','Screenshot 2026.jpeg':'03_Screenshots',
                      'Screen_Recording_12.mp4':'04_Screen Recordings','pack.tar.gz':'12_Archives',
                      'font.otf':'04_Fonts','mesh.stl':'05_3D Printing','logo.svg':'03_Graphic Design',
                      'capture.cr3':'01_Photography','ambience.wav':'05_Audio'}
        for name in destinations:
            self.file(name)
        rows=self.prepare()
        for name,end in destinations.items():
            r=rows[name]
            self.assertTrue(r.checked,(name,r.reason))
            self.assertIn(r.folder,fs.DIRS)
            self.assertTrue(r.folder.endswith(end),name)
        self.assertFalse(self.root.exists())

    def test_loose_only_and_opt_in(self):
        for name in ('kit.zip','tool.msi','folder/notes.txt','folder/sub/Resume.pdf','file.zip.part',
                     'music.mp3.crdownload','web.url','link.lnk','script.cmd','~$doc.docx'):
            self.file(name)
        self.assertEqual(set(self.prepare()),{'kit.zip','tool.msi'})
        regular=fs.scan([(self.src,self.root)])[0]
        self.assertEqual({r.src.name for r in regular},{'notes.txt','Resume.pdf'})

    def test_review(self):
        for name in ('CS101 PHYS105.pdf','CS999 hw1.pdf','homework 2.pdf','passport.pdf','tax.xlsx',
                     'bank statement.jpg','app.exe','kit.part01.rar','file.exe.pdf'):
            self.file(name)
        self.file('empty.zip',b'')
        rows=self.prepare()
        self.assertEqual(len(rows),10)
        self.assertTrue(all(r.status=='Review' and not r.checked for r in rows.values()))

    def test_installer_individual_only(self):
        for name in ('Setup.exe','EditorInstaller64.EXE','tools.msi','store.msix'):
            self.file(name)
        rows=self.prepare()
        self.assertEqual(len(rows),4)
        for r in rows.values():
            self.assertTrue(pp.individual(r))
            self.assertFalse(r.checked)
            self.assertTrue(r.folder.endswith('10_Software Installers'))

    def test_quiet_period_and_new_partial(self):
        self.file('fresh.zip',age=0)
        self.file('clock.txt',age=-600)
        self.file('waiting.pdf')
        self.file('waiting.pdf.part')
        self.file('normal.zip')
        rows=self.prepare()
        for name in ('fresh.zip','clock.txt','waiting.pdf'):
            self.assertEqual(rows[name].status,'Unchecked')
        self.assertTrue(rows['normal.zip'].checked)
        self.file('normal.zip.crdownload')
        with receipts.Receipt(self.base,'COPY') as log,self.assertRaises(ValueError):
            fs.transfer(rows['normal.zip'],False,log)
        self.assertFalse(self.root.exists())
        with patch.object(cleanup.time,'time_ns',return_value=time.time_ns()+600*10**9):
            self.assertTrue(self.prepare()['fresh.zip'].checked)

    def test_rules_and_protected_project(self):
        for name in ('item.zip','manual.txt','skip.csv','setup.msi'):
            self.file(name)
        rules=[filing_rules.Rule('Send','Suggest folder','00_Inbox',extensions='zip msi'),
               filing_rules.Rule('Keep','Review',extensions='txt'),
               filing_rules.Rule('Leave','Exclude',extensions='csv')]
        rows=self.prepare(rules)
        self.assertEqual(rows['item.zip'].folder,'00_Inbox')
        self.assertFalse(rows['manual.txt'].checked)
        self.assertFalse(rows['setup.msi'].checked)
        self.assertNotIn('skip.csv',rows)
        self.file('scene.blend')
        self.assertFalse(self.prepare())
        self.assertTrue(self.notes)

    def test_repeated_copy_and_collision(self):
        original=self.file('package.zip')
        r=self.prepare()['package.zip']
        with receipts.Receipt(self.base,'COPY') as journal:
            self.assertEqual(fs.transfer(r,False,journal),'Verified copy')
        self.assertFalse(self.prepare())
        self.assertEqual(self.filed,1)
        self.file('another.7z',original.read_bytes())
        self.assertEqual(self.prepare()['another.7z'].status,'Duplicate')
        (self.src/'another.7z').unlink()  # Isolate the occupied name from duplicate selection.
        r.dst.write_bytes(b'changed destination')
        self.assertEqual(self.prepare()['package.zip'].status,'Conflict')
        self.assertEqual(r.dst.read_bytes(),b'changed destination')

    def test_move_and_undo(self):
        original=self.file('manual.zip')
        row=self.prepare()['manual.zip']
        with patch.object(fs,'rename_new',os.rename):
            with receipts.Receipt(self.base,'MOVE') as log:
                self.assertEqual(fs.transfer(row,True,log),'Moved')
            self.assertFalse(original.exists())
            self.assertEqual(receipts.undo(self.base,log.batch,fs.restore_entry)[1],0)
        self.assertFalse(row.dst.exists())
        self.assertEqual(original.read_bytes(),b'manual.zip')
