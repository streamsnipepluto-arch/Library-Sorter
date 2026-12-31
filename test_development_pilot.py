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
