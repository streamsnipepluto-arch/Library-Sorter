from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
import unittest

import adaptive_recovery as adaptive
import backup_retention as retention
from duplicates import Cancelled
import recovery_policies as policies
import test_backup_retention as fixtures
import test_recovery_drills as drills


class Policies(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Path(tmp.name).resolve()
        self.paths = [str(self.app/k/'web') for k in ('one','two')]
        self.custom = policies.Policy('Studio',6,7,8,45,60)

    def save(self,**kw):
        policies.save(self.app,policies.load(self.app),approved=True,**kw)

    def test_no_implicit_changes(self):
        self.assertFalse(policies.scan(self.app).projects)
        cat = policies.load(self.app)
        self.assertEqual(len(cat.policies),5)
        with self.assertRaises(ValueError):
            policies.save(self.app,cat,profile=self.custom)
        self.assertFalse(list(self.app.iterdir()))
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            policies.scan(self.app,cancel=stop)

    def test_assignment_and_shared_edits(self):
        self.save(profile=self.custom)
        self.save(sources=self.paths,assign=self.custom.name)
        report = policies.scan(self.app)
        self.assertEqual(len(report.projects),2)
        self.assertTrue(all('No recovery drill' in p.issues for p in report.projects))
        self.assertFalse(policies.schedules.records(self.app))
        self.assertFalse(policies.drills.rules(self.app))
        self.save(profile=replace(self.custom,minimum=70))
        self.assertTrue(all(p.policy.minimum==70 for p in policies.scan(self.app).projects))
        with self.assertRaises(ValueError):
            self.save(remove=self.custom.name)
        self.save(sources=self.paths[:1])
        self.assertIsNone(policies.load(self.app).get(self.paths[0]))
        self.assertTrue(policies.load(self.app).get(self.paths[1]))
        self.save(sources=self.paths)
        self.save(remove=self.custom.name)
        self.assertEqual(policies.load(self.app).policies,policies.PRESETS)

    def test_stale_batch_and_invalid_input(self):
        old = policies.load(self.app)
        self.save(profile=self.custom)
        with self.assertRaises(ValueError):
            policies.save(self.app,old,approved=True,sources=self.paths,assign='Studio')
        with self.assertRaises(ValueError):
            self.save(sources=[*self.paths,'../relative'],assign='Studio')
        self.assertFalse(policies.load(self.app).assignments)
        for kw in [dict(hours=3),dict(days=2),dict(minimum=76),dict(age=-1),dict(newest=0)]:
            with self.assertRaises(ValueError):
                replace(self.custom,**kw)
        for name in ('studio','Experimental'):
            with self.assertRaises(ValueError):
                self.save(profile=replace(self.custom,name=name))
        with self.assertRaises(ValueError):
            self.save(remove='Dormant')

    def fixture(self,kind):
        f = kind()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.app = f.app
        return f

    def test_stronger_floor_invalidates_cleanup(self):
        f = self.fixture(fixtures.RetentionTests)
        plan = f.plan(days=0)
        self.assertTrue(plan.pending)
        self.save(sources=[str(f.src)],assign='Long-term archive')
        with self.assertRaises(ValueError):
            f.apply(plan)
        self.assertFalse(f.plan(days=0).pending)
        self.assertEqual(f.plan(newest=50,days=60,duplicates=True).policy,retention.Policy(50,365,True))
        self.assertTrue(f.old.exists())

    def test_retention_corrupt_catalog_fails_closed(self):
        f = self.fixture(fixtures.RetentionTests)
        (self.app/policies.DB).write_bytes(b'invalid')
        with self.assertRaises(policies.sqlite3.Error):
            f.plan()

    def test_adaptive_approval_and_threshold(self):
        f = self.fixture(drills.Drills)
        d = policies.drills
        jobs = policies.schedules
        jobs.enroll(self.app,policies.backup.preview(f.f.src,f.f.dest),168,False)
        d.run(self.app,f.rule())
        src = [str(f.f.src)]
        self.save(sources=src,assign='Mission-critical')
        row, = policies.scan(self.app).projects
        self.assertIn('Backup interval too long',row.issues)
        self.assertIn('Drill interval too long',row.issues)
        self.assertIn('Readiness 60/75 below 75/75',row.issues)
        pending = {r.kind:r for r in adaptive.scan(self.app)}
        self.assertEqual(pending['Backup'].target,1)
        self.assertEqual(pending['Drill'].target,1)
        self.assertEqual(f.rule()['days'],7)
        self.assertEqual(jobs.records(self.app)[0]['hours'],168)
        self.save(sources=src,assign='Dormant')
        with self.assertRaises(ValueError):
            adaptive.apply(self.app,pending['Backup'],approved=True)

    def test_freshness_and_warning(self):
        p = self.custom
        run = policies.analytics.Run(100,'Passed','Latest verified',60,10,None,0)
        self.assertFalse(policies.readiness(run,p,200))
        self.assertTrue(policies.readiness(run,p,100+8*86400))
        self.assertTrue(policies.readiness(replace(run,status='Passed · review'),p,200))
        self.assertTrue(policies.readiness(replace(run,coverage='Older fallback'),p,200))

    def test_profile_limits_slowdown(self):
        now = int(time.time())
        runs = tuple(policies.analytics.Run(now-i*86400,'Passed','Latest verified',75,10,None,0)
                     for i in reversed(range(9)))
        outlook = policies.analytics.analyze(dict(source='app',id=1,vault='safe',days=1,paused=0),runs,now)
        args = ('Drill',1,adaptive.Activity(quiet=True),outlook,False)
        self.assertEqual(adaptive.recommend(*args)[0],7)
        self.assertEqual(adaptive.recommend(*args,policies.PRESETS[0],now)[0],1)
