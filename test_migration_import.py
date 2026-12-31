from hashlib import sha256
from pathlib import Path
import os
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from duplicates import Cancelled
import migration_import as m


class Import(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.dest = self.root/'output'
        self.dest.mkdir()
        self.zip = self.root/'fixture.zip'

    def fixture(self, source=None, alter=None, link=False):
        data = {'RESTORE.txt':b'guide','ENVIRONMENT.txt':b'Node.js 0.0.1'}
        data.update(source or {'project/main.py':b'pass'})
        sums = ''.join(f'{sha256(v).hexdigest()}  {k}\n' for k,v in data.items())
        data['SHA256SUMS'] = (alter(sums) if alter else sums).encode()
        with ZipFile(self.zip,'w') as archive:
            for name, value in data.items():
                info = ZipInfo(name)
                if link and name.startswith('project/'):
                    info.external_attr = 0o120777 << 16
                archive.writestr(info,value)

    def preview(self):
        return m.preview(self.zip,self.dest,'Atlas')

    def test_builder_round_trip(self):
        src = self.root/'source'
        (src/'sub').mkdir(parents=True)
        (src/'sub'/'café.py').write_bytes(b'x'*(m.CHUNK+10))
        (src/'requirements.txt').write_text('example==1.2')
        (src/'.env').write_text('excluded')
        self.zip = m.package.build(m.package.preview(m.portability.local(src)), self.root)
        plan = self.preview()
        self.assertTrue(plan.ready)
        self.assertEqual(list(self.dest.iterdir()),[])
        self.assertIn('Python · example ==1.2',plan.report.dependencies)
        result = m.restore(plan)
        self.assertEqual((result/'sub'/'café.py').read_bytes(),b'x'*(m.CHUNK+10))
        self.assertEqual(set(p.name for p in result.iterdir()),{'sub','requirements.txt'})
        self.assertTrue(self.zip.exists())

    def test_zip64_layout(self):
        with patch.object(m.zipfile,'ZIP64_LIMIT',10):
            self.fixture()
        self.assertTrue(self.preview().ready)

    def test_recompute_declarations(self):
        self.fixture({'project/package.json':b'{"engines":{"node":">=20"}}'})
        self.assertIn('Node.js >=20', self.preview().report.runtime)

    def test_invalid_index_or_digest(self):
        for alter in (lambda s:s[66:], lambda s:s+s,lambda s:'0'*64+s[64:],
                      lambda s:s.replace('project/main.py','project/other.py')):
            self.fixture(alter=alter)
            with self.assertRaises(ValueError):
                self.preview()

    def test_unsafe_or_ambiguous_layout(self):
        for names in [('project/../a',),('project/c:foo',),('project/CON.txt',),('project/a\\b',),
                      ('project/a','project/A'), ('project/a','project/a/b'),
                      ('project/A/foo','project/a/bar'), ('project/.git/config',),
                      ('project/é','project/e\u0301'),('/outside',),('project/a/',)]:
            with self.subTest(names=names):
                self.fixture(dict.fromkeys(names,b'x'))
                with self.assertRaises(ValueError):
                    self.preview()
        self.fixture(link=True)
        with self.assertRaises(ValueError):
            self.preview()
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_limits_and_names(self):
        self.fixture()
        with patch.object(m,'MAX_TOTAL',10):
            with self.assertRaises(ValueError):
                self.preview()
        for name in ('', '..', 'folder/sub', 'NUL', 'bad.', 'bad:', m.backup.VAULT):
            with self.assertRaises(ValueError):
                m.preview(self.zip,self.dest,name)

    def test_change_after_review(self):
        self.fixture()
        plan = self.preview()
        self.fixture({'project/main.py':b'fail'})
        with self.assertRaises(ValueError):
            m.restore(plan)
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_existing_and_late_conflict(self):
        self.fixture()
        plan = self.preview()
        other = self.dest/'ATLAS'
        other.mkdir()
        self.assertTrue(self.preview().conflict)
        with self.assertRaises(ValueError):
            m.restore(plan)
        other.rmdir()
        real = m.publish

        def race(stage, target):
            target.mkdir()
            real(stage,target)

        with patch.object(m,'publish',side_effect=race):
            with self.assertRaises(OSError):
                m.restore(plan)
        self.assertEqual(list(self.dest.iterdir()),[plan.target])
        self.assertFalse(list(plan.target.iterdir()))

    def test_cancel_and_failed_readback(self):
        self.fixture()
        plan = self.preview()
        stop = Event()
        with patch.object(m.backup,'stream',return_value='wrong'):
            with self.assertRaises(ValueError):
                m.restore(plan)
        with self.assertRaises(Cancelled):
            m.restore(plan,lambda msg:stop.set() if 'migration files' in msg else None,stop)
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_low_space_recheck(self):
        self.fixture()
        plan = self.preview()
        with patch.object(m.shutil,'disk_usage',return_value=SimpleNamespace(free=0)):
            self.assertFalse(self.preview().ready)
            with self.assertRaises(ValueError):
                m.restore(plan)
        self.assertEqual(list(self.dest.iterdir()),[])
