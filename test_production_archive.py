"""Round trips use temporary sources only."""
import json
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

import duplicates
import production_archive as a
import production_projects as projects
import test_production_projects as fixtures


class Archive(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.Projects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        if os.name!='nt':
            rename = patch.object(a.fs,'rename_new',side_effect=os.rename)
            rename.start()
            self.addCleanup(rename.stop)
        self.root = fixture.root
        self.rev = projects.save(self.root,'Shoot',fixture.data)
        self.folder = self.root/'Scene'
        self.folder.mkdir()
        (self.folder/'Empty').mkdir()
        (self.folder/'mesh.obj').write_text('mtllib missing.mtl')
        self.out = self.root/'Output'
        self.out.mkdir()
        self.args = self.root,self.rev,[self.folder,self.root/'A.mov'],self.out
        self.plan = a.plan(*self.args)

    def package(self):
        return a.create(*self.args,self.plan)

    def test_offline_restore(self):
        package = self.package()
        for name in ('A.mov','B.wav','Scene'):
            (self.root/name).rename(self.root/('old-'+name))
        meta = a.verify(package)
        self.assertEqual(len(meta['files']),3)
        self.assertIn('missing.mtl',str(meta['warnings']))
        target,rev = a.restore(self.root,package,self.out,meta)
        restored = projects.load(self.root,rev)
        self.assertTrue(list(target.rglob('Empty')))
        self.assertFalse(projects.unavailable(restored))
        self.assertTrue(projects.unavailable(projects.load(self.root,self.rev)))
        self.assertEqual(restored['groups'],meta['snapshot']['groups'])
        self.assertEqual(a.verify(package),meta)

    def test_same_size_damage(self):
        package = self.package()
        meta = a.read(package)
        (package/meta['tracks'][0]).write_bytes(b'modified')
        with self.assertRaisesRegex(ValueError,'Checksum'): a.verify(package)
        with self.assertRaisesRegex(ValueError,'Checksum'): a.restore(self.root,package,self.out,meta)
        self.assertFalse(list(self.out.glob('Restored-*')))
        self.assertEqual(len(projects.history(self.root)),1)

    def test_untrusted_folder(self):
        package = self.package()
        meta = a.read(package)
        meta['folders'].append('../escape')
        (package/a.MANIFEST).write_bytes(a.encode(dict(production=meta,sha256=a.checksum(meta))))
        with self.assertRaises(ValueError): a.restore(self.root,package,self.out,meta)
        self.assertFalse((self.out/'escape').exists())

    def test_changed_selection(self):
        (self.folder/'late.wav').touch()
        with self.assertRaises(ValueError): self.package()
        self.assertFalse(list(self.out.iterdir()))

    def test_cancellation(self):
        stop = threading.Event()
        with self.assertRaises(duplicates.Cancelled):
            a.create(*self.args,self.plan,lambda msg:stop.set(),stop)
        self.assertFalse(list(self.out.glob('Production-*')))
        self.assertEqual((self.root/'A.mov').read_bytes(),b'original')

    def test_nested_and_extra(self):
        with self.assertRaises(ValueError): a.plan(*self.args[:-1],self.folder)
        package = self.package()
        (package/'unlisted.txt').touch()
        with self.assertRaises(ValueError): a.verify(package)
