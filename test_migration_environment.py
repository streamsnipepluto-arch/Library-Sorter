from dataclasses import replace
import json
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import migration_environment as env
import migration_import as importer
import migration_package as package
import test_migration_validation as fixtures


class Environment(unittest.TestCase):
    setUp = fixtures.Validation.setUp
    build = fixtures.Validation.build
    validate = fixtures.Validation.validate

    def project(self,files):
        for name,value in files.items():
            path = self.source/name
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_text(value,encoding='utf8')
        self.zip = self.build()
        self.root = importer.restore(importer.preview(self.zip,self.workspace,'second'))
        return self.validate()

    def test_workspace_managers_and_pin(self):
        report = self.project({'web/package.json':'{"packageManager":"pnpm@9.1.2"}',
                               'web/pnpm-lock.yaml':'', 'api/package.json':'{}','api/yarn.lock':''})
        plan = env.build(report)
        by_scope = {s.scope:s for s in plan.steps if s.title.startswith('Node.js ·')}
        self.assertEqual(by_scope['web'].title,'Node.js · pnpm')
        self.assertIn('packageManager · pnpm 9.1.2',by_scope['web'].evidence)
        self.assertEqual(by_scope['api'].title,'Node.js · yarn')
        self.assertEqual(by_scope['.'].state,'Review')
        self.assertFalse(plan.holds)

    def test_conflicts(self):
        report = self.project({'package.json':'{"packageManager":"pnpm@9.2.1"}','yarn.lock':'',
                               'uv.lock':'','poetry.lock':''})
        self.assertEqual({s.title for s in env.build(report).steps if s.state=='Hold'},
                         {'Python manager','Node.js manager'})

    def test_unsupported_pin_not_exported(self):
        report = self.project({'package.json':'{"packageManager":"unknown-private-string","scripts":{"test":"arbitrary"}}'})
        plan = env.build(report)
        self.assertTrue(plan.holds)
        path = env.save(plan,self.workspace)
        self.assertNotIn('unknown-private-string',path.read_text())
        self.assertNotIn('arbitrary',path.read_text())
        self.assertNotIn(str(self.workspace),path.read_text())
        self.assertEqual(json.loads(path.read_bytes())['package_sha256'],report.digest)
        with self.assertRaises(ValueError):
            env.save(plan,self.root)

    def test_static_default_and_tools(self):
        report = self.project({'.python-version':'3.12','CMakeLists.txt':'','Dockerfile':''})
        with patch.object(env.compatibility,'probe',return_value='3.9.2') as probe:
            initial = env.build(report)
            probe.assert_not_called()
            checked = env.build(report,approved={'Python':object()})
        probe.assert_called_once()
        self.assertTrue({'CMake','C++ compiler','Docker'} <= {s.title for s in initial.steps})
        self.assertTrue(any(s.title=='Python' and s.state=='Hold' for s in checked.steps))
        self.assertFalse(checked.document()['build_tested'])

    def test_sdk_and_editor(self):
        report = self.project({'tools/global.json':'{"sdk":{"version":"8.0.100"}}',
                               'tools/app.csproj':'<Project><TargetFramework>net8.0</TargetFramework></Project>',
                               'Game/ProjectSettings/ProjectVersion.txt':'m_EditorVersion: 2022.3.1f1',
                               'Game/Packages/manifest.json':'{}'})
        plan = env.build(report)
        self.assertTrue({'NuGet','Unity packages','.NET SDK','Unity','Target framework'} <= {s.title for s in plan.steps})
        self.assertTrue(any('2022.3.1f1' in s.evidence for s in plan.steps))

    def test_changed_copy_and_replaced_identity(self):
        report = self.validate()
        (self.root/'index.py').write_bytes(b'edit')
        self.assertTrue(env.build(report).holds)
        self.assertEqual((self.root/'index.py').read_bytes(),b'edit')
        with self.assertRaises(ValueError):
            env.build(replace(report,identity=()))
        with self.assertRaises(ValueError):
            env.build(replace(report,digest='0'*64))

    def test_limits_and_cancellation(self):
        report = self.project({'web/package.json':'{}'})
        with patch.object(env,'LIMIT',1):
            self.assertTrue(env.build(report).holds)
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            env.build(report,cancel=stop)

    def test_nested_runtime_sources(self):
        report = self.project({'api/.python-version':'3.11','tools/.python-version':'3.12',
                               'ui/.node-version':'20','web/.node-version':'20'})
        plan = env.build(report)
        self.assertEqual({(s.scope,s.evidence[0]) for s in plan.steps if s.title=='Python'},
                         {('api','3.11'),('tools','3.12')})
        node = next(s for s in plan.steps if s.title=='Node.js')
        self.assertIn('Declared in ui, web',node.evidence)
