from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import migration_repair as repair
from migration_validation import Finding, Report
import project_portability as port
from destination_compatibility import Check


class RepairPlanning(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.root = self.folder/'app'
        self.root.mkdir()
        declarations = port.Report(str(self.folder/'archive.zip'),'Migration ZIP',('Python >=3.11',),
                                   (),(),(),(),(),(),2048)
        self.report = Report(self.folder/'archive.zip',self.root,'a'*64,'2026-12-30T00:00:00+00:00',
                             4,4,(),(),declarations)
        self.matched = (Check('Python','>=3.11','3.12.0','Matched',''),)

    def test_clean_requires_trial_without_repairs(self):
        plan = repair.build(self.report,self.matched)
        self.assertEqual([s.priority for s in plan.steps],['Verify'])
        self.assertFalse(plan.document()['changes_applied'])
        self.assertFalse(plan.document()['build_tested'])

    def test_order_and_preservation(self):
        report = replace(self.report,matched=1,issues=(
            Finding('a','Changed','SHA-256 differs'),Finding('b','Missing','Missing'),
            Finding('c','Missing','Missing'),Finding('notes','Extra','Local addition')))
        plan = repair.build(report)
        titles = [s.title for s in plan.steps]
        self.assertLess(titles.index('Protect local edits'),titles.index('Create a clean reference copy'))
        self.assertLess(titles.index('Create a clean reference copy'),titles.index('Recover missing files'))
        self.assertEqual(titles.count('Create a clean reference copy'),1)
        self.assertIn('2.00 KiB',plan.steps[titles.index('Create a clean reference copy')].impact)
        self.assertEqual(len(plan.steps[titles.index('Recover missing files')].evidence),2)
        self.assertEqual(plan.steps[-1].priority,'Verify')
        self.assertTrue(all(s.impact and s.verify and s.proposal for s in plan.steps))

    def test_hold_and_unknown(self):
        report = replace(self.report,matched=1,issues=(
            Finding('link','Unchecked','linked'),Finding('file','Conflict','folder'),
            Finding('unknown','New finding','unknown')))
        plan = repair.build(report)
        self.assertEqual(plan.status,'Resolve blockers')
        self.assertEqual(len(plan.steps[0].evidence),2)
        self.assertEqual([s.priority for s in plan.steps[:2]],['Hold','Hold'])
        self.assertEqual(repair.build(replace(self.report,matched=0)).status,'Resolve blockers')

    def test_runtime_states_and_dependencies(self):
        unchecked = repair.build(self.report)
        self.assertIsNone(unchecked.document()['tools'])
        self.assertTrue(any('Unchecked' in s.evidence[0] for s in unchecked.steps))
        report = replace(self.report,dependencies=tuple(Finding(n,state,'local')
             for n,state in [('a','Not detected'),('b','Mismatch'),('c','Manual'),('d','Detected')]))
        blocked = (Check('Python','>=3.11','3.10.1','Blocked',''),)
        plan = repair.build(report,blocked)
        titles = [s.title for s in plan.steps]
        self.assertLess(titles.index('Select compatible runtimes'),titles.index('Align dependency versions'))
        self.assertIn('Locate dependency environments',titles)
        self.assertIn('Verify ambiguous dependencies',titles)
        self.assertNotIn('d  ·  local',str(plan.document()))

    def test_config_and_gaps(self):
        info = replace(self.report.declarations,blockers=(port.GIT_POINTER,),
                       review=(port.SECRET,port.EXTERNAL,'Check lockfiles'),gaps=(port.LIMIT,))
        plan = repair.build(replace(self.report,declarations=info),self.matched)
        self.assertEqual(sum(s.priority=='Hold' for s in plan.steps),2)
        self.assertEqual(sum(s.priority=='Review' for s in plan.steps),3)

    def test_private_plan_and_cancellation(self):
        item = self.root/'main.py'
        item.write_text('preserved')
        with patch.object(repair.compatibility,'probe',side_effect=AssertionError):
            plan = repair.build(self.report)
        first = repair.save(plan,self.folder)
        self.assertNotEqual(first,repair.save(plan,self.folder))
        raw = first.read_text(encoding='utf8')
        self.assertNotIn(str(self.folder),raw)
        self.assertEqual(json.loads(raw)['package_sha256'],self.report.digest)
        self.assertEqual(item.read_text(),'preserved')
        for folder in (self.root,self.folder/repair.backup.VAULT):
            folder.mkdir(exist_ok=True)
            with self.assertRaises(ValueError):
                repair.save(plan,folder)
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            repair.build(self.report,cancel=stop)
