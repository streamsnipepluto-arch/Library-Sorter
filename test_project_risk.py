"""Assess evidence conservatively without starting a scan or changing history."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from development_discovery import Inventory, Project
from github_reconciliation import Finding
from project_dashboard import Dashboard, Entry, Options
from project_intelligence import Profile
import project_risk as risk


def entry(name='app', state='Same tip', work='No changes seen', issues=()):
    path = Path(name)
    return Entry(Project(path, 'Git marker', ('.git directory',), (('Python', 3),)), None,
                 Finding(path, 'org/'+name, state, work, ('feature/demo · '+state,), issues=issues))


class RiskTests(TestCase):
    def test_priority_and_secondary_evidence(self):
        row = risk.assess(entry(state='Detached or unborn', work='Changes',
                                issues=('Detached or unborn', 'Diverged', 'Ahead')), True)
        self.assertEqual(row.level, risk.PROTECT)
        self.assertEqual([s.reason for s in row.signals],
                         ['Uncommitted changes', 'Diverged', 'Ahead', 'Detached or unborn'])
        self.assertTrue(row.contains('feature/demo'))
        self.assertTrue(row.contains('diverged'))

    def test_cached_vs_live(self):
        for state in ('Ahead', 'Diverged'):
            self.assertEqual(risk.assess(entry(state=state), False).level, risk.INVESTIGATE)
            self.assertEqual(risk.assess(entry(state=state), True).level, risk.PROTECT)
        self.assertEqual(risk.assess(entry(), False).level, risk.VERIFY)
        self.assertEqual(risk.assess(entry(), True).level, risk.ALIGNED)
        self.assertEqual(risk.assess(entry(state='Branch absent'), True).level, risk.PROTECT)

    def test_no_false_alignment(self):
        for state in ('No remotes', 'Review origin', 'Different tip', 'Behind', 'Git check failed',
                      'Outside inventory', 'No cached ref', 'GitHub check failed', 'Unknown'):
            self.assertNotEqual(risk.assess(entry(state=state), True).level, risk.ALIGNED)
        for work in ('Changes', 'Unchecked', 'Check failed'):
            self.assertNotEqual(risk.assess(entry(work=work), True).level, risk.ALIGNED)
        self.assertEqual(risk.assess(entry(), True, partial=True).level, risk.VERIFY)

    def test_profile_warnings_and_duplicates(self):
        e = entry(work='Changes')
        p = Profile(e.project.path, None, 3, warnings={'Read limit'}, matches=(Path('copy'),))
        row = risk.assess(Entry(e.project, p, e.finding), True)
        self.assertEqual(row.level, risk.PROTECT)
        self.assertIn(risk.GAPS, row.signals)
        self.assertTrue(row.contains('read limit'))

    def test_remote_archive_and_discovery_only(self):
        remote = Entry(None, None, Finding(None, 'org/remote', 'No checkout seen'))
        self.assertEqual(risk.assess(remote, True).level, risk.VERIFY)
        for kind, expected in [('Loose source', risk.INVESTIGATE), ('Project', risk.INVESTIGATE),
                               ('ZIP candidate', risk.VERIFY), ('Component', risk.VERIFY),
                               ('Git marker', risk.VERIFY)]:
            project = Project(Path('sample'), kind, (), ())
            self.assertEqual(risk.assess(Entry(project, None, None), False).level, expected)

    def test_filtered_dashboard_order_and_no_rescan(self):
        rows = (entry('last'), entry('first', 'Ahead', 'Changes'), entry('second', 'Diverged'))
        inventory = Inventory(Path('root'), (), 1, (), False)
        d = Dashboard(inventory, Options(git=True, live=True), rows)
        with patch('project_dashboard.build', side_effect=AssertionError):
            self.assertEqual([r.name for r in risk.from_dashboard(d)], ['first', 'second', 'last'])
            self.assertEqual(risk.from_dashboard(d, []), [])

    def test_registry_offline_and_pending(self):
        p = dict(id=1, root=1, path='demo', kind='Git marker', state='Unchanged', files=1,
                 last_seen=1700000000000000000)
        paths = {1: Path('Workspace')}
        status = {1: 'Offline'}
        row, = risk.from_registry([p], paths, status, {})
        self.assertEqual(row.level, risk.VERIFY)
        self.assertFalse(row.contains('missing'))
        alert = {1: {'action': 'Modified'}}
        row, = risk.from_registry([p], paths, status, alert)
        self.assertEqual(row.level, risk.INVESTIGATE)
        self.assertTrue(row.contains('pending'))
        self.assertIn(1, alert)
        p['state'] = 'Missing'
        row, = risk.from_registry([p], paths, status, {})
        self.assertEqual(row.signals[0].reason, 'Missing at last scan')
        self.assertTrue(row.contains('offline'))

    def test_registry_first_observation_is_not_a_change(self):
        p = dict(id=1, root=1, path='app', kind='Git marker', state='New', files=5,
                 last_seen=1700000000000000000)
        row, = risk.from_registry([p], {1: Path('Code')}, {1: 'Complete'}, {})
        self.assertEqual(row.signals, (risk.GIT_UNKNOWN,))
