"""Real temporary Git checkouts and synthetic GitHub CLI responses."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from development_discovery import discover
from duplicates import Cancelled
import github_reconciliation as gh


class Reconciliation(unittest.TestCase):
    def test_identity(self):
        for url in ['https://user:secret@github.com/Team/Repo.git/', 'git@github.com:Team/Repo',
                    'ssh://git@github.com:22/TEAM/repo.git']:
            self.assertEqual(gh.identity(url), 'team/repo')
        for url in ['https://github.com.evil/team/repo', 'file:///repo', 'https://github.com/a/..',
                    'https://github.com/a/b?token=x', 'ssh://github.com@other/a/b']:
            self.assertFalse(gh.identity(url))

    def test_cancel_and_auth(self):
        stop = threading.Event()
        stop.set()
        with patch.object(gh, 'run', side_effect=gh.Unavailable) as run:
            with self.assertRaises(Cancelled):
                gh.reconcile(None, cancel=stop, live=True)
            run.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'GitHub CLI'):
                gh.reconcile(None, live=True)

    def test_cli_pagination_and_invalid_results(self):
        with patch.object(gh, 'run', return_value='Owner/Repo\nOwner/Other') as run:
            self.assertEqual(gh.owned(), {'owner/repo', 'owner/other'})
            self.assertIn('--paginate', run.call_args.args[1])
            with self.assertRaises(gh.Unavailable):
                gh.tips('owner/repo')


@unittest.skipUnless(shutil.which('git'), 'Git required')
class Local(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root/'local repo'
        self.path.mkdir()
        self.git('init', '-b', 'main')
        self.git('remote', 'add', 'origin', 'https://example:secret@github.com/Owner/Repo.git')
        self.first = self.commit('first')
        self.git('update-ref', 'refs/remotes/origin/main', self.first)

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.path), '-c', 'user.name=Tester',
                                        '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgSign=false',
                                        '-c', 'core.hooksPath=hooks-disabled', *args],
                                       text=True, stderr=subprocess.DEVNULL).strip()

    def commit(self, name):
        (self.path/'source.py').write_text(name)
        self.git('add', 'source.py')
        self.git('commit', '-m', name)
        return self.git('rev-parse', 'HEAD')

    def check(self):
        return gh.reconcile(discover(self.root))[0]

    def test_cached_dirty_and_ahead_without_writes(self):
        index = self.path/'.git/index'
        before = index.read_bytes(), index.stat().st_mtime_ns
        with patch.object(gh, 'api', side_effect=AssertionError):
            row = self.check()
            self.assertEqual((row.state, row.work), ('Same tip', 'No changes seen'))
            self.assertNotIn('secret', repr(row))
            (self.path/'loose.py').touch()
            self.assertEqual(self.check().work, 'Changes')
            self.assertEqual(before, (index.read_bytes(), index.stat().st_mtime_ns))
            self.commit('second')
            self.assertEqual(self.check().state, 'Ahead')

    def test_diverged_behind_and_detached(self):
        other = self.commit('second')
        self.git('update-ref', 'refs/remotes/origin/main', other)
        self.git('reset', '--hard', self.first)
        self.assertEqual(self.check().state, 'Behind')
        self.commit('third')
        self.assertEqual(self.check().state, 'Diverged')
        self.git('checkout', '--detach')
        detached = self.check()
        self.assertEqual(detached.state, 'Detached or unborn')
        self.assertIn('Diverged', detached.issues)

    def test_all_branches(self):
        self.git('branch', 'feature/example')
        self.assertEqual(self.check().state, 'No cached ref')
        with patch.object(gh, 'api', side_effect=[['owner/repo'], ['main\t'+self.first]]):
            row = gh.reconcile(discover(self.root), live=True)[0]
            self.assertEqual(row.state, 'Branch absent')
            self.assertIn('feature/example · Branch absent', row.details)

    def test_live_multiple_checkouts_remote_only_and_unknown_history(self):
        self.git('worktree', 'add', '--detach', str(self.root/'other'))
        with patch.object(gh, 'api', side_effect=[['owner/repo', 'owner/more'],
                                                 ['main\t'+'a'*40]]) as api:
            rows = gh.reconcile(discover(self.root), live=True)
            self.assertEqual(api.call_count, 2)
            self.assertEqual([r.copies for r in rows], [2, 2, 0])
            self.assertEqual(rows[0].state, 'Different tip')
            self.assertEqual(rows[-1].state, 'No checkout seen')

    def test_live_failures(self):
        with patch.object(gh, 'api', side_effect=[['owner/repo'], gh.Unavailable]):
            self.assertEqual(gh.reconcile(discover(self.root), live=True)[0].state, 'GitHub check failed')
        with patch.object(gh, 'api', return_value=[]):
            self.assertEqual(gh.reconcile(discover(self.root), live=True)[0].state, 'Outside inventory')

    def test_unlinked_and_unavailable(self):
        self.git('remote', 'remove', 'origin')
        self.assertEqual(self.check().state, 'No remotes')
        with patch.object(gh, 'run', side_effect=gh.Unavailable):
            self.assertEqual(self.check().state, 'Git check failed')
        (self.root/'script.py').touch()
        self.assertEqual(self.check().state, 'No Git marker')

    def test_unborn_and_shallow(self):
        self.git('checkout', '--orphan', 'empty')
        self.assertEqual(self.check().state, 'Detached or unborn')
        self.git('checkout', 'main')
        self.commit('second')
        (self.path/'.git/shallow').write_bytes((self.first+'\n').encode())
        self.assertEqual(self.check().state, 'Different tip')
