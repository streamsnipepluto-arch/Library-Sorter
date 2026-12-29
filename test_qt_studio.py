"""Disposable Qt desktop tests, including a real Git fast-forward in a local repository."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
from unittest.mock import patch
import unittest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import qt_desktop as q
import launcher


class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = q.QApplication.instance() or q.QApplication([])
        cls.app.setStyleSheet(q.STYLE)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root/'Reports'
        self.folder.mkdir()
        for ctx in (patch.object(q.fs,'logdir',return_value=self.folder),
                    patch.object(q.fs,'defaults',return_value=[]),
                    patch.dict(os.environ,LOCALAPPDATA=str(self.root))):
            ctx.start()
            self.addCleanup(ctx.stop)
        if os.name!="nt":
            rename = patch.object(q.fs,"rename_new",side_effect=os.rename)
            rename.start()
            self.addCleanup(rename.stop)
        self.w = q.Studio()
        self.addCleanup(self.w.close)
        self.errors = []
        self.w.warn = self.errors.append
        self.w.show()

    def wait(self):
        deadline = time.monotonic()+30
        while self.w.worker:
            self.app.processEvents()
            time.sleep(.01)
            self.assertLess(time.monotonic(),deadline)
        self.assertFalse(self.errors)

    def test_pages_and_orbit(self):
        for n in range(10):
            self.w.page(n)
            self.app.processEvents()
            self.assertFalse(self.w.grab().isNull())
            self.assertEqual(self.w.title.text(),self.w.pages[n])
        orbit = q.qt_space.explorer()
        orbit.populate([('Downloads',1),('Footage',5)])
        orbit.grab()
        self.assertEqual(len(orbit.hit),3)
        self.assertEqual(len(q.qt_space.mesh()),20*32*6*12)
        before = orbit.scene()
        orbit.angle += .5
        self.assertNotEqual(before,orbit.scene())

    def test_week_preview_and_decline(self):
        source = self.root/'Downloads'
        source.mkdir()
        pdf = source/'Resume.pdf'
        pdf.write_bytes(b'disposable')
        os.utime(pdf,(1600000000,1600000000))
        self.w.sources = [q.volumes.key(source)]
        self.w.save()
        with patch.object(q.fs,'scan',wraps=q.fs.scan) as scan:
            self.w.week()
            self.wait()
            self.assertTrue(scan.called)
        self.assertEqual(self.w.title.text(),'Weekly preview')
        self.assertTrue(self.w.staged[0])
        with patch.object(self.w,'confirm',return_value=False),patch.object(q.fs,'execute_batch') as run:
            self.w.approve()
            run.assert_not_called()
        self.assertTrue(pdf.is_file())
        self.assertFalse(q.receipts.history(self.folder))

    def test_safe_execution_and_undo(self):
        source = self.root/'Downloads'
        source.mkdir()
        pdf = source/'Resume.pdf'
        pdf.write_bytes(b'disposable')
        os.utime(pdf,(1600000000,1600000000))
        self.w.sources = [q.volumes.key(source)]
        self.w.save()
        real_scan = q.fs.scan
        def bounded(pairs,*args,**kwargs):
            return real_scan([(source,self.root/'Library')],*args,**kwargs)
        with patch.object(q.fs,'scan',bounded):
            rows,settings,_ = q.fs.build_preview(self.w.sources,lambda _:None)
        batch = [r for r in rows if r.checked]
        self.assertTrue(batch)
        self.assertTrue(all(r.dst.is_relative_to(self.root) for r in batch))
        q.commit_week(batch,settings,lambda _:None)
        self.assertEqual(batch[0].dst.read_bytes(),pdf.read_bytes())
        receipt, = q.receipts.history(self.folder)
        self.assertEqual(q.receipts.undo(self.folder,receipt['batch'],q.fs.restore_entry)[1],0)
        self.assertTrue(pdf.exists())
        self.assertFalse(batch[0].dst.exists())

    def test_purge_requires_explicit_confirmation(self):
        from types import SimpleNamespace
        self.w.page(8)
        self.wait()
        report = SimpleNamespace(batch='test',items=[object()])
        self.w.bin_report = report
        view = self.w.content.findChild(q.QTableWidget)
        q.fill(view,[('item','In bin','3 B','')])
        view.selectRow(0)
        candidate = q.quarantine.Candidate(1,self.root/'original',self.root/'bin',self.root/'keep',(0,1,3,0),(),'test')
        plan = q.quarantine.Preview('test',(candidate,),())
        btn = next(b for b in self.w.content.findChildren(q.QPushButton) if b.text().startswith('Preview purge'))
        with patch.object(q.quarantine,'preview',return_value=plan), patch.object(q.quarantine,'execute') as execute, patch.object(q.QDialog,'exec',return_value=q.QDialog.Rejected) as dialog:
            btn.click()
            self.wait()
            dialog.assert_called_once()
            execute.assert_not_called()

    def test_updates_need_consent(self):
        with patch.object(self.w,'confirm',return_value=False): self.w.toggle_updates()
        self.assertFalse(launcher.marker().exists())
        with patch.object(self.w,'confirm',return_value=True): self.w.toggle_updates()
        self.assertTrue(launcher.marker().exists())
        self.w.toggle_updates()
        self.assertFalse(launcher.marker().exists())

    def test_clean_fast_forward(self):
        origin = self.root/'repo'
        clone = self.root/'clone'
        def git(*args):
            subprocess.run(['git',*args],check=True,capture_output=True)
        git('init','-b','main',origin)
        def commit(value):
            (origin/'file').write_text(value)
            git('-C',origin,'add','file')
            git('-C',origin,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-m',value)
        commit('one')
        git('clone',origin,clone)
        commit('two')
        self.assertIn('Skipped',launcher.update(clone))
        url = subprocess.check_output(['git','-C',clone,'remote','get-url','origin'],text=True).strip()
        with patch.object(launcher,'ORIGIN',url):
            self.assertIn('Updated',launcher.update(clone))
            self.assertEqual((clone/'file').read_text(),'two')
            (clone/'file').write_text('custom')
            commit('three')
            self.assertIn('Skipped',launcher.update(clone))
            self.assertEqual((clone/'file').read_text(),'custom')
