import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

import project_dashboard as db
import development_discovery as dev
from duplicates import Cancelled
from github_reconciliation import Finding


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.a = self.root/'one'/'app'
        self.b = self.root/'two'/'app'
        for path in (self.a, self.b):
            (path/'.git').mkdir(parents=True)
            (path/'app.py').write_text('pass')
            (path/'requirements.txt').write_text('requests>=2')

    def test_default_metadata_only(self):
        with patch.object(db, 'reconcile', side_effect=AssertionError), \
                patch.object(db, 'analyze', side_effect=AssertionError):
            data = db.build(self.root, db.Options())
        self.assertEqual(data.source, 'Git unchecked')
        self.assertEqual([e.review for e in data.entries], ['Unchecked']*2)
        self.assertEqual(dict(db.languages(data.entries)), {'Python': 2})

    def test_single_inventory_path_join_and_filters(self):
        remote = Finding(None, 'org/extra', 'No checkout seen')
        rows = (Finding(self.b, 'org/b', 'Ahead', 'Changes', ('topic · Ahead',)),
                remote, Finding(self.a, 'org/a', 'Same tip', 'No changes seen'))
        with patch.object(dev, 'discover', wraps=dev.discover) as scan, \
                patch.object(db, 'reconcile', return_value=rows) as git:
            data = db.build(self.root, db.Options(intelligence=True, git=True, live=True))
        scan.assert_called_once()
        self.assertIs(data.inventory, git.call_args.args[0])
        self.assertTrue(git.call_args.kwargs['live'])
        a, b, c = data.entries
        self.assertEqual((a.finding.repo, b.finding.repo, c.title), ('org/a', 'org/b', 'org/extra'))
        self.assertEqual((a.review, b.review), ('Compare', 'Local edits'))
        self.assertTrue(db.matches(a, 'Related', 'Python', 'requests'))
        self.assertTrue(db.matches(b, 'Check commits', '', ''))
        self.assertTrue(db.matches(b, 'Needs review', 'Python', 'topic'))
        self.assertTrue(db.matches(c, 'No checkout seen', '', 'extra'))
        self.assertFalse(db.matches(c, 'No checkout seen', 'Python', ''))
        self.assertFalse(db.matches(a, 'Local edits', '', ''))
        self.assertEqual(db.languages(data.entries)['Python'], 2)

    def test_archive_not_counted_twice(self):
        with zipfile.ZipFile(self.root/'saved.zip', 'w') as archive:
            archive.writestr('app.py', 'pass')
        data = db.build(self.root, db.Options(archives=True, intelligence=True))
        self.assertEqual(len(data.entries), 3)
        archive = next(e for e in data.entries if e.review == 'Archive')
        self.assertIsNone(archive.profile)
        self.assertEqual(db.languages(data.entries)['Python'], 2)

    def test_auth_failure_preserves_results_without_fallback(self):
        with patch.object(db, 'reconcile', side_effect=ValueError('private error')) as git:
            data = db.build(self.root, db.Options(git=True, live=True))
        git.assert_called_once()
        self.assertTrue(data.warning)
        self.assertNotIn('private error', repr(data))
        self.assertTrue(all(e.finding is None for e in data.entries))
        self.assertIn('unavailable', data.source)

    def test_trust_gate_and_cancellation(self):
        with self.assertRaises(ValueError):
            db.build(self.root, db.Options(live=True))
        stop = threading.Event()
        with patch.object(db, 'reconcile', side_effect=AssertionError):
            with self.assertRaises(Cancelled):
                db.build(self.root, db.Options(git=True), lambda msg: stop.set(), stop)

    def test_cached_evidence_and_failed_worktree(self):
        rows = (Finding(self.a, 'org/a', 'Same tip', 'Check failed'),
                Finding(self.b, 'org/b', 'Same tip', 'No changes seen'))
        with patch.object(db, 'reconcile', return_value=rows):
            data = db.build(self.root, db.Options(git=True))
        self.assertIn('stale', data.source)
        self.assertEqual([e.review for e in data.entries], ['Check Git', 'Tips match'])

    def test_evidence_survives_priority(self):
        with patch('project_intelligence.READ_LIMIT', 0), \
                patch.object(db, 'reconcile', return_value=[Finding(self.a, 'org/a', 'Ahead', 'Changes')]):
            data = db.build(self.root, db.Options(git=True, intelligence=True))
        self.assertTrue(db.matches(data.entries[0], 'Coverage gaps', '', ''))
        self.assertTrue(db.matches(data.entries[0], 'Local edits', '', ''))
        self.assertEqual(data.entries[1].review, 'Check scan')
