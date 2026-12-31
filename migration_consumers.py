"""Native smoke checks for CI. Only the disposable packages generated here are consumed."""
import json
import os
import subprocess
import unittest

import migration_multi as engine
import test_migration_multi as fixture


class Consumers(fixture.Fixture,unittest.TestCase):
    def command(self,root,*args):
        env = dict(os.environ,DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_NOLOGO='1',
                   DOTNET_CLI_HOME=str(self.workspace/'dotnet'),CARGO_NET_OFFLINE='true')
        return subprocess.check_output(args,cwd=root,env=env,timeout=90,text=True)

    def test_node(self):
        root = engine.install(self.node(),approved=True)
        self.assertEqual(self.command(root,'node','-p','require("demo")').strip(),'42')

    def test_yarn(self):
        root = engine.install(self.node('yarn'),approved=True)
        self.assertEqual(self.command(root,'node','-p','require("demo")').strip(),'42')

    def test_pnpm(self):
        root = engine.install(self.node('pnpm'),approved=True)
        self.assertEqual(self.command(root,'node','-p','require("demo")').strip(),'42')

    def test_dotnet(self):
        root = engine.install(self.nuget(),approved=True)
        major = int(self.command(root,'dotnet','--version').strip().splitlines()[-1].split('.')[0])
        (root/'demo.csproj').write_text(f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
            f'<TargetFramework>net{major}.0</TargetFramework><NuGetAudit>false</NuGetAudit>'
            '</PropertyGroup><ItemGroup><PackageReference Include="Sample" Version="1.2.3" /></ItemGroup></Project>')
        self.command(root,'dotnet','restore','--configfile',str(root/'NuGet.Config'),'--packages',str(root/'cache'))
        self.assertIn('Sample/1.2.3',json.loads((root/'obj/project.assets.json').read_bytes())['libraries'])

    def test_rust(self):
        root = engine.install(self.cargo(),approved=True)
        (root/'Cargo.toml').write_text('[package]\nname="demo"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nsample="=1.2.3"')
        (root/'src').mkdir()
        (root/'src/main.rs').write_text('fn main() { println!("{}",sample::number()); }')
        result = json.loads(self.command(root,'cargo','metadata','--offline','--format-version','1'))
        self.assertIn(('sample','1.2.3'),[(pkg['name'],pkg['version']) for pkg in result['packages']])
