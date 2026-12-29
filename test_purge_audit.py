"""Dashboard audit status and Windows subprocess integration."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import purge_audit as audit


class LocalCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)/'LibrarySorter'/'Reports'
        self.directory.mkdir(parents=True)
        self.report = self.directory/'audit-test.txt'
        self.report.write_text('disposable result',encoding='utf8')
        self.summary = self.directory/audit.SUMMARY

    def save(self,total=14,failed=0,skip=0):
        result = SimpleNamespace(testsRun=total,failures=[None]*failed,errors=[],skipped=[None]*skip,
                                 wasSuccessful=lambda:not failed)
        audit.write(self.directory,'test',self.report,result)
        return audit.latest(self.directory)

    def test_status_and_version(self):
        with patch.object(audit.sys,'platform','win32'):
            self.assertEqual(audit.latest(self.directory).status,'Unknown')
            self.assertEqual(self.save().status,'Passed')
            with patch.object(audit,'VERSION','future'):
                self.assertEqual(audit.latest(self.directory).status,'Outdated')
            self.assertEqual(self.save(failed=1).status,'Failed')
            self.assertEqual(self.save(skip=1).status,'Incomplete')
            self.assertEqual(self.save(total=13).status,'Incomplete')
            audit.write(self.directory,'new')
            self.assertEqual(audit.latest(self.directory).status,'Incomplete')

    def test_report_integrity_and_scope(self):
        self.save()
        self.report.write_text('changed')
        self.assertFalse(audit.latest(self.directory).report)
        self.save()
        info = json.loads(self.summary.read_text())
        info['name'] = '../audit-other.txt'
        self.summary.write_text(json.dumps(info))
        self.assertFalse(audit.latest(self.directory).report)
        self.summary.write_text('{')
        self.assertEqual(audit.latest(self.directory).status,'Incomplete')

    def test_timeout_does_not_reuse_previous_pass(self):
        with patch.object(audit.sys,'platform','win32'),patch.object(subprocess,'run',side_effect=subprocess.TimeoutExpired('audit',180)):
            self.assertEqual(self.save().status,'Passed')
            self.assertEqual(audit.run(self.directory).status,'Incomplete')
            self.assertEqual(audit.latest(self.directory).status,'Incomplete')

    def test_native_runner(self):
        with patch.dict(os.environ,LOCALAPPDATA=str(self.directory.parents[1])):
            result = audit.run(self.directory)
        if os.name=='nt':
            self.assertEqual(result.status,'Passed',result.message+result.report[-1800:])
            self.assertIn('test_real_disposition_and_no_undo',result.report)
        else:
            self.assertEqual(result.status,'Incomplete')
        self.assertFalse((self.directory/'history.sqlite3').exists())
