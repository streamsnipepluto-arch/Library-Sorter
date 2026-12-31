from threading import Event
import shutil
import unittest

from duplicates import Cancelled
import migration_handoff as h
import migration_lifecycle as life
import test_migration_lifecycle as fixtures


class Handoff(unittest.TestCase):
    track = fixtures.Lifecycle.track

    def setUp(self):
        fixtures.Lifecycle.setUp(self)
        case = life.protect(self.base,self.case,self.index)
        self.case = life.attach(self.base,case,self.zip)
        self.remote = self.base/'receiving'
        self.remote.mkdir()
        self.folder = self.base/'delivery'
        self.folder.mkdir()
        self.sent = h.export(self.base,self.case,self.folder)
        shutil.copytree(self.sent.record.parent,self.remote/'private')
        self.packet = h.receive(self.remote/'private'/'handoff.json')
        plan = life.importer.preview(self.packet.archive,self.remote,'project')
        self.copy = life.importer.restore(plan)
        self.report = h.verify_copy(self.remote,self.packet,self.copy)

    def complete(self):
        return h.complete(self.remote,self.packet,self.report,self.remote,approved=True)

    def test_offline_roundtrip(self):
        self.assertEqual(self.packet.request,self.sent.request)
        self.assertEqual(len(life.tracked(self.remote)),1)
        self.assertFalse(life.cases(self.remote))
        offline = self.src.rename(self.base/'offline')
        result = self.complete()
        offline.rename(self.src)
        path = self.base/'returned.json'
        shutil.copyfile(result.path,path)
        self.remote.rename(self.base/'disconnected')
        self.sent.record.parent.rename(self.folder/'gone')
        receipt = h.inspect(self.base,self.case,path)
        saved = h.accept(self.base,self.case,receipt,approved=True)
        self.assertTrue(saved.closed)
        self.assertFalse(saved.copy)
        review = life.review(self.base,saved)
        self.assertEqual([s.state for s in review.stages],['Verified']*3+['Reported']*4+['Verified'])
        with self.assertRaises(ValueError):
            h.inspect(self.base,saved,path)
        self.assertTrue(self.src.exists())

    def test_path_privacy(self):
        result = self.complete()
        for file in (self.sent.record,result.path):
            text = file.read_text()
            for name in (str(self.base),'app.py','requirements.txt','project.zip','source','file.txt'):
                self.assertNotIn(name,text)

    def test_reissue(self):
        old = self.complete()
        h.export(self.base,self.case,self.folder)
        with self.assertRaises(ValueError):
            h.inspect(self.base,self.case,old.path)

    def test_approval(self):
        with self.assertRaises(ValueError):
            h.complete(self.remote,self.packet,self.report,self.remote)
        result = self.complete()
        with self.assertRaises(ValueError):
            h.accept(self.base,self.case,result)
        self.assertFalse(life.cases(self.base)[0].closed)

    def test_stale_source(self):
        result = self.complete()
        (self.src/'app.py').write_bytes(b'newer')
        with self.assertRaises(ValueError):
            h.accept(self.base,self.case,result,approved=True)

    def test_stale_destination(self):
        (self.copy/'app.py').write_bytes(b'edited')
        with self.assertRaises(ValueError):
            self.complete()
        self.assertFalse(list(self.remote.glob('Completion-*')))

    def test_unresolved_repair(self):
        (self.copy/'app.py').unlink()
        self.report = h.verify_copy(self.remote,self.packet,self.copy)
        with self.assertRaises(ValueError):
            self.complete()

    def test_different_zip(self):
        other = life.package.build(life.package.preview(life.package.portability.local(self.src)),
                                   self.folder,{'app.py'})
        shutil.copyfile(other,self.packet.archive)
        with self.assertRaises(ValueError):
            h.receive(self.packet.record)

    def test_tampering_and_unknown_fields(self):
        self.packet.record.write_bytes(self.packet.record.read_bytes()+b' ')
        with self.assertRaises(ValueError):
            h.receive(self.packet.record)
        path = self.folder/'malformed'
        h.write(path,dict(self.packet.request,path='elsewhere'))
        with self.assertRaises(ValueError):
            h.receive(path)

    def test_oversized(self):
        self.packet.record.write_bytes(b'0'*4097)
        with self.assertRaises(ValueError):
            h.receive(self.packet.record)

    def test_cancel(self):
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            h.export(self.base,self.case,self.folder,cancel=stop)
        self.assertEqual(h.active(self.base,self.case)[0],self.packet.request)
        self.assertEqual(len(list(self.folder.iterdir())),1)

    def test_stale_revision(self):
        result = self.complete()
        life.save(self.base,self.case)
        with self.assertRaises(ValueError):
            h.accept(self.base,self.case,result,approved=True)

    def test_no_writing_inside_projects(self):
        with self.assertRaises(ValueError):
            h.export(self.base,self.case,self.src)
        with self.assertRaises(ValueError):
            h.complete(self.remote,self.packet,self.report,self.copy,approved=True)

    def test_changed_receipt_after_review(self):
        result = self.complete()
        path = result.path
        path.unlink()
        h.write(path,dict(result.data,checked='2026-12-30T12:00:00+00:00'))
        with self.assertRaises(ValueError):
            h.accept(self.base,self.case,result,approved=True)
