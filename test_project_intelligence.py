import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import project_intelligence as intel
from duplicates import Cancelled


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.now = 1800000000

    def write(self, name, content='fixture', days=1):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        stamp = self.now - days*86400
        os.utime(path, (stamp, stamp))
        return path

    def scan(self):
        report = intel.analyze(self.root, now=self.now)
        return {p.path.relative_to(self.root).as_posix(): p for p in report.profiles}

    def test_tree_matches_require_paths_and_manifests(self):
        for name in ['a', 'b', 'c', 'd']:
            self.write(name+'/package.json', '{}' if name != 'c' else '{"name":"changed"}')
            self.write(name+('/src/main.js' if name != 'd' else '/app.js'))
        self.write('b/node_modules/hidden/app.js')
        self.write('b/photo.jpg')
        self.write('a/api/requirements.txt', 'flask')
        self.write('a/api/main.py')
        rows = self.scan()
        self.assertEqual(set(rows['a'].matches), {self.root/'a', self.root/'b'})
        self.assertEqual(rows['a/api'].parent, self.root/'a')
        self.assertFalse(rows['a'].dependencies)
        self.assertFalse(rows['c'].matches or rows['d'].matches)

    def test_overlap_counts_distinct_content(self):
        for name in ['a', 'b', 'c']:
            self.write(name+'/main.js', 'first')
            self.write(name+'/copy.js', 'first')
            self.write(name+'/helper.js', 'second' if name != 'c' else 'third')
            self.write(name+'/unique.py', name)
        rows = self.scan()
        self.assertEqual(rows['a'].related, ((self.root/'b', 2),))
        self.assertFalse(rows['c'].related)

    def test_common_files_and_empty_sources(self):
        for i in range(21):
            self.write(f'{i}/main.py', 'shared')
            self.write(f'{i}/extra.py', 'common')
            self.write(f'{i}/custom.py', str(i))
        self.write('empty/a.py', '')
        self.write('empty2/a.py', '')
        self.assertTrue(all(not p.related and not p.matches for p in self.scan().values()))

    def test_activity_boundaries(self):
        for day in [-1, 30, 31, 180]:
            self.write(f'{day}/one.py', days=day)
        self.write('180/old.py', days=300)
        self.write('180/photo.png', days=0)
        self.write('none/.git/config')
        rows = self.scan()
        self.assertEqual([rows[k].activity for k in ['-1','30','31','180','none']],
                         ['Future date', 'Recent', 'Quiet', 'Dormant', 'Unknown'])

    def test_packages_and_privacy(self):
        self.write('a/package.json', '{"dependencies":{"@org/tool":"https://secret@host"},'
                   '"devDependencies":{"dev":"1"},"scripts":{"test":"secret"}}')
        self.write('a/requirements.txt', 'A_b[extra]>=1\n# secret\n-r other.txt\nhttps://secret@host')
        self.write('a/code.csproj', '<Project><PackageReference Include="Serilog"/></Project>')
        a = self.scan()['a']
        self.assertEqual(a.dependencies, {'npm · @org/tool', 'npm · dev', 'Python · a-b', 'NuGet · Serilog'})
        self.assertNotIn('secret', repr(a))

    def test_toml_and_fallback(self):
        self.write('a/pyproject.toml', '[project]\ndependencies=["requests>=2"]')
        self.write('a/Cargo.toml', '[dependencies]\nserde="1"')
        if intel.tomllib:
            self.assertEqual(self.scan()['a'].dependencies, {'Python · requests', 'Cargo · serde'})
        with patch.object(intel, 'tomllib', None):
            self.assertTrue(self.scan()['a'].warnings)

    def test_invalid_manifest_and_no_execution(self):
        self.write('a/package.json', '[]')
        self.write('a/b.csproj', '<!DOCTYPE Project><Project/>')
        self.write('a/setup.py', 'raise RuntimeError()')
        self.write('broken.zip')
        a = self.scan()['a']
        self.assertTrue(a.warnings)
        self.assertFalse(a.dependencies)

    def test_read_limits_and_changes(self):
        self.write('a/test.py')
        self.write('b/test.py')
        for limit in ['FILE_LIMIT', 'READ_LIMIT', 'MAX_FILES']:
            with patch.object(intel, limit, 0):
                self.assertTrue(all(p.activity == 'Incomplete' and not p.matches for p in self.scan().values()))
        with patch.object(intel.fs, 'stamp', return_value=(0, 0, 0, 0)):
            self.assertTrue(self.scan()['a'].warnings)

    def test_partial_discovery_withholds_matches(self):
        self.write('a/test.py')
        self.write('b/test.py')
        original = intel.dev.discover
        with patch.object(intel.dev, 'discover', side_effect=lambda *a, **k: original(*a, **k, max_entries=3)):
            report = intel.analyze(self.root)
        self.assertTrue(report.partial)
        self.assertTrue(report.profiles)
        self.assertFalse(any(p.matches for p in report.profiles))

    def test_cancel_during_comparison(self):
        self.write('a/test.py')
        stop = threading.Event()
        with self.assertRaises(Cancelled):
            intel.analyze(self.root, lambda msg: stop.set() if msg.startswith('Comparing') else None, stop)

    def test_unreadable_subtree_preserves_sibling_matches(self):
        for name in ['a', 'b', 'c']:
            self.write(name+'/package.json', '{}')
            self.write(name+'/code.py')
        self.write('a/missing/extra.py')
        original = os.scandir

        def scan(path):
            if path == self.root/'a/missing':
                raise PermissionError
            return original(path)

        with patch.object(os, 'scandir', side_effect=scan):
            rows = self.scan()
        self.assertEqual(rows['a'].activity, 'Incomplete')
        self.assertEqual(len(rows['b'].matches), 2)


class EnumerationIdentity(unittest.TestCase):
    def test_partial_file_identity_and_later_change(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as tmp:
            path = Path(tmp).resolve()/'app.py'
            path.write_bytes(b'one')
            info = path.lstat()
            entry = SimpleNamespace(path=str(path))
            partial = SimpleNamespace(st_ino=0,st_dev=0,st_nlink=0,st_size=3,st_mtime_ns=info.st_mtime_ns)
            observed = intel.dev.observed_stat(entry,partial)
            self.assertEqual(intel.read(path,observed),b'one')
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                intel.read(path,observed)
            with self.assertRaises(ValueError):
                intel.dev.observed_stat(entry,partial)
