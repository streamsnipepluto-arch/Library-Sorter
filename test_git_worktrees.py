"""Local-only Git fixtures. No real remote or user checkout is changed."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import project_backup as backup
import worktree_review as review
import worktree_actions as actions


@unittest.skipUnless(shutil.which('git'),'Git required')
class Worktrees(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.ws = self.root/'workspace'
        self.host,self.link = self.ws/'game', self.ws/'Experiment 01'
        self.dest,self.logs = self.root/'backup',self.root/'reports'
        for folder in (self.dest,self.logs,self.host):
            folder.mkdir(parents=True)
        self.git('init','-b','main')
        (self.host/'.gitignore').write_bytes(b'node_modules/\n.env\n')
        (self.host/'code.py').write_bytes(b'print(1)')
        self.git('add','.')
        self.git('commit','-m','Initial')
        self.git('remote','add','origin','https://github.com/example/game.git')
        self.git('worktree','add','-b','topic',self.link)
        self.git('update-ref','refs/remotes/origin/topic','HEAD')

    def git(self,*args,at=None):
        return subprocess.check_output(['git','-C',str(at or self.host),'-c','user.name=Test',
            '-c','user.email=test@example.org','-c','commit.gpgsign=false','-c','core.hooksPath=disabled',
            '-c','core.autocrlf=false',*args],stderr=subprocess.PIPE,text=True).strip()

    def family(self):
        return review.family(self.host,self.ws)

    def plan(self,output=''):
        group = self.family()
        return actions.preview(self.ws,group,group.rows[1],self.dest,output=output)

    def test_detached_reachable_and_orphan(self):
        self.git('switch','--detach',at=self.link)
        row = self.family().rows[1]
        self.assertIn('refs/heads/main',row.refs)
        self.assertIn('refs/remotes/origin/topic',row.refs)
        self.assertIn('Detached HEAD',row.blockers)
        self.git('commit','--allow-empty','-m','only detached',at=self.link)
        self.assertEqual(self.family().rows[1].refs,())
        with self.assertRaises(ValueError):
            self.plan()

    def test_independent_clone_and_private_refs(self):
        clone = self.ws/'website'
        self.git('clone','--no-local',str(self.host),str(clone))
        self.git('remote','set-url','origin','https://github.com/example/game.git',at=clone)
        groups,notes = review.scan(self.ws)
        self.assertEqual(len(groups),2,notes)
        self.assertEqual({g.origin for g in groups},{'example/game'})
        self.assertEqual(sorted(r.role for g in groups for r in g.rows),['Host','Independent','Linked'])
        self.git('branch','unpublished')
        self.git('commit','--allow-empty','-m','ahead',at=self.link)
        group = review.family(self.host,self.ws,now=4102444800)
        branches = {b.name:b for b in group.branches}
        self.assertEqual(branches['unpublished'].publication,'No cached ref')
        self.assertEqual(branches['topic'].publication,'Ahead')
        self.assertFalse(branches['topic'].merged)
        self.assertGreater(branches['topic'].days,90)
        with self.assertRaises(ValueError):
            self.plan()

    def test_outside_scope_and_locked(self):
        group = review.family(self.host,self.host)
        self.assertFalse(group.rows[1].identity)
        self.git('worktree','lock',self.link)
        self.assertIn('Locked',self.family().rows[1].blockers)
        with self.assertRaises(ValueError):
            self.plan()

    def test_ignored_private_dirty_and_cancel(self):
        (self.link/'.env').write_text('private')
        with self.assertRaises(ValueError):
            self.plan()
        (self.link/'.env').unlink()
        (self.link/'untracked').write_text('unsaved')
        with self.assertRaises(ValueError):
            self.plan()
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            review.scan(self.ws,cancel=stop)

    def test_backup_retire_restore_and_conflict(self):
        plan = self.plan()
        index = backup.create(plan.snapshot)
        with self.assertRaises(ValueError):
            actions.execute(plan,index,self.logs,'wrong')
        record = actions.execute(plan,index,self.logs,plan.phrase)
        self.assertFalse(self.link.exists())
        self.assertEqual(self.git('rev-parse','topic'),plan.row.head)
        self.assertEqual(len(actions.receipts(self.logs)[0]),1)
        copy = backup.restore(index,self.dest,omit_git_pointer=True)
        self.assertFalse((copy/'.git').exists())
        self.assertEqual((copy/'code.py').read_bytes(),b'print(1)')
        self.link.mkdir()
        with self.assertRaises(ValueError):
            actions.recreate(self.logs,record)
        self.link.rmdir()
        self.git('config','core.autocrlf','true')
        self.assertEqual(actions.recreate(self.logs,record),self.link)
        self.assertEqual(self.git('branch','--show-current',at=self.link),'topic')
        self.assertEqual((self.link/'code.py').read_bytes(),b'print(1)')
        self.assertEqual((self.link/'.gitignore').read_bytes(),b'node_modules/\n.env\n')
        self.assertEqual(self.git('diff','--cached','--name-only',at=self.link),'')

    def test_branch_moved_or_receipt_changed(self):
        plan = self.plan()
        record = actions.execute(plan,backup.create(plan.snapshot),self.logs,plan.phrase)
        self.git('commit','--allow-empty','-m','update')
        self.git('branch','-f','topic','main')
        with self.assertRaisesRegex(ValueError,'tip changed'):
            actions.recreate(self.logs,record)
        record.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'hash mismatch'):
            actions.recreate(self.logs,record)
        self.assertFalse(self.link.exists())

    def test_stale_and_corrupt(self):
        plan = self.plan()
        index = backup.create(plan.snapshot)
        (self.link/'code.py').write_bytes(b'print(2)')
        with self.assertRaises(ValueError):
            actions.execute(plan,index,self.logs,plan.phrase)
        obj = backup.object_path(plan.snapshot.vault,plan.snapshot.files[0].digest)
        obj.write_bytes(b'damage')
        with self.assertRaisesRegex(ValueError,'Corrupt'):
            actions.execute(plan,index,self.logs,plan.phrase)
        self.assertTrue(self.link.exists())

    def test_repeated_dependencies_and_release(self):
        for p in (self.host,self.link):
            (p/'node_modules').mkdir()
            (p/'node_modules'/'same.js').write_bytes(b'code')
            (p/'node_modules'/'other.js').write_bytes(p.name.encode())
        groups,_ = review.scan(self.ws)
        group, = groups
        self.assertEqual(review.storage(group)[1],4)
        self.assertEqual([r.generated[0].repeated for r in group.rows],[4,4])
        with self.assertRaises(ValueError):
            self.plan()
        plan = self.plan('node_modules')
        index = backup.create(plan.snapshot)
        if os.name=='nt':
            record = actions.execute(plan,index,self.logs,plan.phrase)
            self.assertTrue(record.exists())
            self.assertFalse((self.link/'node_modules').exists())
            self.assertTrue((self.host/'node_modules').exists())
            self.assertEqual((backup.restore(index,self.dest)/'same.js').read_bytes(),b'code')
        else:
            with self.assertRaisesRegex(ValueError,'Windows'):
                actions.execute(plan,index,self.logs,plan.phrase)
        self.assertTrue((self.link/'code.py').exists())

    def test_tracked_cache_protected(self):
        folder = self.link/'node_modules'
        folder.mkdir()
        (folder/'vendored').write_bytes(b'x')
        self.git('add','-f','node_modules/vendored',at=self.link)
        self.git('commit','-m','vendored',at=self.link)
        with self.assertRaisesRegex(ValueError,'tracked'):
            self.plan('node_modules')
        with self.assertRaises(ValueError):
            self.plan('../game')

    def test_failed_remove_preserves_receipt(self):
        plan = self.plan()
        index = backup.create(plan.snapshot)
        original = review.run
        def fail(host,*args):
            if args[:2]==('worktree','remove'):
                self.assertNotIn('--force',args)
                raise ValueError('locked')
            return original(host,*args)
        with patch.object(review,'run',side_effect=fail),self.assertRaisesRegex(ValueError,'interrupted'):
            actions.execute(plan,index,self.logs,plan.phrase)
        self.assertTrue(self.link.exists())
        self.assertEqual(len(actions.receipts(self.logs)[0]),1)
