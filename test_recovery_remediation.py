from dataclasses import replace
from threading import Event
from unittest.mock import patch
import unittest

from duplicates import Cancelled
import recovery_remediation as engine
import test_recovery_drills as fixtures

p = engine.policies


class Planning(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.Drills()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.f = self.case.f
        self.app = self.f.app
        self.source = str(self.f.src)
        self.assign('Mission-critical')

    def assign(self,name):
        p.save(self.app,p.load(self.app),sources=[self.source],assign=name,approved=True)

    def ready(self):
        p.schedules.enroll(self.app,p.backup.preview(self.f.src,self.f.dest),168,False)
        p.drills.run(self.app,self.case.rule())
        plan, = engine.scan(self.app)
        return plan

    def test_missing_enrollment(self):
        plan, = engine.scan(self.app)
        self.assertEqual(plan.state,'Blocked')
        self.assertIn('Hourly',plan.steps[0])
        with self.assertRaises(ValueError):
            engine.review(self.app,plan,True,confirmed=True)
        self.assertFalse(p.schedules.records(self.app))

    def test_review_only(self):
        plan = self.ready()
        self.assertEqual(plan.state,'Pending')
        self.assertEqual(len(plan.gaps),3)
        self.assertTrue(all(r.needed>engine.adaptive.RESERVE for r in plan.storage))
        self.assertIn('Weekly → Hourly',plan.steps[0])
        self.assertIn('Weekly → Daily',plan.steps[2])
        with self.assertRaises(ValueError):
            engine.review(self.app,plan,True)
        engine.review(self.app,plan,True,confirmed=True)
        approved, = engine.scan(self.app)
        self.assertEqual(approved.state,'Approved')
        self.assertEqual(p.schedules.records(self.app)[0]['hours'],168)
        self.assertEqual(self.case.rule()['days'],7)
        with self.assertRaises(ValueError):
            engine.review(self.app,plan,True,confirmed=True)
        engine.review(self.app,approved,False,confirmed=True)
        self.assertEqual(engine.scan(self.app)[0].state,'Pending')

    def test_stale_and_forged(self):
        plan = self.ready()
        with self.assertRaises(ValueError):
            engine.review(self.app,replace(plan,steps=('different',)),True,confirmed=True)
        self.assign('Dormant')
        with self.assertRaises(ValueError):
            engine.review(self.app,plan,True,confirmed=True)
        self.assertFalse((self.app/engine.DB).exists())

    def test_storage_drop(self):
        plan = self.ready()
        with patch.object(engine.adaptive.shutil,'disk_usage') as space:
            space.return_value.free = 0
            self.assertEqual(engine.scan(self.app)[0].state,'Blocked')
            with self.assertRaises(ValueError):
                engine.review(self.app,plan,True,confirmed=True)

    def test_reopened_requires_review(self):
        plan = self.ready()
        engine.review(self.app,plan,True,confirmed=True)
        self.assign(None)
        self.assertEqual(engine.scan(self.app),())
        self.assign('Mission-critical')
        self.assertFalse(engine.scan(self.app)[0].approved)

    def test_incomplete_and_cancel(self):
        report = p.scan(self.app)
        with patch.object(p,'scan',return_value=replace(report,warnings=('Incomplete',))):
            with self.assertRaises(ValueError):
                engine.scan(self.app)
        event = Event()
        event.set()
        with self.assertRaises(Cancelled):
            engine.scan(self.app,cancel=event)
        self.assertFalse((self.app/engine.DB).exists())
