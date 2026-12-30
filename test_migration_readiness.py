from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import migration_readiness as engine
from test_migration_multi import Fixture


class Readiness(Fixture,unittest.TestCase):
    def example(self,code='pass'):
        report = self.project({'main.py':code})
        return engine.preview(engine.setup.Plan(report,()),'main.py')

    def test_compile_only(self):
        review = self.example('raise RuntimeError()')
        result = engine.verify(review,approved=True)
        self.assertEqual([s.state for s in result.steps],['Passed','Not run'])
        path = engine.setup.save(result,self.workspace)
        self.assertNotIn(str(self.workspace),path.read_text())
        self.assertNotIn('RuntimeError',path.read_text())

    def test_disposable_launch(self):
        review = self.example('open("marker","w").close()')
        result = engine.verify(review,approved=True,launch=True)
        self.assertEqual([s.code for s in result.steps],[0,0])
        self.assertFalse((self.root/'marker').exists())
        self.assertFalse(self.validate().issues)

    def test_launch_failure(self):
        result = engine.verify(self.example('raise SystemExit(7)'),approved=True,launch=True)
        self.assertEqual(result.steps[-1].code,7)
        self.assertEqual(result.steps[-1].state,'Failed')

    def test_invalid_syntax(self):
        result = engine.verify(self.example('if :'),approved=True,launch=True)
        self.assertEqual([s.state for s in result.steps],['Failed','Not run'])

    def test_approval_and_drift(self):
        review = self.example()
        with patch.object(engine,'invoke') as invoke:
            with self.assertRaises(ValueError):
                engine.verify(review,launch=True)
            (self.root/'main.py').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                engine.verify(review,approved=True)
            invoke.assert_not_called()

    def test_timeout(self):
        review = self.example()
        self.assertIsNone(engine.invoke(review.tool,['-I','-c','import time;time.sleep(10)'],
                                        self.workspace,self.workspace,None,.1))
        with patch.object(engine,'invoke',return_value=None):
            result = engine.verify(review,approved=True,launch=True)
            self.assertEqual([s.state for s in result.steps],['Timed out','Not run'])

    def test_cancel(self):
        review = self.example()
        event = Event()
        event.set()
        with self.assertRaises(Cancelled):
            engine.verify(review,cancel=event,approved=True)

    def test_foreign_receipt(self):
        review = self.example()
        (self.workspace/'provision.json').write_text('{"schema":1,"package_sha256":"other"}')
        with self.assertRaisesRegex(ValueError,'different migration'):
            engine.preview(engine.setup.Plan(review.report,()),review.entry,self.workspace)

    def test_path_not_in_package(self):
        review = self.example()
        with self.assertRaises(ValueError):
            engine.preview(engine.setup.Plan(review.report,()),'../main.py')

    def test_changed_tool(self):
        review = self.example()
        with patch.object(engine.backup,'stream',return_value='changed'),patch.object(engine,'invoke') as invoke:
            with self.assertRaises(ValueError):
                engine.verify(review,approved=True)
            invoke.assert_not_called()
