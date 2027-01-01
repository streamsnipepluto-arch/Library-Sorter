"""Disposable linked checkouts only. No package registry or install scripts."""
from dataclasses import replace
import json
import os
import shutil
from threading import Event
import unittest
from unittest.mock import patch

import dependency_environments as env
from duplicates import Cancelled
import test_git_worktrees as fixtures


@unittest.skipUnless(shutil.which('git'),'Git required')
class Environments(unittest.TestCase):
    git = fixtures.Worktrees.git
    family = fixtures.Worktrees.family

    def setUp(self):
        fixtures.Worktrees.setUp(self)
        self.node = patch.object(env,'runtime',return_value='node-a').start()
        self.addCleanup(patch.stopall)
        self.dep = dict(version='1.0.0',resolved='https://example.org/lib',integrity='sha512-demo')
        self.rootmeta = dict(dependencies={'lib':'1.0.0'})
        self.lock = dict(lockfileVersion=3,packages={'':self.rootmeta,'node_modules/lib':self.dep})
        for p in [self.host,self.link]:
            (p/'package.json').write_text(json.dumps(self.rootmeta))
            (p/env.LOCK).write_text(json.dumps(self.lock))
            self.git('add','.',at=p)
            self.git('commit','-m','manifest',at=p)
            folder = p/env.MODULES
            (folder/'lib').mkdir(parents=True)
            (folder/'lib'/'package.json').write_text(json.dumps(self.dep))
            (folder/'lib'/'index.js').write_bytes(b'export default 1')
            (folder/'.package-lock.json').write_text(json.dumps(self.lock))
        self.modules = self.link/env.MODULES

    def scan(self):
        self.group = self.family()
        return env.scan(self.group,lambda msg:None,None)

    def cache(self,n=1):
        item = self.scan()[n]
        self.assertFalse(item.issue,item.issue)
        plan = env.actions.preview(self.ws,self.group,item.row,self.dest,output=env.MODULES)
        index = env.backup.create(plan.snapshot)
        env.remember(self.logs,plan,item,index,lambda msg:None,None)
        return plan,index

    def rebuild(self,item,index,cancel=None):
        return env.reconstruct(self.ws,self.group,item,self.logs,index,lambda msg:None,cancel)

    def test_shared_bytes_and_exact_reconstruction(self):
        a,b = self.scan()
        self.assertEqual(a.key,b.key)
        self.assertFalse(replace(a,days=100).dormant(90))
        self.assertTrue(replace(b,days=45).dormant(30))
        self.assertFalse(replace(b,days=45).dormant(90))
        self.cache(0)
        plan,index = self.cache()
        self.assertEqual(plan.snapshot.additional,0)
        if os.name=='nt':
            env.actions.execute(plan,index,self.logs,plan.phrase)
        else:
            shutil.rmtree(self.modules)
        item = self.scan()[1]
        self.assertFalse(item.issue,item.issue)
        self.assertEqual(env.lookup(self.logs,self.group,item),index)
        target = self.rebuild(item,index)
        file = target/'lib'/'index.js'
        self.assertEqual(file.read_bytes(),b'export default 1')
        file.write_bytes(b'edited')
        self.assertEqual((self.host/env.MODULES/'lib'/'index.js').read_bytes(),b'export default 1')
        with self.assertRaises(ValueError):
            self.rebuild(item,index)
        self.assertEqual(file.read_bytes(),b'edited')

    def test_invalid_or_incomplete_metadata(self):
        (self.modules/'lib'/'package.json').write_text('{}')
        self.assertIn('version mismatch',self.scan()[1].issue)
        (self.link/'yarn.lock').touch()
        self.assertIn('yarn.lock',self.scan()[1].issue)
        (self.link/'yarn.lock').unlink()
        self.dep['version']='2.0.0'
        (self.link/env.LOCK).write_text(json.dumps(self.lock))
        a,b = self.scan()
        self.assertIn('1.0.0 → 2.0.0',env.compare(a,b)[1])
        self.assertTrue(b.issue)
        (self.link/env.LOCK).write_text('{')
        self.assertTrue(self.scan()[1].issue)

    def test_drift_and_cancellation(self):
        _,index = self.cache()
        shutil.rmtree(self.modules)
        item = self.scan()[1]
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            self.rebuild(item,index,stop)
        self.node.return_value = 'node-b'
        with self.assertRaises(ValueError):
            self.rebuild(item,index)
        self.node.return_value = 'node-a'
        (self.link/'.npmrc').write_text('private')
        with self.assertRaises(ValueError):
            self.rebuild(item,index)
        self.assertFalse(self.modules.exists())

    def test_damaged_cache(self):
        plan,index = self.cache()
        shutil.rmtree(self.modules)
        item = self.scan()[1]
        env.backup.object_path(plan.snapshot.vault,plan.snapshot.files[0].digest).write_bytes(b'bad')
        with self.assertRaises(ValueError):
            self.rebuild(item,index)
        self.assertFalse(self.modules.exists())
        env.record_path(self.logs,self.group,item).write_text('{}')
        with self.assertRaises(ValueError):
            env.lookup(self.logs,self.group,item)

    def test_late_collision(self):
        _,index = self.cache()
        shutil.rmtree(self.modules)
        item = self.scan()[1]
        restore = env.backup.restore
        def conflict(*args):
            result = restore(*args)
            self.modules.mkdir()
            return result
        with patch.object(env.backup,'restore',conflict),self.assertRaises((ValueError,OSError)):
            self.rebuild(item,index)
        self.assertEqual(list(self.modules.iterdir()),[])

    def test_accounting(self):
        self.assertEqual(env.movement(1,1025),'+1,024 B')
        self.assertEqual(env.movement(10,1),'-9 B')
        self.assertEqual(env.movement(None,100),'unknown')
