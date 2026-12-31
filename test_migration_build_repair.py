from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import migration_build_repair as repair
from test_migration_multi import Fixture


class BuildRepair(Fixture,unittest.TestCase):
    def trial(self,code='pass',source='if :'):
        report = self.project({'main.py':source})
        review = repair.checks.preview(repair.checks.setup.Plan(report,()),'main.py')
        before = repair.checks.verify(review,approved=True,launch=True)
        self.file = self.workspace/'fixed.py'
        self.file.write_text(code)
        return repair.prepare(before,original=self.root/'main.py',replacement=self.file)

    def test_accept_rebuilds_clean_copy(self):
        trial = self.trial('open("trial-only","w").close() # confidential-test-string')
        self.file.write_text('raise RuntimeError()')
        result = repair.execute(trial,approved=True,launch=True)
        self.assertEqual(result.outcome,'All checks passed')
        with self.assertRaises(ValueError):
            repair.accept(result,self.workspace)
        with self.assertRaises(ValueError):
            repair.accept(result,self.root,approved=True)
        with patch.object(repair.checks,'invoke',side_effect=AssertionError):
            copy = repair.accept(result,self.workspace,approved=True)
        self.assertFalse((copy/'trial-only').exists())
        self.assertEqual((copy/'main.py').read_bytes(),trial.correction.data)
        self.assertFalse(self.validate().issues)
        receipt = repair.checks.setup.save(result,self.workspace).read_text()
        self.assertNotIn('confidential-test-string',receipt)
        self.assertNotIn(str(self.workspace),receipt)
        self.assertIn(trial.correction.digest,receipt)

    def test_later_failure_blocks_acceptance(self):
        result = repair.execute(self.trial('raise SystemExit(7)'),approved=True,launch=True)
        self.assertEqual(result.outcome,'Later failure')
        with self.assertRaises(ValueError):
            repair.accept(result,self.workspace,approved=True)

    def test_build_only(self):
        result = repair.execute(self.trial(),approved=True)
        self.assertEqual(result.outcome,'Build checks passed')
        self.assertEqual(result.after.steps[-1].state,'Not run')

    def test_launch_needs_new_consent(self):
        trial = self.trial(source='import missing_trial_123')
        with patch.object(repair.checks,'invoke') as run:
            with self.assertRaises(ValueError):
                repair.execute(trial,approved=True)
            with self.assertRaises(ValueError):
                repair.execute(trial,launch=True)
            run.assert_not_called()

    def test_regression(self):
        trial = self.trial('if :','import missing_trial_123')
        result = repair.execute(trial,approved=True,launch=True)
        self.assertEqual(result.outcome,'Regression')
        self.assertFalse(result.passed)

    def test_unchanged_failure(self):
        result = repair.execute(self.trial('if nope : :'),approved=True)
        self.assertEqual(result.outcome,'Still failing')
        self.assertFalse(result.passed)

    def test_stale_or_cancelled(self):
        trial = self.trial()
        event = Event()
        event.set()
        with self.assertRaises(Cancelled):
            repair.execute(trial,cancel=event,approved=True)
        result = repair.execute(trial,approved=True)
        (self.root/'main.py').write_text('print("edited")')
        with self.assertRaises(ValueError):
            repair.accept(result,self.workspace,approved=True)
        self.assertFalse(list(self.workspace.glob('Repaired-*')))
        self.assertFalse(list(self.workspace.glob('.repair-*')))
        with self.assertRaises(ValueError):
            repair.execute(trial,approved=True)

    def test_invalid_replacements(self):
        before = self.trial().before
        for path in [self.root/'main.py',self.workspace/'fixed.py']:
            with self.assertRaises(ValueError):
                repair.prepare(before,original=path,replacement=self.root/'main.py')
        self.file.write_bytes(b'\0')
        with self.assertRaises(ValueError):
            repair.prepare(before,original=self.root/'main.py',replacement=self.file)

    def test_manual_only(self):
        with self.assertRaisesRegex(ValueError,'manual review'):
            self.trial(source='raise SystemExit(12)')
