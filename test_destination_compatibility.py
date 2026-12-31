from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import subprocess
import destination_compatibility as d
from duplicates import Cancelled
from project_portability import Report


class Destination(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src, self.dst = self.root/'source', self.root/'destination'
        self.src.mkdir()
        self.dst.mkdir()
        self.report = Report(str(self.src), 'Local project', ('Python >=3.11,<4',), (), (), (), (), (), ())

    def test_constraints(self):
        for tool, spec, current, answer in [
            ('Python','>=3.11,<4','3.12.1',True), ('Python','>=3.11,<4','4.0.0',False),
            ('Python','3.11','3.11.2',True), ('Python','==3.11','3.11.2',False),
            ('Rust','1.80','1.81.0',True), ('Node.js','>=20 <23','22.4.1',True),
            ('Node.js','^18 || ^20','20.1.0',None), ('Node.js','>=20','18.0.1',False),
            ('.NET SDK','8.0.101','8.0.102',False), ('Git','','',None)]:
            with self.subTest(spec=spec):
                self.assertIs(d.satisfies(tool,spec,current),answer)

    def test_estimate_and_mismatch(self):
        (self.src/'.git').mkdir()
        (self.src/'.git'/'index').write_bytes(b'abc')
        (self.src/'node_modules').mkdir()
        (self.src/'node_modules'/'large').write_bytes(b'xyz')
        with patch.object(d,'probe',return_value='3.10.0'):
            result = d.assess(self.report,self.dst,{'Python':True})
        self.assertEqual(result.required,6)
        self.assertEqual(result.status,'Resolve first')
        self.assertEqual(result.checks[1].state, d.BLOCK)
        self.assertEqual(list(self.dst.iterdir()),[])

    def test_offline_and_storage(self):
        report = replace(self.report,snapshot_bytes=32,origin='Verified snapshot')
        self.src.rmdir()
        with patch.object(d.shutil,'disk_usage',return_value=SimpleNamespace(free=31)), \
                patch.object(d,'probe',return_value='3.12.1'):
            result = d.assess(report,self.dst,{'Python':True})
        self.assertEqual(result.checks[0].state,d.BLOCK)
        self.assertEqual(result.checks[1].state,d.MATCH)
        self.assertIn('1 B',result.checks[0].advice)

    def test_unknowns_and_original_blockers(self):
        report = replace(self.report,runtime=('Unity 2022.3.1f1','.NET target net8.0','Rust 1.80'),
                         git=('Git LFS rules',))
        with patch.object(d,'footprint',return_value=None):
            result = d.assess(report,self.dst,{})
        self.assertEqual(result.status,'Review required')
        self.assertTrue(all(c.state == d.REVIEW for c in result.checks))
        self.assertEqual({c.name for c in result.checks},
            {'Storage','Rust','Cargo','Git','Git LFS','Unity','Target framework','.NET SDK'})
        with patch.object(d,'probe',return_value='3.12.1'):
            self.assertEqual(d.assess(self.report,self.dst,{'Python':True}).status,'Ready for trial')
            blocked = replace(self.report, blockers=('external Git pointer',))
            self.assertEqual(d.assess(blocked,self.dst,{'Python':True}).status,'Resolve first')

    def test_path_and_probe(self):
        tool = 'python.exe' if os.name == 'nt' else 'python'
        for parent in (self.src,self.dst,self.root):
            exe = parent/tool
            exe.write_bytes(b'fixture')
            exe.chmod(0o700)
        with patch.object(os,'get_exec_path',return_value=['.', str(self.src),str(self.dst),str(self.root)]):
            entry = d.resolve(self.report,self.dst)['Python']
        self.assertEqual(entry[0],exe)
        with patch.object(d.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=b'Python 3.11.9')) as run:
            self.assertEqual(d.probe('Python',entry),'3.11.9')
            self.assertEqual(run.call_args.args[0],[str(exe),'-I','-S','--version'])
            self.assertNotIn('PYTHONPATH',run.call_args.kwargs['env'])
            run.side_effect = subprocess.TimeoutExpired('python',5)
            self.assertEqual(d.probe('Python',entry),'')
            exe.write_bytes(b'changed tool')
            self.assertEqual(d.probe('Python',entry),'')
            self.assertEqual(run.call_count,2)

    def test_reject_and_cancel(self):
        for path in (self.src,self.dst/d.backup.VAULT):
            path.mkdir(exist_ok=True)
            with self.assertRaises(ValueError):
                d.assess(self.report,path,{})
        event = Event()
        event.set()
        with self.assertRaises(Cancelled):
            d.assess(self.report,self.dst,{},cancel=event)
