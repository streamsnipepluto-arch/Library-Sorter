import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

import development_discovery as dev
from duplicates import Cancelled


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def write(self, *names):
        for name in names:
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('fixture')

    def items(self, **kwargs):
        return {p.path.relative_to(self.root).as_posix(): p
                for p in dev.discover(self.root, **kwargs).projects}

    def test_nested_projects(self):
        self.write('web/.git/config', 'web/package.json', 'web/src/main.TS',
                   'web/api/requirements.txt', 'web/api/mod/run.py', 'web/api/mod/data.sql',
                   'web/tools/.git', 'web/tools/x.ps1')
        items = self.items()
        self.assertEqual(set(items), {'web', 'web/api', 'web/tools'})
        self.assertEqual(items['web'].languages, (('TypeScript', 1),))
        self.assertEqual(items['web/api'].kind, 'Component')
        self.assertEqual(items['web/api'].files, 2)
        self.assertIn('.git file', items['web/tools'].evidence)
        self.assertEqual(items['web/tools'].parent, self.root/'web')

    def test_noise_and_loose(self):
        self.write('anaconda3/pkgs/x/setup.py', 'node_modules/a/index.js', 'app/.venv/test.py',
                   'app/site-packages/test.py', 'app/example.min.js', 'app/example.d.ts',
                   'app/src/one.py', 'app/src/two.py', 'app/src/test.md', 'scripts/run.cmd')
        items = self.items()
        self.assertEqual(set(items), {'app/src', 'scripts'})
        self.assertEqual(items['app/src'].files, 2)

    def test_engine_and_theme(self):
        self.write('game/Assets/Game.cs', 'game/ProjectSettings/settings.asset',
                   'game/Library/test.csproj', 'shop/layout/theme.liquid',
                   'shop/sections/home.liquid', 'shop/templates/index.json')
        items = self.items()
        self.assertEqual(set(items), {'game', 'shop'})
        self.assertEqual(items['shop'].files, 2)
        self.assertEqual(items['game'].languages, (('C#', 1),))

    def test_git_metadata_only(self):
        self.write('demo/.git/config', 'demo/run.py')
        with patch('builtins.open', side_effect=AssertionError('unexpected file read')):
            self.assertEqual(self.items()['demo'].kind, 'Git marker')

    def test_zip_opt_in_and_malformed(self):
        self.write('bad.zip')
        with zipfile.ZipFile(self.root/'demo.zip', 'w') as z:
            z.writestr('project/node_modules/main.js', '')
            z.writestr('../outside.py', '')
            z.writestr('project/main.rs', '')
        self.assertFalse(self.items())
        before = list(self.root.iterdir())
        result = dev.discover(self.root, archives=True)
        self.assertEqual(len(result.projects), 1)
        self.assertEqual(result.projects[0].languages, (('Rust', 1),))
        self.assertEqual(dict(result.skipped)['Unreadable ZIP'], 1)
        self.assertCountEqual(before, self.root.iterdir())
        with patch.object(dev, 'ZIP_LIMIT', 1):
            self.assertFalse(self.items(archives=True))

    def test_limit_and_cancel(self):
        self.write('one.py', 'two.py')
        self.assertTrue(dev.discover(self.root, max_entries=1).truncated)
        stop = threading.Event()
        with self.assertRaises(Cancelled):
            dev.discover(self.root, lambda msg: stop.set(), stop)

    def test_link(self):
        self.write('real_project/test.py')
        link = self.root/'alias'
        try:
            link.symlink_to(self.root/'real_project', target_is_directory=True)
        except OSError:
            with patch.object(Path, 'lstat', return_value=unittest.mock.Mock(
                    st_mode=0o40755, st_file_attributes=0x400)):
                with self.assertRaises(ValueError):
                    dev.discover(link)
            return
        self.assertEqual(set(self.items()), {'real_project'})
        with self.assertRaises(ValueError):
            dev.discover(link)

    def test_read_error(self):
        with patch.object(os, 'scandir', side_effect=PermissionError):
            result = dev.discover(self.root)
        self.assertEqual(result.skipped, (('Unreadable folder', 1),))
