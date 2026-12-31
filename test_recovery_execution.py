from dataclasses import replace
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import recovery_execution as engine
import test_recovery_remediation as fixtures
from duplicates import Cancelled

planner = engine.planner
jobs = engine.adaptive.schedules


class Execution(unittest.TestCase):
    def setUp(self):
        f = self.case = fixtures.Planning()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.app = f.app
        self.plan = planner.review(self.app,f.ready(),True,confirmed=True)
        self.backup,self.drill = engine.actions(self.plan)

    def apply(self,action):
        return engine.execute(self.app,self.plan,action,confirmed=True)

    def test_backup_and_undo(self):
        original = dict(jobs.records(self.app)[0])
        r = self.apply(self.backup)
        self.assertEqual(engine.history(self.app),((r,True),))
        updated = jobs.records(self.app)[0]
        self.assertEqual(updated['hours'],1)
        self.assertLessEqual(updated['due'],original['due'])
        self.assertEqual(self.case.case.rule()['days'],7)
        with self.assertRaises(ValueError):
            self.apply(self.drill)
        with self.assertRaises(ValueError):
            engine.rollback(self.app,r)
        undo = engine.rollback(self.app,r,confirmed=True)
        self.assertEqual(undo.undo_of,r.token)
        restored = dict(jobs.records(self.app)[0])
        self.assertNotEqual(restored['generation'],original['generation'])
        self.assertEqual(restored,dict(original,generation=restored['generation']))
        self.assertFalse(any(ok for _,ok in engine.history(self.app)))
        with self.assertRaises(ValueError):
            engine.rollback(self.app,r,confirmed=True)
        self.assertFalse(planner.scan(self.app)[0].approved)

    def test_drill_and_undo(self):
        r = self.apply(self.drill)
        self.assertEqual(self.case.case.rule()['days'],1)
        self.assertEqual(jobs.records(self.app)[0]['hours'],168)
        self.assertEqual(r.change,'Weekly → Daily')
        engine.rollback(self.app,r,confirmed=True)
        self.assertEqual(self.case.case.rule()['days'],7)

    def test_confirm_and_revoke(self):
        with self.assertRaises(ValueError):
            engine.execute(self.app,self.plan,self.backup)
        with self.assertRaises(ValueError):
            self.apply(replace(self.backup,target=6))
        planner.review(self.app,self.plan,False,confirmed=True)
        with self.assertRaises(ValueError):
            self.apply(self.backup)
        self.assertEqual(engine.history(self.app),())

    def test_no_unrelated_changes(self):
        self.assertFalse(engine.actions(replace(self.plan,approved=False)))
        self.assertFalse(engine.actions(replace(self.plan,holds=('offline',))))
        shorter = replace(self.backup,current=1)
        self.assertFalse(engine.actions(replace(self.plan,storage=(shorter,))))

    def test_stale_or_tampered_receipt(self):
        r = self.apply(self.backup)
        with self.assertRaises(ValueError):
            engine.rollback(self.app,replace(r,before=r.after),confirmed=True)
        jobs.change(self.app,jobs.records(self.app)[0],'Pause')
        with self.assertRaises(ValueError):
            engine.rollback(self.app,r,confirmed=True)
        self.assertEqual(engine.history(self.app),((r,False),))
        self.assertTrue(jobs.records(self.app)[0]['paused'])

    def test_cancel_before_commit(self):
        with patch.object(engine,'checkpoint',side_effect=[None,Cancelled()]):
            with self.assertRaises(Cancelled):
                self.apply(self.backup)
        self.assertEqual(jobs.records(self.app)[0]['hours'],168)
        self.assertFalse(engine.history(self.app))

    def test_peer_edit_during_review(self):
        scan = planner._scan
        def race(*args):
            plans = scan(*args)
            jobs.change(self.app,jobs.records(self.app)[0],'Pause')
            return plans
        with patch.object(planner,'_scan',race),self.assertRaises(ValueError):
            self.apply(self.drill)
        self.assertEqual(self.case.case.rule()['days'],7)
        self.assertFalse(engine.history(self.app))

    def test_process_exit_before_commit(self):
        script = """
import os,sys
from pathlib import Path
import recovery_execution as e
root = Path(sys.argv[1])
plan, = e.planner.scan(root)
def stop(cancel):
    os._exit(42)
write = e._write
def interrupt(*args):
    e.checkpoint = stop
    return write(*args)
e._write = interrupt
e.execute(root,plan,e.actions(plan)[0],confirmed=True)
"""
        result = subprocess.run([sys.executable,'-B','-c',script,str(self.app)],
                                cwd=Path(__file__).parent,timeout=40)
        self.assertEqual(result.returncode,42)
        self.assertFalse(engine.history(self.app))
        self.assertEqual(jobs.records(self.app)[0]['hours'],168)
        self.apply(self.backup)
        self.assertEqual(len(engine.history(self.app)),1)
