from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import recovery_drift as drift
import recovery_policies as policies
from duplicates import Cancelled


class Drift(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.p = policies.PRESETS[1]
        self.path = str(self.root/'demo')

    def report(self,*issues,policy=None,warnings=()):
        policy = policy or self.p
        return policies.Report(policies.Catalog((policy,),{self.path:policy.name}),
            (policies.Project(self.path,policy,issues,()),),warnings)

    def test_live_catalog_and_unassignment(self):
        self.assertFalse((self.root/drift.FLAG).exists())
        paths = [self.path,str(self.root/'other'/'demo')]
        policies.save(self.root,policies.load(self.root),sources=paths,assign=self.p.name,approved=True)
        result = drift.check(self.root)
        self.assertEqual((result.assigned,result.new),(2,4))
        self.assertEqual(result.active[0].priority,'Critical')
        self.assertTrue(all(f.action for f in result.active))
        policies.save(self.root,policies.load(self.root),sources=paths[:1],approved=True)
        result = drift.check(self.root)
        self.assertEqual(len(result.active),2)
        self.assertEqual([f.outcome for f in result.history],['Unassigned']*2)

    def test_repeat_score_clear_reopen(self):
        def low(score):
            return self.report(f'Readiness {score}/75 below 65/75')
        drift.record(self.root,low(45),100)
        result = drift.record(self.root,low(55),200)
        f, = result.active
        self.assertEqual((result.new,f.first,f.last,f.checks),(0,100,200,2))
        self.assertIn('55/75',f.detail)
        result = drift.record(self.root,self.report(),300)
        self.assertEqual(result.history[0].outcome,'Cleared')
        result = drift.record(self.root,low(60),400)
        self.assertEqual((result.new,result.active[0].first),(1,400))

    def test_profile_revision(self):
        drift.record(self.root,self.report('No recovery drill'),1)
        result = drift.record(self.root,self.report('No recovery drill',policy=replace(self.p,minimum=60)),2)
        self.assertEqual(result.history[0].outcome,'Policy changed')
        self.assertEqual(result.new,1)

    def test_incomplete_does_not_clear(self):
        original = drift.record(self.root,self.report('Backup paused'),20)
        result = drift.record(self.root,self.report(warnings=('Partial coverage',)),50)
        self.assertEqual(result.active,original.active)
        self.assertEqual(result.observed,20)
        with self.assertRaises(ValueError):
            drift.record(self.root,replace(self.report(),projects=()),60)

    def test_cancel_and_clock(self):
        drift.record(self.root,self.report('Backup paused'),10)
        with self.assertRaises(ValueError):
            drift.record(self.root,self.report(),9)
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            drift.check(self.root,cancel=stop)
        self.assertEqual(drift.record(self.root,self.report('Backup paused'),11).new,0)

    def test_escalation(self):
        report = self.report('No recovery drill')
        self.assertEqual(drift.record(self.root,report,1).active[0].priority,'Review')
        self.assertEqual(drift.record(self.root,report,86401).active[0].priority,'High')
