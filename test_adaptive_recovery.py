from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

import adaptive_recovery as engine
from duplicates import Cancelled
import project_registry as registry
import test_recovery_drills as fixtures

d = engine.drills
jobs = engine.schedules


class Scheduling(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.Drills()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.f = self.case.f
        self.app = self.f.app

    def proposals(self):
        return {p.kind:p for p in engine.scan(self.app)}

    def activity(self,count=1):
        registry.register(self.app,self.f.src)
        registry.refresh(self.app)
        for i in range(count):
            (self.f.src/'code.py').write_text('x'*(i+1))
            registry.refresh(self.app)

    def backup(self):
        jobs.enroll(self.app,engine.backup.preview(self.f.src,self.f.dest),168,True)

    def test_empty_and_cancel(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertFalse(engine.scan(root))
            self.assertFalse(list(root.iterdir()))
        event = Event()
        event.set()
        with self.assertRaises(Cancelled):
            engine.scan(self.app,cancel=event)

    def test_independent_approval_and_deadlines(self):
        self.activity(3)
        self.backup()
        rows = self.proposals()
        self.assertEqual((rows['Drill'].target,rows['Backup'].target),(1,6))
        first = self.case.rule()
        with self.assertRaises(ValueError):
            engine.apply(self.app,rows['Drill'])
        with self.assertRaises(ValueError):
            engine.apply(self.app,replace(rows['Drill'],target=3),approved=True)
        engine.apply(self.app,rows['Drill'],approved=True)
        self.assertEqual(self.case.rule()['days'],1)
        self.assertEqual(self.case.rule()['due'],first['due'])
        self.assertEqual(jobs.records(self.app)[0]['hours'],168)
        engine.apply(self.app,rows['Backup'],approved=True)
        updated, = jobs.records(self.app)
        self.assertEqual(updated['hours'],6)
        self.assertTrue(updated['idle'])
        self.assertLessEqual(updated['due'],time.time()+21600)
        with self.assertRaises(ValueError):
            engine.apply(self.app,rows['Backup'],approved=True)

    def test_paused_or_changed(self):
        self.activity(3)
        self.backup()
        rows = self.proposals()
        d.change(self.app,self.case.rule(),'Pause')
        jobs.change(self.app,jobs.records(self.app)[0],'Pause')
        for item in rows.values():
            with self.assertRaises(ValueError):
                engine.apply(self.app,item,approved=True)
        self.assertEqual([r.state for r in engine.scan(self.app)],['Paused','Paused'])

    def test_workload_and_recheck(self):
        self.activity(3)
        self.backup()
        plan = self.proposals()['Backup']
        with patch.object(engine.performance,'load',return_value='Editing'):
            updated = self.proposals()
            self.assertEqual(updated['Backup'].target,24)
            self.assertEqual(updated['Drill'].target,7)
            with self.assertRaises(ValueError):
                engine.apply(self.app,plan,approved=True)

    def test_storage_and_scratch(self):
        self.activity(3)
        plan = self.proposals()['Drill']
        with patch.object(engine.shutil,'disk_usage',return_value=SimpleNamespace(free=1)):
            self.assertEqual(self.proposals()['Drill'].state,'Hold')
            with self.assertRaises(ValueError):
                engine.apply(self.app,plan,approved=True)
        self.f.sentinel.write_text('untouched')
        self.assertEqual(self.proposals()['Drill'].state,'Hold')
        self.f.clean()
        self.f.vault.rename(self.f.dest/'old')
        self.assertEqual(self.proposals()['Drill'].state,'Hold')

    def test_healthy_history_requires_quiet_registry_and_spacing(self):
        self.activity(0)
        now = int(time.time())
        with d.database(self.app) as db:
            db.execute('UPDATE drills SET days=1')
            for i in reversed(range(8)):
                db.execute("""INSERT INTO trials(drill,started,status,coverage,score,elapsed)
                    VALUES(1,?,'Passed','Latest verified',75,12)""",(now-i*engine.DAY,))
        self.assertEqual(self.proposals()['Drill'].state,'Keep')
        with registry.database(self.app) as db:
            old = (now-35*engine.DAY)*10**9
            db.execute('UPDATE projects SET first_seen=?',(old,))
            db.execute('UPDATE events SET stamp=?',(old,))
        plan = self.proposals()['Drill']
        self.assertEqual((plan.state,plan.target),('Reduce',7))
        engine.apply(self.app,plan,approved=True)
        self.assertEqual(self.proposals()['Drill'].state,'Keep')
        self.assertEqual(len(d.history(self.app,self.case.rule())),8)

    def test_failure_and_heavy_drills(self):
        with d.database(self.app) as db:
            db.execute("INSERT INTO trials(drill,started,status) VALUES(1,?,'Failed')",(int(time.time()),))
        self.assertEqual(self.proposals()['Drill'].target,1)
        runs = tuple(engine.analytics.Run(10,'Passed','Latest verified',75,700,None,0) for _ in range(3))
        outlook = SimpleNamespace(attempts=runs,signals=(),priority='Review')
        target,_ = engine.recommend('Drill',30,engine.Activity(),outlook,False)
        self.assertEqual(target,7)

    def test_stale_approval_during_commit(self):
        self.activity(3)
        plan = self.proposals()['Drill']
        with patch.object(engine,'scan',return_value=(plan,)):
            d.change(self.app,self.case.rule(),'Pause')
            with self.assertRaises(ValueError):
                engine.apply(self.app,plan,approved=True)
        self.assertTrue(self.case.rule()['paused'])

    def test_shared_vault_quick_scan_and_corrupt_index(self):
        self.activity(3)
        self.backup()
        with patch.object(engine.backup_dashboard,'scan',wraps=engine.backup_dashboard.scan) as check:
            self.assertTrue(all(p.actionable for p in engine.scan(self.app)))
            check.assert_called_once()
        (self.f.vault/'snapshots'/'bad.json').write_text('{}')
        self.assertTrue(all(p.state=='Hold' for p in engine.scan(self.app)))
