from pathlib import Path
from unittest import TestCase

from project_dashboard import Entry
from development_discovery import Project
from github_reconciliation import Finding
from project_protection import plan
from project_risk import assess, from_registry
from test_project_risk import entry


def checklist(row):
    return '\n'.join(s.task for s in plan(row))


class ProtectionTests(TestCase):
    def test_combined_risks_order_and_no_duplicate_steps(self):
        item = assess(entry(state='Detached or unborn', work='Changes',
                            issues=('Diverged', 'Ahead', 'Ahead')), True)
        steps = plan(item)
        self.assertEqual(steps, plan(item))
        self.assertEqual(len(set(steps)), len(steps))
        text = checklist(item)
        self.assertEqual(text.count('Record local branch'), 1)
        self.assertLess(text.index('unstaged'), text.index('reconciling'))
        self.assertIn('detached commits', text)
        self.assertEqual(steps[-1].phase, 'Verify')

    def test_cached_and_incomplete(self):
        text = checklist(assess(entry(state='Ahead'), False, partial=True))
        self.assertIn('live comparison', text)
        self.assertIn('skipped paths', text)

    def test_aligned_still_requires_restore(self):
        text = checklist(assess(entry(), True))
        for term in ('ignored assets', 'stashes', 'Restore', 'encrypted'):
            self.assertIn(term, text)

    def test_no_checkout(self):
        row = assess(Entry(None, None, Finding(None, 'org/demo', 'No checkout seen')), True)
        self.assertEqual([s.phase for s in plan(row)], ['Locate', 'Recover', 'Verify'])

    def test_zip_and_component(self):
        def describe(kind):
            return checklist(assess(Entry(Project(Path('demo'), kind, (), ()), None, None), False))
        self.assertIn('archive integrity', describe('ZIP candidate'))
        self.assertNotIn('Git directory', describe('ZIP candidate'))
        for kind in ('Component', 'Loose source', 'Project'):
            self.assertIn('parent workspace', describe(kind))

    def test_offline_and_missing(self):
        for state in ('Missing', 'Unchanged'):
            p = dict(id=1, root=1, path='app', kind='Project', state=state, files=1,
                     last_seen=1700000000000000000)
            row, = from_registry([p], {1: Path('Work')}, {1: 'Offline'}, {1: {'action': 'Modified'}})
            steps = plan(row)
            self.assertEqual(steps[0].phase, 'Locate')
            self.assertEqual(any(s.phase == 'Recover' for s in steps), state == 'Missing')
            self.assertNotIn('Copy the working files', checklist(row))
            self.assertIn('before marking it reviewed', checklist(row))
