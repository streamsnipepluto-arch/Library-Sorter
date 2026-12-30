import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import backup_dashboard
from duplicates import Cancelled
import project_portability as p


class Portability(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src, self.dst = self.root/'project', self.root/'target'
        self.src.mkdir()
        self.dst.mkdir()

    def put(self, name, body=''):
        path = self.src/name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(body, encoding='utf8')

    def test_ready_and_export(self):
        self.put('package.json','{"engines":{"node":">=20"},"dependencies":{"vite":"^6.0"}}')
        self.put('package-lock.json')
        self.put('.git/config','[remote "origin"]\nurl = git@example.org:repo')
        report = p.local(self.src)
        self.assertEqual(report.status, 'Ready for trial')
        self.assertIn('npm · vite ^6.0', report.dependencies)
        self.assertIn('Node.js >=20', report.runtime)
        with self.assertRaises(ValueError):
            p.save(report, self.src)
        path = p.save(report, self.dst)
        self.assertEqual(path.read_text(encoding='utf8'), report.handoff())
        self.assertNotEqual(path, p.save(report, self.dst))
        self.assertNotIn(str(self.root), report.handoff())

    def test_privacy_and_generated(self):
        self.put('.git/config','[remote "origin"]\nurl=https://secret@example.org/private\n[include]')
        self.put('package.json','{"dependencies":{"tool":"git+https://secret@example.org/abc"},"scripts":{"run":"secret"}}')
        self.put('.env','secret')
        self.put('node_modules/demo/package.json','malformed')
        with patch.object(p, 'read', wraps=p.read) as read:
            report = p.local(self.src)
        self.assertEqual(read.call_count, 2)
        self.assertIn(p.SECRET, report.review)
        self.assertIn(p.EXTERNAL, report.review)
        self.assertEqual(report.status,'Review required')
        for token in ('secret','example.org','/private'):
            self.assertNotIn(token, report.handoff().replace('secrets',''))

    @unittest.skipUnless(p.intel.tomllib, 'requires TOML')
    def test_python_and_rust(self):
        self.put('pyproject.toml','[project]\nrequires-python=">=3.11"\ndependencies=["click>=8"]')
        self.put('requirements.txt','pillow==11.0\n')
        self.put('Cargo.toml','[package]\nrust-version="1.80"\n[dependencies]\nx={path="../x"}')
        r = p.local(self.src)
        self.assertIn('Python >=3.11', r.runtime)
        self.assertIn('Rust 1.80', r.runtime)
        self.assertIn(p.EXTERNAL,r.review)
        self.assertEqual(len(r.dependencies),3)

    def test_unity_dotnet_git(self):
        self.put('ProjectSettings/ProjectVersion.txt','m_EditorVersion: 2022.3.1f1')
        self.put('Packages/manifest.json','{"dependencies":{"com.demo.ui":"1.2"}}')
        self.put('app.csproj','<Project><TargetFramework>net8.0</TargetFramework><PackageReference Include="Example" Version="2.0"/></Project>')
        self.put('global.json','{"sdk":{"version":"8.0.101"}}')
        self.put('.git','gitdir: ../external')
        self.put('.gitmodules')
        self.put('.gitattributes','*.zip filter=lfs')
        r = p.local(self.src)
        self.assertEqual(r.status,'Resolve first')
        self.assertIn(p.GIT_POINTER,r.blockers)
        self.assertIn('Unity 2022.3.1f1',r.runtime)
        self.assertIn('.NET target net8.0',r.runtime)
        self.assertIn('.NET SDK 8.0.101',r.runtime)
        self.assertIn('Git LFS rules',r.git)
        self.assertEqual(len(r.dependencies),2)

    def test_invalid_and_limits(self):
        self.put('package.json','not json')
        self.put('requirements.txt','x'* (p.FILE_LIMIT+1))
        self.put('.git/objects/info/alternates','../private')
        r = p.local(self.src)
        self.assertEqual(r.status,'Incomplete')
        self.assertIn(p.LIMIT,r.gaps)
        self.assertTrue(r.blockers)
        with patch.object(p,'MAX_ENTRIES',0):
            self.assertIn(p.LIMIT,p.local(self.src).gaps)
        event = Event()
        event.set()
        with self.assertRaises(Cancelled):
            p.local(self.src,cancel=event)

    def test_link(self):
        try:
            (self.src/'linked').symlink_to(self.dst, target_is_directory=True)
        except OSError:
            self.skipTest('symlinks unavailable')
        self.put('linked/package.json','{}')
        r = p.local(self.src)
        self.assertIn(p.GAP,r.gaps)
        self.assertFalse(r.runtime)

    def test_offline_snapshot_and_corruption(self):
        self.put('requirements.txt','foo==1')
        index = p.backup.create(p.backup.preview(self.src,self.dst))
        self.src.rename(self.root/'offline')
        with self.assertRaises(ValueError):
            p.snapshot(backup_dashboard.scan(self.dst).snapshots[0])
        item = backup_dashboard.scan(self.dst,verify=True).snapshots[0]
        report = p.snapshot(item)
        self.assertEqual(report.snapshot_bytes,6)
        self.assertIn('Python · foo ==1',report.dependencies)
        f = p.backup.read_index(index)[2][0]
        obj = p.backup.object_path(index.parent.parent,f.digest)
        obj.write_bytes(b'bar==1')
        r = p.snapshot(item)
        self.assertEqual(r.status,'Incomplete')
        self.assertFalse(r.dependencies)
