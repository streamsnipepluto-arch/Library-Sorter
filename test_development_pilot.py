import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import development_pilot as pilot
from duplicates import Cancelled


class Pilot(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root,self.scratch = base/'private-root',base/'scratch'
        self.root.mkdir()
        self.scratch.mkdir()
        (self.root/'.git').mkdir()
        (self.root/'private-name.py').write_bytes(b'# private-code')
        (self.scratch/'keep').write_bytes(b'keep')

    def test_content_and_scratch_isolation(self):
        def snapshot():
            return {p:p.read_bytes() for p in self.root.parent.rglob('*') if p.is_file()}
        before = snapshot()
        with patch('project_dashboard.reconcile',side_effect=AssertionError):
            report = pilot.run(self.root,scratch=self.scratch)
        data = json.loads(report.public())
        self.assertNotIn('private',report.public())
        self.assertEqual(data['git_source'],'Git unchecked')
        self.assertEqual(data['inventory'],'consistent')
        self.assertEqual(data['physical_acceptance'],'pending')
        self.assertEqual(data['trial'],'verified on same volume')
        self.assertEqual(before,snapshot())
        self.assertEqual(list(self.scratch.iterdir()),[self.scratch/'keep'])

    def test_git_failure_and_second_pass(self):
        with patch('project_dashboard.reconcile',side_effect=ValueError('private-token')), \
                patch.object(pilot.registry,'collect',return_value=({},'Partial')):
            result = pilot.run(self.root,git=True,live=True)
        self.assertNotIn('private',result.public())
        for label in ('Inventory mismatch','Incomplete inventory','GitHub unavailable','Check Git refs'):
            self.assertIn(label,result.summary['review'])

    def test_source_missing(self):
        (self.root/'private-name.py').unlink()
        self.assertIn('No recognized source',pilot.run(self.root).summary['review'])
        (self.root/'.git').rmdir()
        self.assertIn('No candidates',pilot.run(self.root).summary['review'])

    def test_overlapping_or_failed_trial(self):
        with self.assertRaises(ValueError):
            pilot.run(self.root,scratch=self.root)
        with patch.object(pilot.backup,'restore',side_effect=OSError):
            with self.assertRaises(OSError):
                pilot.run(self.root,scratch=self.scratch)
        self.assertEqual(list(self.scratch.iterdir()),[self.scratch/'keep'])

    def test_cancel(self):
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            pilot.run(self.root,cancel=stop,scratch=self.scratch)

    def test_evidence_hints_and_expected_projects(self):
        (self.root/'private-name.py').unlink()
        expected = ['private-missing']
        for name,hint in [('', 'Empty checkout'),('README.md','Metadata only'),('data.zip','Archive present')]:
            if name:
                (self.root/name).write_bytes(b'not an archive')
            result = pilot.run(self.root,expected=expected)
            self.assertEqual(result.rows[0].hint,hint)
            self.assertIn('Missing expected project',result.summary['review'])
            self.assertNotIn('private',result.public())
            self.assertTrue(pilot.diagnostics.guidance(result.rows[0]))
        with self.assertRaises(ValueError):
            pilot.run(self.root,expected=['../escape'])

    def test_recheck_does_not_treat_lost_projects_as_cleared(self):
        folder = self.root/'sub'
        folder.mkdir()
        (folder/'.git').mkdir()
        first = pilot.run(self.root)
        (folder/'.git').rmdir()
        second = pilot.run(self.root,previous=first)
        self.assertIn('Missing on rescan',second.summary['review'])
        self.assertEqual(second.summary['changes']['unverified projects'],1)
        self.assertFalse(second.summary['changes'].get('cleared'))
        with self.assertRaises(ValueError):
            pilot.run(self.root,git=True,previous=second)
        (folder/'.git').mkdir()
        (folder/'demo.py').write_bytes(b'pass')
        last = pilot.run(self.root,previous=second)
        self.assertEqual(last.summary['changes']['cleared'],1)
        self.assertFalse(last.summary['review'])

    def test_trial_diagnosis_keeps_inventory(self):
        with patch.object(pilot.backup,'restore',side_effect=OSError('private')):
            result = pilot.run(self.root,scratch=self.scratch,diagnose=True)
        self.assertEqual(result.summary['trial_failure'],'restore')
        self.assertIn('Trial failed',result.summary['review'])
        self.assertEqual(result.summary['candidates'],1)
        self.assertNotIn('private',result.public())
        self.assertEqual(list(self.scratch.iterdir()),[self.scratch/'keep'])

    def test_incomplete_recheck_and_nested_project(self):
        nested = self.root/'component'
        nested.mkdir()
        (nested/'requirements.txt').touch()
        (nested/'app.py').write_text('pass')
        first = pilot.run(self.root,expected=['component'])
        self.assertFalse(first.summary['review'])
        with patch.object(pilot.registry,'collect',return_value=({},'Partial')):
            second = pilot.run(self.root,previous=first,expected=['component'])
        self.assertEqual(second.summary['review']['Inventory mismatch'],2)
        fake = pilot.diagnostics.compare(second.rows,first.rows,False)
        self.assertEqual(fake['unverified'],2)
        self.assertFalse(fake.get('cleared'))
