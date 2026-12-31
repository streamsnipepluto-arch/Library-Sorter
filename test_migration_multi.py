import base64
from dataclasses import replace
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tarfile
from threading import Event
import unittest
from unittest.mock import patch
import zipfile

from duplicates import Cancelled
import migration_multi as engine
import test_migration_environment as fixtures

SOURCE = 'registry+https://github.com/rust-lang/crates.io-index'


def pack(path,files):
    with tarfile.open(path,'w:gz') as archive:
        for name,data in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member,BytesIO(data))


def integrity(path):
    return base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode()


class Fixture:
    setUp = fixtures.Environment.setUp
    build = fixtures.Environment.build
    project = fixtures.Environment.project
    validate = fixtures.Environment.validate

    def prepare(self,files,lock):
        report = self.project(files)
        self.plan = engine.setup.build(report)
        return engine.preview(self.plan,lock,self.workspace,self.workspace)

    def node(self,manager='npm',extra=None):
        path = self.workspace/'demo-1.2.3.tgz'
        pack(path,{'package/package.json':b'{"name":"demo","version":"1.2.3","scripts":{"install":"exit 1"}}',
                   'package/index.js':b'module.exports=42',**(extra or {})})
        digest = 'sha512-'+integrity(path)
        files = {'web/package.json':'{"dependencies":{"demo":"^1.2.0"}}'}
        if manager=='npm':
            name = 'web/package-lock.json'
            files[name] = json.dumps(dict(lockfileVersion=3,packages={'node_modules/demo':
                                     dict(version='1.2.3',integrity=digest)}))
        elif manager=='yarn':
            name = 'web/yarn.lock'
            files[name] = f'# yarn lockfile v1\n\ndemo@^1.2.0:\n  version "1.2.3"\n  integrity {digest}\n'
        else:
            name = 'web/pnpm-lock.yaml'
            files[name] = f"lockfileVersion: '9.0'\npackages:\n  demo@1.2.3:\n    resolution: {{integrity: {digest}}}\nsnapshots:\n"
        return self.prepare(files,name)

    def cargo(self):
        path = self.workspace/'sample-1.2.3.crate'
        pack(path,{'sample-1.2.3/Cargo.toml':b'[package]\nname="sample"\nversion="1.2.3"\nedition="2021"\n',
                   'sample-1.2.3/src/lib.rs':b'pub fn number()->u32 {42}'})
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        return self.prepare({'Cargo.toml':'[package]\nname="demo"\nversion="0.1.0"\n[dependencies]\nsample="1.2.3"',
                             'Cargo.lock':f'version = 3\n[[package]]\nname="sample"\nversion="1.2.3"\nsource="{SOURCE}"\nchecksum="{digest}"'},
                            'cargo.lock')

    def nuget(self):
        path = self.workspace/'sample.1.2.3.nupkg'
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('sample.nuspec','<package><metadata><id>Sample</id><version>1.2.3</version>'
                       '<authors>Test</authors><description>Fixture</description></metadata></package>')
            z.writestr('lib/netstandard2.0/_._','')
        return self.prepare({'demo.csproj':'<Project><ItemGroup><PackageReference Include="Sample" Version="1.2.3"/></ItemGroup></Project>',
                             'packages.lock.json':json.dumps(dict(version=1,dependencies={'net8.0':{'Sample':
                             dict(type='Direct',resolved='1.2.3',contentHash=integrity(path))}}))},'packages.lock.json')


class Multi(Fixture,unittest.TestCase):
    def test_npm(self):
        plan = self.node()
        path = engine.install(plan,approved=True)
        self.assertTrue((path/'node_modules/demo/index.js').is_file())
        self.assertFalse(json.loads((path/'provision.json').read_bytes())['scripts_run'])
        self.assertFalse(self.validate().issues)
        with self.assertRaises(ValueError):
            engine.install(plan,approved=True)

    def test_yarn(self):
        result = engine.install(self.node('yarn'),approved=True)
        self.assertTrue((result/'node_modules/demo/package.json').exists())

    def test_pnpm(self):
        result = engine.install(self.node('pnpm'),approved=True)
        self.assertTrue((result/'node_modules/demo/package.json').exists())

    def test_nuget(self):
        result = engine.install(self.nuget(),approved=True)
        self.assertEqual((result/'feed/sample.1.2.3.nupkg').read_bytes(),(self.workspace/'sample.1.2.3.nupkg').read_bytes())

    def test_cargo(self):
        if not engine.setup.portability.intel.tomllib:
            with self.assertRaises(ValueError):
                self.cargo()
            return
        result = engine.install(self.cargo(),approved=True)
        self.assertTrue((result/'.cargo/config.toml').exists())
        record = json.loads((result/'vendor/sample-1.2.3/.cargo-checksum.json').read_bytes())
        self.assertIn('src/lib.rs',record['files'])

    def test_approval_and_changed_source(self):
        plan = self.node()
        with patch.object(engine,'fetch') as fetch:
            with self.assertRaises(ValueError):
                engine.install(plan)
            (self.root/'web/package.json').write_bytes(b'{}')
            with self.assertRaises(ValueError):
                engine.install(plan,approved=True)
            fetch.assert_not_called()

    def test_tamper(self):
        plan = self.node()
        (self.workspace/'demo-1.2.3.tgz').write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError,'checksum mismatch'):
            engine.install(plan,approved=True)
        self.assertFalse(plan.target.exists())
        self.assertFalse(list(self.workspace.glob('.provision-*')))

    def test_unsafe_path(self):
        plan = self.node(extra={'package/../../escape':b'forbidden'})
        with self.assertRaises(ValueError):
            engine.install(plan,approved=True)
        self.assertFalse(plan.target.exists())

    def test_cancel(self):
        plan = self.node()
        event = Event()
        with self.assertRaises(Cancelled):
            engine.install(plan,lambda msg:event.set(),event,approved=True)
        self.assertFalse(plan.target.exists())

    def test_missing_dependency_and_nested_layout(self):
        with self.assertRaises(ValueError):
            engine.locks.check_node({'dependencies':{'demo':'^2.0.0'}},{'demo':'1.2.3'})
        with self.assertRaises(ValueError):
            engine.locks.package('npm','demo/node_modules/other','1.0.0','sha512-'+'A'*88)

    def test_registry_only(self):
        plan = self.node()
        remote = replace(plan,local=None)
        with patch.object(engine.urllib.request,'build_opener') as opener:
            opener.return_value.open.return_value = BytesIO((self.workspace/'demo-1.2.3.tgz').read_bytes())
            engine.install(remote,approved=True)
            opener.return_value.open.assert_called_once_with('https://registry.npmjs.org/demo/-/demo-1.2.3.tgz',timeout=20)

    def test_stale_native_manifests(self):
        locked = [engine.locks.Package('sample','1.2.3','0'*128)]
        with self.assertRaisesRegex(ValueError,'static package'):
            engine.locks.check_native('NuGet','<Project><PackageReference Include="Sample" Version="1.2.4"/></Project>',locked)
        if engine.locks.setup.portability.intel.tomllib:
            with self.assertRaisesRegex(ValueError,'Cargo version'):
                engine.locks.check_native('Cargo','[dependencies]\nsample="=1.2.4"',locked)
