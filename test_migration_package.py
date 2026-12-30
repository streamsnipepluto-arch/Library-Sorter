from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import backup_dashboard
from duplicates import Cancelled
import migration_package as m
import project_portability as port


class Package(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src, self.dst = self.root/'project', self.root/'output'
        self.src.mkdir()
        self.dst.mkdir()
        self.put('src/main.py', 'pass')
        self.put('requirements.txt', 'example==1.2')

    def put(self, name, text):
        path = self.src/name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text,encoding='utf8')

    def plan(self):
        return m.preview(port.local(self.src))

    def test_defaults_and_checksums(self):
        for name in ['.env.local','.git/config','key.pem','node_modules/pkg/a.js','target/large',
                     '.aws/config','cache.zip','identity.p12','private/credentials.json']:
            self.put(name,'private-value')
        self.put('app.json','{"password":"private-value"}')
        self.put('art/café.obj','mesh')
        plan = self.plan()
        self.assertIn('Possible credential',{e.reason for e in plan.entries})
        path = m.build(plan,self.dst)
        with ZipFile(path) as archive:
            self.assertEqual(set(archive.namelist()), {'project/src/main.py','project/requirements.txt',
                'project/art/café.obj','ENVIRONMENT.txt','RESTORE.txt','SHA256SUMS'})
            self.assertIn(b'example ==1.2',archive.read('ENVIRONMENT.txt'))
            lines = archive.read('SHA256SUMS').decode().splitlines()
            self.assertEqual(len(lines),5)
            for line in lines:
                digest, name = line.split('  ',1)
                self.assertEqual(sha256(archive.read(name)).hexdigest(),digest)
                self.assertNotIn(str(self.root).encode(),archive.read(name))
        self.assertTrue((self.src/'.env.local').exists())

    def test_manual_selection_and_no_new_files(self):
        plan = self.plan()
        self.put('late.txt','late')
        with ZipFile(m.build(plan,self.dst,{'requirements.txt'})) as archive:
            self.assertNotIn('project/late.txt',archive.namelist())
            self.assertNotIn('project/requirements.txt',archive.namelist())
            self.assertNotIn(b'example',archive.read('ENVIRONMENT.txt'))
        with self.assertRaises(ValueError):
            m.build(plan,self.dst,{e.name for e in plan.entries})

    def test_snapshot_offline_and_corrupt(self):
        self.put('.git/config','private')
        vault = self.root/'backups'
        vault.mkdir()
        index = m.backup.create(m.backup.preview(self.src,vault))
        item = backup_dashboard.scan(vault,verify=True).snapshots[0]
        self.src.rename(self.root/'offline')
        plan = m.preview(port.snapshot(item))
        with ZipFile(m.build(plan,self.dst)) as archive:
            self.assertIn('project/src/main.py',archive.namelist())
            self.assertNotIn('project/.git/config',archive.namelist())
        digest = next(e.digest for e in plan.entries if e.name == 'src/main.py')
        m.backup.object_path(index.parent.parent,digest).write_bytes(b'fail')
        with self.assertRaises(ValueError):
            m.build(plan,self.dst)
        self.assertEqual(len(list(self.dst.iterdir())),1)

    def test_change_cancel_and_failed_readback(self):
        plan = self.plan()
        self.put('src/main.py','fail')
        with self.assertRaises(ValueError):
            m.build(plan,self.dst)
        plan = self.plan()
        event = Event()
        with self.assertRaises(Cancelled):
            m.build(plan,self.dst,progress=lambda msg:event.set() if 'Verifying' in msg else None,cancel=event)
        with patch.object(m,'verify',side_effect=ValueError):
            with self.assertRaises(ValueError):
                m.build(plan,self.dst)
        self.assertEqual(list(self.dst.iterdir()),[])

    def test_wrong_member_or_digest(self):
        path = self.dst/'test.zip'
        with ZipFile(path,'w') as archive:
            archive.writestr('a','data')
        for expected in ({'a':'bad'}, {'b':'bad'}):
            with self.assertRaises(ValueError):
                m.verify(path,expected)

    def test_destinations_and_no_clobber(self):
        plan = self.plan()
        for path in [self.src, self.src/'src',self.dst/m.backup.VAULT]:
            path.mkdir(exist_ok=True)
            with self.assertRaises(ValueError):
                m.build(plan,path)
        with patch.object(m,'uuid4') as uuid:
            uuid.return_value.hex = 'fixed'
            path = self.dst/'Migration-fixed.zip'
            path.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):
                m.build(plan,self.dst)
            self.assertEqual(path.read_bytes(),b'keep')

    def test_link_rejected(self):
        try:
            (self.src/'link').symlink_to(self.src/'src/main.py')
        except OSError:
            self.skipTest('links unavailable')
        with self.assertRaises(ValueError):
            self.plan()

    def test_split_signature(self):
        screen = m.Screen()
        screen.write(b'-----BEGIN OPEN')
        screen.write(b'SSH PRIVATE KEY-----')
        self.assertTrue(screen.flagged)
