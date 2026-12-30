import json
from types import SimpleNamespace
import unittest

import migration_diagnostics as diag
import migration_readiness as engine
from test_migration_multi import Fixture


class Diagnostics(Fixture,unittest.TestCase):
    def run_project(self,code):
        report = self.project({'main.py':code})
        review = engine.preview(engine.setup.Plan(report,()),'main.py')
        return engine.verify(review,approved=True,launch=True)

    def test_private_missing_import(self):
        result = self.run_project('print("token=private123")\nimport confidential_private_module_787')
        self.assertEqual(result.repair.category,'packages')
        self.assertEqual(result.repair.stage,'Launch')
        path = engine.setup.save(result,self.workspace)
        raw = path.read_text()
        self.assertNotIn('private123',raw)
        self.assertNotIn('confidential_private',raw)
        self.assertFalse(json.loads(raw)['repair_plan']['applied'])
        self.assertFalse(self.validate().issues)

    def test_compile_prevents_launch(self):
        result = self.run_project('def broken(:')
        self.assertEqual(result.repair.category,'syntax')
        self.assertEqual(result.steps[-1].state,'Not run')
        self.assertEqual(result.repair.stage,'Compile')

    def test_success_ignores_output(self):
        result = self.run_project('print("ModuleNotFoundError: misleading")')
        self.assertIsNone(result.document()['repair_plan'])

    def test_loud_failure(self):
        result = self.run_project('import sys\nsys.stdout.buffer.write(b"x"*2000000+b"\\n")\n'
                                  'sys.stdout.flush()\nimport missing_89_demo')
        self.assertTrue(result.repair.truncated)
        self.assertEqual(result.repair.category,'packages')

    def test_unknown(self):
        result = self.run_project('raise SystemExit(12)')
        self.assertEqual(result.repair.category,'unknown')
        self.assertEqual(result.steps[-1].code,12)

    def test_boundaries(self):
        sample = diag.Sample()
        sample.add(b'a'*(diag.WINDOW*4))
        sample.add(b'\xff')
        self.assertEqual(len(sample.head)+len(sample.tail),65536)
        self.assertTrue(sample.truncated)
        self.assertTrue(sample.lines().endswith('\ufffd'))

    def test_signals(self):
        cases = [('Cargo','error[E0425]: cannot find value','compiler'),
                 ('Cargo','error: no matching package named example','packages'),
                 ('NuGet','error NU1004: lock file','lock'),
                 ('NuGet','error NETSDK1045: sdk','sdk'),
                 ('NuGet','error CS0103: name','compiler'),
                 ('Node','Error: Cannot find module secret','packages'),
                 ('Node','\x1b[31mSyntaxError:\x1b[0m invalid','syntax'),
                 ('Node','ModuleNotFoundError: wrong language','unknown')]
        for kind,text,expected in cases:
            with self.subTest(kind=kind,text=text):
                sample = diag.Sample()
                sample.add(text.encode())
                review = SimpleNamespace(kind=kind,folder='prepared')
                plan = diag.diagnose(review,engine.Step('Build','Failed',1),sample)
                self.assertEqual(plan.category,expected)
                self.assertNotIn('secret',repr(plan))
                self.assertEqual(diag.diagnose(review,engine.Step('Build','Timed out'),sample).category,'timeout')
