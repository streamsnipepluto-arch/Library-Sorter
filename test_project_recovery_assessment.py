from dataclasses import replace
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import project_recovery_assessment as engine
import test_recovery_readiness as fixtures


class Evidence(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.RecoveryTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def report(self):
        return engine.evaluate(self.f.review())

    def node(self):
        src = self.f.src
        (src/'package.json').write_text('{"engines":{"node":"20"}}')
        (src/'package-lock.json').write_text('{}')
        self.f.save()

    def test_score_and_real_drill(self):
        self.node()
        report = self.report()
        row, = report.rows
        self.assertEqual(row.score,55)
        self.assertEqual(row.decision[1],'Unknown')
        checked = engine.compare(report,row,self.f.src)
        self.assertEqual(checked.rows[0].score,80)
        after = engine.recovery.rehearse(checked.review,self.f.scratch)
        result = replace(checked.rows[0],project=after.projects[0])
        self.assertEqual(result.score,100)
        self.assertEqual(result.decision[0],'Review setup')
        self.assertNotIn('private fixture',result.details())
        self.f.clean()

    def test_source_changes_and_approval_boundary(self):
        f = self.f
        with patch.object(engine.backup,'scan',side_effect=AssertionError):
            report = self.report()
            with self.assertRaises(ValueError):
                engine.compare(report,report.rows[0],f.dest)
        (f.src/'code.py').write_bytes(b'modified')
        (f.src/'new.py').write_bytes(b'NEW')
        (f.src/'.env').unlink()
        (f.src/'empty').rmdir()
        row, = engine.compare(report,report.rows[0],f.src).rows
        self.assertEqual(row.comparison,engine.Comparison(('new.py',),('code.py',),('.env',),1))
        self.assertEqual(row.decision[0],'Source differs')
        self.assertEqual(row.score,40)
        self.assertIsNone(report.rows[0].comparison)

    def test_missing_lock_and_external_git(self):
        self.node()
        nested = self.f.src/'nested'
        nested.mkdir()
        (nested/'package.json').write_text('{}')
        (nested/'.git').write_text('gitdir: private fixture')
        self.f.save()
        row, = self.report().rows
        self.assertIn(('nested/package.json',False),row.locks)
        self.assertEqual(row.decision[0],'Setup blocked')
        self.assertNotIn('private fixture',row.details())

    def test_failed_drill_overrides_score(self):
        self.node()
        report = self.report()
        row, = engine.compare(report,report.rows[0],self.f.src).rows
        with patch.object(engine.backup,'restore',side_effect=ValueError('fixture')):
            review = engine.recovery.rehearse(report.review,self.f.scratch)
        failed = replace(row,project=review.projects[0])
        self.assertEqual(failed.score,80)
        self.assertEqual(failed.decision[1],'Critical')

    def test_damaged_and_disappearing_index(self):
        f = self.f
        before = f.review()
        file = engine.backup.read_index(f.first)[2][0]
        engine.backup.object_path(f.vault,file.digest).unlink()
        row, = self.report().rows
        self.assertEqual(row.score,0)
        self.assertEqual(row.decision[1],'Critical')
        f.first.unlink()
        self.assertEqual(engine.evaluate(before).rows[0].score,0)

    def test_cancel_and_vault_change(self):
        report = self.report()
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            engine.evaluate(report.review,cancel=stop)
        with self.assertRaises(Cancelled):
            engine.compare(report,report.rows[0],self.f.src,cancel=stop)
        with self.assertRaises(ValueError):
            engine.evaluate(replace(report.review,identity=()))

    def test_external_dependency_overrides_lock(self):
        src = self.f.src
        (src/'package.json').write_text('{"engines":{"node":"20"},"dependencies":{"demo":"file:../private"}}')
        (src/'package-lock.json').write_text('{}')
        self.f.save()
        row, = self.report().rows
        self.assertEqual(row.decision[:2],('External inputs','High'))
        self.assertNotIn('../private',row.details())
