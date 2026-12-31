import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import migration_package as package
import migration_import as importer
import migration_validation as validation


class Validation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(tmp.cleanup)
        self.workspace = Path(tmp.name).resolve()
        self.source = self.workspace/'src'
        (self.source/'assets').mkdir(parents=True)
        (self.source/'assets'/'tile').write_bytes(b'mesh')
        (self.source/'index.py').write_bytes(b'pass')
        (self.source/'requirements.txt').write_text('example-pkg>=3.1')
        (self.source/'package.json').write_text('{"dependencies":{"@demo/ui":"2.1.0"}}')
        self.zip = self.build()
        self.plan = importer.preview(self.zip,self.workspace,'restored')
        self.root = importer.restore(self.plan)

    def build(self):
        return package.build(package.preview(package.portability.local(self.source)),self.workspace)

    def validate(self,**kwargs):
        return validation.validate(self.zip,self.root,**kwargs)

    def test_automatic_and_independent(self):
        report = self.validate(plan=self.plan)
        self.assertEqual(report.integrity,'Files match')
        self.assertEqual(report.expected,4)
        self.assertEqual(report.digest,self.plan.digest)
        self.assertEqual(report.matched,4)
        self.assertEqual(report.pending,2)
        self.assertEqual({f.state for f in report.dependencies},{'Not detected'})
        self.assertEqual(self.validate().issues,())
        self.assertFalse(report.document()['build_tested'])

    def test_mismatch_structure_and_extras(self):
        (self.root/'index.py').write_bytes(b'fail')
        (self.root/'requirements.txt').unlink()
        (self.root/'assets'/'tile').unlink()
        (self.root/'assets'/'tile').mkdir()
        (self.root/'new').mkdir()
        (self.root/'new'/'unrelated').touch()
        report = self.validate()
        self.assertEqual(report.integrity,'Files differ')
        self.assertEqual(report.matched,1)
        self.assertEqual({f.name:f.state for f in report.issues},
                         {'index.py':'Changed','requirements.txt':'Missing',
                          'assets/tile':'Conflict','new':'Extra'})
        self.assertEqual((self.root/'index.py').read_bytes(),b'fail')

    def test_dependency_metadata(self):
        node = self.root/'node_modules'/'@demo'/'ui'
        node.mkdir(parents=True)
        manifest = node/'package.json'
        manifest.write_text('{"name":"@demo/ui","version":"1.9.0"}')
        dist = self.root/'.venv'/'lib'/'python3.12'/'site-packages'/'example_pkg-3.2.dist-info'
        dist.mkdir(parents=True)
        (dist/'METADATA').write_text('Name: Example_Pkg\nVersion: 3.2\n')
        report = self.validate()
        self.assertEqual(report.integrity,'Review additions')
        self.assertEqual(report.pending,1)
        self.assertEqual({f.state for f in report.dependencies},{'Mismatch','Detected'})
        manifest.write_text('{"name":"@demo/ui","version":"2.1.0"}')
        self.assertEqual(self.validate().pending,0)
        manifest.write_text('not-json')
        self.assertIn('Manual',{f.state for f in self.validate().dependencies})

    def test_incomplete_and_cancellation(self):
        with patch.object(validation,'MAX_ENTRIES',1):
            self.assertEqual(self.validate().integrity,'Incomplete')
        event = Event()
        with self.assertRaises(Cancelled):
            self.validate(plan=self.plan,progress=lambda _:event.set(),cancel=event)
        self.assertTrue(self.root.exists())

    def test_no_link_following(self):
        entry = self.root/'index.py'
        entry.unlink()
        try:
            entry.symlink_to(self.source/'index.py')
        except OSError:
            self.skipTest('symlinks unavailable')
        result = self.validate()
        self.assertEqual(result.integrity,'Incomplete')
        self.assertEqual(result.matched,3)

    def test_swapped_package(self):
        (self.source/'index.py').write_bytes(b'edit')
        self.zip = self.build()
        with self.assertRaises(ValueError):
            self.validate(fingerprint=self.plan.digest)
        with self.assertRaises(ValueError):
            self.validate(plan=self.plan)

    def test_private_export(self):
        (self.root/'index.py').write_bytes(b'private marker')
        report = self.validate()
        path = validation.save(report,self.workspace)
        data = json.loads(path.read_text(encoding='utf8'))
        self.assertEqual(data['matched'],3)
        self.assertNotIn('private marker',str(data))
        self.assertNotIn(str(self.workspace),str(data))
        self.assertNotEqual(validation.save(report,self.workspace),path)
        with self.assertRaises(ValueError):
            validation.save(report,self.root)

    def test_manual_or_invalid_package(self):
        checks = validation.dependencies(self.root,('Cargo · rust_lib','npm · @test/.. 2.0.0'),None)
        self.assertEqual([f.state for f in checks],['Manual','Manual'])

    def test_npm_release_bounds(self):
        for spec, version, expected in [('^6.0.0','6.2.0',True),('^6.0.0','7.0.0',False),
                    ('^0.2.1','0.3.0',False),('^0.0.5','0.0.6',False),('~1.2.0','1.2.9',True),
                    ('~1.2.0','1.3.0',False),('^6.0','6.2.0',None)]:
            self.assertIs(validation.version_matches('npm',spec,version),expected)
