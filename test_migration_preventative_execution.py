from dataclasses import replace
from threading import Event
import unittest
from unittest.mock import patch
import zipfile

from duplicates import Cancelled
import migration_import as importer
import migration_preventative_execution as engine
import migration_readiness as checks
from test_migration_multi import Fixture


class Execution(Fixture,unittest.TestCase):
    def pins(self,build=False):
        (self.source/'requirements.txt').write_bytes(b'\xef\xbb\xbfDemo_Pkg==1.0\r\n# keep\r\ndemo-pkg==2.0\r\nother>=1\r\n')
        self.zip = self.build()
        plan = importer.preview(self.zip,self.workspace,'new',directory=self.workspace)
        if build:
            self.root = importer.restore(plan)
            report = self.validate()
            plan = checks.preview(checks.setup.Plan(report,()),'index.py',directory=self.workspace)
        step = next(s for s in engine.planner.build(plan.forecast).steps if s.rule=='pins')
        item = engine.inspect(plan,step)
        return engine.prepare(item,'demo-pkg==2.0')

    def lock(self):
        self.project({'web/package.json':'{"dependencies":{"demo":"^2.0.0"}}',
                      'web/package-lock.json':'{"lockfileVersion":3,"packages":{"node_modules/demo":{"version":"1.0.0"}}}'})
        plan = importer.preview(self.zip,self.workspace,'third',directory=self.workspace)
        step = next(s for s in engine.planner.build(plan.forecast).steps if s.rule=='lock')
        return engine.inspect(plan,step)

    def test_trial_approval_and_publish(self):
        trial = self.pins()
        before = self.zip.read_bytes()
        with self.assertRaises(ValueError):
            engine.execute(trial)
        with self.assertRaises(ValueError):
            engine.execute(trial,approved=True,parent=self.workspace)
        with patch('subprocess.Popen',side_effect=AssertionError):
            result = engine.execute(trial,approved=True)
            self.assertTrue(result.improved)
            self.assertFalse(result.saved)
            kept = engine.execute(trial,approved=True,parent=self.workspace,passed=result)
        self.assertEqual(self.zip.read_bytes(),before)
        self.assertNotEqual(kept.saved,self.zip)
        copy = importer.preview(kept.saved,self.workspace,'corrected',directory=self.workspace)
        self.assertEqual(copy.digest,kept.digest)
        self.assertFalse(any(f.rule=='pins' for f in copy.forecast.rows))
        root = importer.restore(copy)
        self.assertEqual((root/'requirements.txt').read_bytes(),b'\xef\xbb\xbf# keep\r\ndemo-pkg==2.0\r\nother>=1\r\n')
        self.assertEqual((root/'assets/tile').read_bytes(),b'mesh')
        self.assertFalse(list(self.workspace.glob('ls-prevent-*')))

    def test_lock_snapshot_and_failure(self):
        item = self.lock()
        replacement = self.workspace/'package-lock.json'
        replacement.write_bytes(item.data.replace(b'1.0.0',b'2.3.0'))
        trial = engine.prepare(item,replacement)
        replacement.write_bytes(item.data.replace(b'1.0.0',b'3.0.0'))
        self.assertTrue(engine.execute(trial,approved=True).improved)
        failed = engine.prepare(item,replacement)
        result = engine.execute(failed,approved=True)
        self.assertFalse(result.improved)
        with self.assertRaises(ValueError):
            engine.execute(failed,approved=True,parent=self.workspace,passed=result)
        replacement.write_bytes(b'{"lockfileVersion":3,"packages":{"":{"dependencies":{"demo":"^1.0.0"}}}}')
        with self.assertRaises(ValueError):
            engine.prepare(item,replacement)
        replacement.write_bytes(b'{"packages":{},"packages":{},"lockfileVersion":3}')
        with self.assertRaises(ValueError):
            engine.prepare(item,replacement)
        self.assertFalse(list(self.workspace.glob('Preventative-*.zip')))

    def test_cancel_and_changed_archive(self):
        trial = self.pins()
        cancel = Event()
        with self.assertRaises(Cancelled):
            engine.execute(trial,lambda msg:cancel.set(),cancel,approved=True)
        with zipfile.ZipFile(self.zip,'a') as z:
            z.comment = b'changed'
        with self.assertRaises(ValueError):
            engine.execute(trial,approved=True)

    def test_restored_and_destination_guard(self):
        trial = self.pins(True)
        result = engine.execute(trial,approved=True)
        with self.assertRaises(ValueError):
            engine.execute(trial,approved=True,parent=self.root/'assets',passed=result)
        (self.root/'index.py').write_bytes(b'edited')
        with self.assertRaises(ValueError):
            engine.execute(trial,approved=True)
        self.assertEqual((self.root/'index.py').read_bytes(),b'edited')
        self.assertFalse(engine.eligible(replace(trial.item.step,after=(1,))))
        self.assertFalse(engine.eligible(replace(trial.item.step,rule='history')))
