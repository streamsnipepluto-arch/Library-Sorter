from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from duplicates import Cancelled
import recovery_effectiveness as e
import test_recovery_execution as fixtures


class Effectiveness(unittest.TestCase):
    def correction(self):
        f = fixtures.Execution()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.app = f.app
        self.r = f.apply(f.backup)
        return f

    def test_empty_and_cancel(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(e.scan(root),())
            self.assertFalse(list(root.iterdir()))
            cancel = Event()
            cancel.set()
            with self.assertRaises(Cancelled):
                e.scan(root,cancel=cancel)

    def test_observe_without_mutation(self):
        self.correction()
        first, = e.scan(self.app)
        self.assertEqual(first.state,'Pending')
        self.assertEqual(e.metrics([first]),(0,0,None))
        self.assertEqual(e.scan(self.app),(first,))
        e.drift.check(self.app)
        result, = e.scan(self.app)
        self.assertEqual(result.state,'Cleared')
        self.assertEqual(e.metrics([result])[:2],(1,1))
        self.assertGreaterEqual(result.elapsed,0)

    def test_recurrence(self):
        self.correction()
        e.drift.check(self.app)
        jobs = e.execution.adaptive.schedules
        jobs.retime(self.app,jobs.records(self.app)[0],168,False)
        e.drift.check(self.app)
        result, = e.scan(self.app)
        self.assertEqual(result.state,'Recurring')
        self.assertIsNotNone(result.recurrence)
        self.assertEqual(e.metrics([result])[:2],(0,1))

    def test_same_episode_open(self):
        self.correction()
        jobs = e.execution.adaptive.schedules
        jobs.retime(self.app,jobs.records(self.app)[0],168,False)
        e.drift.check(self.app)
        result, = e.scan(self.app)
        self.assertEqual(result.state,'Still open')
        self.assertEqual(e.metrics([result]),(0,1,None))

    def test_rollback_excluded(self):
        self.correction()
        e.drift.check(self.app)
        undo = e.execution.rollback(self.app,self.r,confirmed=True)
        e.drift.check(self.app)
        result, = e.scan(self.app)
        self.assertEqual(result.rollback,undo)
        self.assertEqual(result.state,'Rolled back')
        self.assertEqual(e.metrics([result]),(0,0,None))

    def test_unassigned_and_missing(self):
        f = self.correction()
        f.case.assign(None)
        e.drift.check(self.app)
        result, = e.scan(self.app)
        self.assertEqual(result.state,'Unassigned')
        self.assertFalse(result.elapsed)
        (self.app/e.drift.DB).unlink()
        self.assertEqual(e.scan(self.app)[0].state,'Unknown')

    def test_policy_revision(self):
        f = self.correction()
        f.case.assign('Dormant')
        e.drift.check(self.app)
        self.assertEqual(e.scan(self.app)[0].state,'Policy changed')

    def test_legacy_and_superseded(self):
        self.correction()
        f = e.scan(self.app)[0].finding
        a = replace(self.r,stamp=10*10**9)
        b = replace(a,token='another',stamp=11*10**9)
        gap = replace(f,first=1,last=11,ended=16,outcome='Cleared')
        rows = e.analyze([a,b],{},[gap],20)
        self.assertEqual([i.state for i in rows],['Cleared','Superseded'])
        self.assertEqual(e.metrics(rows),(1,1,5))
        for other in (replace(gap,first=10),replace(gap,source='other'),replace(gap,ended=21)):
            self.assertEqual(e.analyze([a],{},[other],20)[0].state,'Unknown')
