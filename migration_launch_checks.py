"""Real one-shot launches with synthetic projects only. Requires installed SDKs."""
import subprocess
import unittest
import migration_readiness as engine
from test_migration_multi import Fixture


class Launch(Fixture,unittest.TestCase):
    def check(self,plan,entry,folder=None):
        review = engine.preview(plan,entry,folder)
        result = engine.verify(review,approved=True,launch=True)
        self.assertTrue(all(s.state=='Passed' for s in result.steps),result.steps)
        self.assertFalse(self.validate().issues)

    def test_node(self):
        (self.source/'web').mkdir()
        (self.source/'web/main.js').write_text('if(require("demo")!==42)process.exit(2)')
        folder = engine.multi.install(self.node(),approved=True)
        self.check(self.plan,'web/main.js',folder)
        review = engine.preview(self.plan,'web/main.js',folder)
        (folder/'node_modules/demo/index.js').write_text('throw Error()')
        with self.assertRaisesRegex(ValueError,'evidence changed'):
            engine.verify(review,approved=True,launch=True)

    def test_dotnet(self):
        major = int(subprocess.check_output(['dotnet','--version'],text=True).strip().splitlines()[-1].split('.')[0])
        report = self.project({'demo.csproj':f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
                               f'<TargetFramework>net{major}.0</TargetFramework><OutputType>Exe</OutputType>'
                               '</PropertyGroup></Project>','Program.cs':'System.Console.WriteLine(42);'})
        self.check(engine.setup.Plan(report,()),'demo.csproj')

    def test_cargo(self):
        report = self.project({'Cargo.toml':'[package]\nname="demo"\nversion="0.1.0"\nedition="2021"',
                               'Cargo.lock':'version = 3\n[[package]]\nname = "demo"\nversion = "0.1.0"\n',
                               'src/main.rs':'fn main(){ println!("hello"); }'})
        self.check(engine.setup.Plan(report,()),'Cargo.toml')

    def failure(self,files,entry,expected):
        report = self.project(files)
        review = engine.preview(engine.setup.Plan(report,()),entry)
        result = engine.verify(review,approved=True,launch=True)
        self.assertIsNotNone(result.repair)
        self.assertEqual(result.repair.category,expected,result)
        self.assertFalse(self.validate().issues)

    def test_node_diagnostic(self):
        self.failure({'app.js':'require("./missing-module-demo");'},'app.js','packages')

    def test_cargo_diagnostic(self):
        self.failure({'Cargo.toml':'[package]\nname="demo"\nversion="0.1.0"\nedition="2021"',
                      'Cargo.lock':'version = 3\n[[package]]\nname = "demo"\nversion = "0.1.0"\n',
                      'src/main.rs':'fn main(){ missing_demo(); }'},'Cargo.toml','compiler')

    def test_dotnet_diagnostic(self):
        major = int(subprocess.check_output(['dotnet','--version'],text=True).strip().splitlines()[-1].split('.')[0])
        self.failure({'demo.csproj':f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
                      f'<TargetFramework>net{major}.0</TargetFramework><OutputType>Exe</OutputType>'
                      '</PropertyGroup></Project>','Program.cs':'MissingDemo();'},'demo.csproj','compiler')

    def test_node_package_repair(self):
        import migration_build_repair as repair
        (self.source/'web').mkdir()
        (self.source/'web/main.js').write_text('if(require("demo")!==42)process.exit(2)')
        folder = engine.multi.install(self.node(),approved=True)
        before = engine.verify(engine.preview(self.plan,'web/main.js'),approved=True,launch=True)
        trial = repair.prepare(before,folder=folder)
        result = repair.execute(trial,approved=True,launch=True)
        self.assertEqual(result.outcome,'All checks passed')
        copy = repair.accept(result,self.workspace,approved=True)
        self.assertTrue((copy/'web/node_modules/demo/index.js').is_file())
        (folder/'node_modules/demo/index.js').write_text('throw Error()')
        with self.assertRaises(ValueError):
            repair.accept(result,self.workspace,approved=True)
        self.assertFalse(self.validate().issues)
