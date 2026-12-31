"""Only disposable directories, synthetic Git refs and local process tests."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import project_backup as b
import workspace_consolidation as e


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.workspace = self.root/'work'
        self.a, self.b = self.workspace/'copy', self.workspace/'main'
        self.dest, self.logs = self.root/'vaults', self.root/'logs'
        for path in (self.a,self.b,self.dest,self.logs):
            path.mkdir(parents=True)
        for path in (self.a,self.b):
            (path/'package.json').write_bytes(b'{}')
            (path/'source.js').write_bytes(b'abc')
            (path/'.env').write_bytes(b'private')

    def pair(self):
        projects = {p.path:p for g in e.scan(self.workspace)[0] for p in g}
        return e.compare(projects[self.a],projects[self.b])

    def plan(self):
        self.index = b.create(b.preview(self.a,self.dest))
        return e.verify(self.pair(),self.dest)

    def test_verified_hold_and_restore(self):
        (self.a/'empty').mkdir()
        (self.b/'empty').mkdir()
        plan = self.plan()
        self.assertEqual(plan.pair.shared_bytes,12)
        receipt = e.quarantine(plan,self.logs)
        self.assertEqual(e.receipts(self.logs),([receipt],[]))
        self.assertEqual(e.state(receipt),'Quarantined')
        self.assertFalse(self.a.exists())
        self.assertEqual((receipt.held/'.env').read_bytes(),b'private')
        self.assertEqual(len(e.scan(self.workspace)[0][0]),1)
        self.assertTrue(self.index.exists())
        self.assertEqual(e.restore(self.logs,receipt),self.a)
        self.assertTrue((self.a/'empty').is_dir())
        self.assertEqual(e.state(receipt),'Original in place')
        with self.assertRaises(ValueError):
            e.restore(self.logs,receipt)

    def test_refuse_missing_source_only_wrong_project_and_stale(self):
        b.create(b.preview(self.a,self.dest,exclusions=b.GENERATED))
        pair = self.pair()
        with self.assertRaisesRegex(ValueError,'full project'):
            e.verify(pair,self.dest/b.SOURCE_VAULT)
        b.create(b.preview(self.b,self.dest))
        with self.assertRaisesRegex(ValueError,'matching full'):
            e.verify(pair,self.dest)
        plan = self.plan()
        (self.a/'source.js').write_bytes(b'ABC')
        with self.assertRaises(ValueError):
            e.quarantine(plan,self.logs)
        self.assertTrue(self.a.exists())

    def test_changed_primary_and_corruption(self):
        plan = self.plan()
        (self.b/'extra').write_bytes(b'xyz')
        with self.assertRaises(ValueError):
            e.quarantine(plan,self.logs)
        (self.b/'extra').unlink()
        b.object_path(self.dest/b.VAULT,e.sha256(b'abc').hexdigest()).write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'Corrupt'):
            e.quarantine(plan,self.logs)
        self.assertTrue(self.a.exists())

    def test_generated_staleness_and_scope(self):
        for path in (self.a,self.b):
            folder = path/'node_modules'
            folder.mkdir()
            (folder/'lib.js').write_text(path.name)
            os.utime(folder,(1000000000,1000000000))
        pair = self.pair()
        self.assertTrue(pair.candidate.generated[0][-1])
        self.assertEqual(pair.candidate.generated[0][1],4)
        b.create(b.preview(self.a,self.dest))
        with self.assertRaisesRegex(ValueError,'generated'):
            e.verify(pair,self.dest)

    def test_conflict_mutation_and_altered_receipt(self):
        receipt = e.quarantine(self.plan(),self.logs)
        self.a.mkdir()
        self.assertEqual(e.state(receipt),'Conflict')
        with self.assertRaises(ValueError):
            e.restore(self.logs,receipt)
        self.a.rmdir()
        (receipt.held/'source.js').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'contents changed'):
            e.restore(self.logs,receipt)
        receipt.record.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'Damaged'):
            e.restore(self.logs,receipt)
        self.assertTrue(e.receipts(self.logs)[1])
        self.assertTrue(receipt.held.exists())

    def test_receipt_precedes_rename_and_no_overwrite(self):
        plan = self.plan()
        with patch.object(e,'publish',side_effect=OSError('stop')):
            with self.assertRaises(OSError):
                e.quarantine(plan,self.logs)
        self.assertEqual(e.state(e.receipts(self.logs)[0][0]),'Original in place')
        receipt = e.quarantine(plan,self.logs)
        publish = e.publish
        def race(src,dest):
            dest.mkdir()
            publish(src,dest)
        with patch.object(e,'publish',race),self.assertRaises(OSError):
            e.restore(self.logs,receipt)
        self.assertTrue(receipt.held.is_dir())
        self.assertFalse(list(self.a.iterdir()))

    def test_cancel_and_links(self):
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            e.scan(self.workspace,cancel=stop)
        plan = self.plan()
        with self.assertRaises(Cancelled):
            e.quarantine(plan,self.logs,cancel=stop)
        os.link(self.a/'source.js',self.root/'external')
        with self.assertRaisesRegex(ValueError,'hard link'):
            e.verify(self.pair(),self.dest)
        self.assertTrue(self.a.exists())

    @unittest.skipUnless(shutil.which('git'),'git required')
    def test_git_clones_edits_and_linked_worktrees(self):
        def run(path,*args):
            subprocess.run(['git','-C',str(path),'-c','user.name=Pilot','-c','user.email=test@example.org',
                            '-c','commit.gpgsign=false',*args],check=True,capture_output=True)
        run(self.a,'init','-b','main')
        run(self.a,'add','-f','.')
        run(self.a,'commit','-m','fixture')
        run(self.a,'remote','add','origin','https://github.com/example/demo.git')
        run(self.a,'update-ref','refs/remotes/origin/main','HEAD')
        shutil.copytree(self.a/'.git',self.b/'.git')
        pair = self.pair()
        self.assertEqual(pair.candidate.kind,'Independent clone')
        self.assertFalse(pair.blockers,pair.blockers)
        p = self.plan()
        r = e.quarantine(p,self.logs)
        e.restore(self.logs,r)
        (self.a/'source.js').write_bytes(b'ABC')
        (self.a/'local.txt').write_bytes(b'local')
        pair = self.pair()
        self.assertEqual(pair.unique,('local.txt',))
        self.assertEqual(pair.modified,('source.js',))
        self.assertIn('Changes',pair.blockers)
        run(self.a,'add','.')
        run(self.a,'commit','-m','unpublished')
        self.assertIn('Ahead',self.pair().blockers)
        linked = self.workspace/'linked'
        run(self.a,'worktree','add','-b','feature',str(linked))
        groups,_ = e.scan(self.workspace)
        projects = {p.path:p for g in groups for p in g}
        self.assertEqual(projects[linked].kind,'Linked worktree')
        self.assertEqual(projects[self.a].kind,'Worktree host')
        self.assertTrue(e.compare(projects[linked],projects[self.a]).blockers)

    def test_partial_nested_and_receipt_boundaries(self):
        from dataclasses import replace
        from universal_duplicates import protection
        original = e.discovery.discover(self.workspace)
        with patch.object(e.discovery,'discover',return_value=replace(original,truncated=True)):
            self.assertTrue(self.pair().blockers)
        (self.workspace/'package.json').write_bytes(b'{}')
        self.assertTrue(e.inspect(self.a,lambda msg:None,None).blockers)
        (self.workspace/'package.json').unlink()
        plan = self.plan()
        with self.assertRaisesRegex(ValueError,'Receipts'):
            e.quarantine(plan,self.a)
        receipt = e.quarantine(plan,self.logs)
        self.assertEqual(protection(receipt.held/'photo.jpg',False),'Project quarantine')
        with self.assertRaises(ValueError):
            e.scan(receipt.held)

    def test_30_shared_checkouts_never_qualify_by_origin_alone(self):
        for n in range(30):
            folder = self.workspace/f'EM-{n}'
            (folder/'.git').mkdir(parents=True)
            (folder/'test.py').write_text(str(n))
        result = ('Linked worktree','example/demo','feature','a'*40,(),(),['Linked worktree'])
        with patch.object(e,'git_info',return_value=result):
            groups,_ = e.scan(self.workspace)
        group, = [g for g in groups if g[0].repo]
        self.assertEqual(len(group),30)
        for candidate in group[1:]:
            pair = e.compare(candidate,group[0])
            self.assertEqual(pair.modified,('test.py',))
            self.assertTrue(pair.blockers)
            with self.assertRaises(ValueError):
                e.verify(pair,self.dest)
