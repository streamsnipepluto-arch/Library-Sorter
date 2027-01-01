"""Real Git worktrees, simulated paginated GitHub inventory, no network."""
import shutil
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import publication_audit as audit
import test_git_worktrees as fixtures


@unittest.skipUnless(shutil.which('git'),'Git required')
class Publication(unittest.TestCase):
    git = fixtures.Worktrees.git
    family = fixtures.Worktrees.family

    def setUp(self):
        fixtures.Worktrees.setUp(self)
        self.initial = self.git('rev-parse','HEAD')

    def commit(self,folder,message):
        self.git('commit','--allow-empty','-m',message,at=folder)
        return self.git('rev-parse','HEAD',at=folder)

    def report(self,refs):
        group = self.family()
        with patch.object(audit.gh,'tips',return_value=refs) as tips:
            report = audit.audit(group)
            self.assertEqual(tips.call_count,2)
            tips.assert_called_with('example/game')
        return report

    def test_live_overrides_cached_and_no_writes(self):
        self.git('branch','unused')
        before = self.git('show-ref')
        index = self.host/'.git/index'
        signature = index.stat().st_mtime_ns,index.read_bytes()
        report = self.report({'main':self.initial,'release':self.initial})
        host,linked,unused = report.entries
        self.assertEqual(host.state,audit.PUBLISHED)
        self.assertEqual(linked.relation,'Branch absent')
        self.assertEqual(linked.coverage,audit.PUBLISHED)
        self.assertEqual(unused.branch,'unused')
        self.assertIsNone(unused.path)
        self.assertEqual(report.remote_only,('release',))
        self.assertEqual(self.git('show-ref'),before)
        self.assertEqual(signature,(index.stat().st_mtime_ns,index.read_bytes()))

    def test_detached_ancestor_and_orphan(self):
        self.git('switch','--detach',at=self.link)
        tip = self.commit(self.host,'later')
        item = self.report({'release':tip}).entries[1]
        self.assertEqual((item.relation,item.witness),('Detached','release'))
        self.commit(self.link,'private')
        self.assertEqual(self.report({'release':tip}).entries[1].coverage,audit.LOCAL)

    def test_ahead_behind_divergence_and_cross_publication(self):
        tip = self.commit(self.link,'new')
        a,b = self.report({'main':tip,'topic':self.initial}).entries
        self.assertEqual(a.relation,'Behind')
        self.assertEqual(b.state,'Ahead of GitHub')
        self.assertEqual(b.witness,'main')
        self.assertEqual(b.unpublished,0)
        other = self.commit(self.host,'other')
        item = self.report({'topic':other}).entries[1]
        self.assertEqual(item.state,'Diverged')
        self.assertEqual(item.unpublished,1)
        self.assertEqual(item.coverage,audit.LOCAL)
        self.assertIn('1 ahead · 1 behind',item.evidence[0])

    def test_local_work_and_ignored_paths(self):
        (self.link/'code.py').write_text('staged')
        self.git('add','code.py',at=self.link)
        (self.link/'code.py').write_text('unstaged')
        (self.link/'untracked').touch()
        (self.link/'.env').write_text('never disclose this')
        item = self.report({'topic':self.initial}).entries[1]
        self.assertEqual((item.state,item.coverage),('Local changes',audit.PUBLISHED))
        self.assertEqual((item.changes,item.ignored),(2,1))
        self.assertIn('MM code.py',item.evidence)
        self.assertNotIn('never disclose',repr(item))
        self.assertIn('!! .env',item.evidence)

    def test_hidden_and_stashes(self):
        (self.host/'code.py').write_text('private')
        self.git('stash','push')
        self.git('update-index','--assume-unchanged','code.py',at=self.link)
        report = self.report({'main':self.initial})
        self.assertEqual(report.stashes,1)
        self.assertEqual(report.entries[1].state,audit.UNKNOWN)

    def test_incomplete_history_and_unavailable(self):
        self.commit(self.link,'unpublished')
        a,b = self.report({'main':self.initial,'topic':'b'*40}).entries
        self.assertEqual(a.state,audit.PUBLISHED)
        self.assertEqual(b.coverage,audit.UNKNOWN)
        group = self.family()
        with patch.object(audit.gh,'tips',side_effect=audit.gh.Unavailable):
            result = audit.audit(group)
        self.assertIsNone(result.remote_count)
        self.assertTrue(all(e.coverage==audit.UNKNOWN for e in result.entries))
        with patch.object(audit.gh,'tips',side_effect=[{'main':self.initial},{}]):
            self.assertIsNone(audit.audit(group).remote_count)
        with patch.object(audit.gh,'api',return_value=['main\t'+self.initial]*2):
            self.assertIsNone(audit.audit(group).remote_count)

    def test_origin_swap_and_cancel(self):
        group = self.family()
        self.git('remote','set-url','origin','https://github.com/example/other.git')
        stop = Event()
        stop.set()
        with patch.object(audit.gh,'tips') as tips:
            with self.assertRaises(ValueError):
                audit.audit(group)
            with self.assertRaises(Cancelled):
                audit.audit(group,cancel=stop)
            tips.assert_not_called()

    def test_checkout_moves_during_check(self):
        group = self.family()
        def moved(repo):
            self.commit(self.link,'moved')
            return {'main':self.initial}
        with patch.object(audit.gh,'tips',side_effect=moved),self.assertRaises(ValueError):
            audit.audit(group)

    def test_only_branch_inventory_is_requested(self):
        group = self.family()
        with patch.object(audit.gh,'api',return_value=['topic\t'+self.initial]) as api:
            audit.audit(group)
        self.assertEqual([call.args[0] for call in api.call_args_list],
                         ['repos/example/game/branches?per_page=100']*2)

    def test_commit_counts_exclude_all_covered_history(self):
        first = self.commit(self.link,'on another branch')
        self.commit(self.link,'local')
        self.commit(self.link,'local too')
        item = self.report({'archive':first,'topic':self.initial}).entries[1]
        self.assertEqual(item.unpublished,2)
        self.assertIn('3 ahead',item.evidence[0])
        self.assertIsNone(self.report({'other':'e'*40}).entries[1].unpublished)
        self.assertEqual(self.report({}).entries[1].unpublished,4)
