from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from duplicates import Cancelled
import recovery_optimization as e
import test_recovery_effectiveness as fixtures

p = e.policies


def fixture():
    policy = p.PRESETS[2]
    sources = ['C:/projects/'+name for name in ('one','two','three')]
    catalog = p.Catalog(p.PRESETS,{s:policy.name for s in sources})
    rules = [e.adaptive.Plan(kind,i,1,s,'D:/vault',current,target,0,'Increase',(),500,400)
             for i,s in enumerate(sources) for kind,current,target in [('Backup',24,6),('Drill',7,1)]]
    return catalog,rules


class Optimization(unittest.TestCase):
    def test_majority_and_preview(self):
        catalog,rules = fixture()
        g, = e.analyze(catalog,rules,()).groups
        self.assertEqual((g.backup.suggested,g.drill.suggested),(6,1))
        impact = e.simulate(g,6,1)
        self.assertEqual(impact.extra_backups,270)
        self.assertAlmostEqual(impact.extra_drills,90-90/7)
        self.assertEqual(len(impact.changes),6)
        self.assertFalse(impact.blocked)
        self.assertEqual(e.simulate(g,168,30).relaxed,('Backup','Drill'))
        with self.assertRaises(ValueError):
            e.simulate(g,0,7)

    def test_missing_blocked_and_faster(self):
        catalog,rules = fixture()
        rules[0] = replace(rules[0],state='Paused')
        rules[2] = replace(rules[2],current=1,state='Keep',target=1)
        rules[3] = replace(rules[3],free=5)
        g, = e.analyze(catalog,rules[:-1],()).groups
        self.assertEqual((g.backup.suggested,g.drill.suggested),(24,7))
        result = e.simulate(g,6,1)
        self.assertEqual(len(result.blocked),3)
        self.assertEqual(len(result.changes),2)
        self.assertEqual(result.extra_backups,90)

    def test_distinct_project_votes(self):
        catalog,rules = fixture()
        rules[3] = replace(rules[3],state='Keep',target=7)
        rules[5] = replace(rules[5],state='Keep',target=7)
        rules.extend(replace(rules[1],vault=str(i)) for i in range(10))
        g, = e.analyze(catalog,rules,()).groups
        self.assertEqual(g.drill.suggested,7)

    def test_recent_recurrence_and_revised_policy(self):
        case = fixtures.Effectiveness()
        self.addCleanup(case.doCleanups)
        case.correction()
        e.effectiveness.drift.check(case.app)
        jobs = e.adaptive.schedules
        jobs.retime(case.app,jobs.records(case.app)[0],168,False)
        e.effectiveness.drift.check(case.app)
        report = e.scan(case.app)
        self.assertEqual(report.groups[0].backup.recurring,1)
        self.assertIn('repeated',report.groups[0].backup.reason)
        changed = replace(report.groups[0].policy,minimum=10)
        revised = replace(report.catalog,policies=(changed,))
        g, = e.analyze(revised,(),e.effectiveness.scan(case.app)).groups
        self.assertEqual((g.backup.assessed,g.backup.excluded),(0,1))

    def test_copy_and_stale_catalog(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src = str(root/'a')
            p.save(root,p.load(root),sources=[src],assign='Experimental',approved=True)
            report = e.scan(root)
            g, = report.groups
            def save(name,ok=True):
                return e.save_copy(root,report,g,6,1,name,confirmed=ok)
            with self.assertRaises(ValueError):
                save('Studio',False)
            with self.assertRaises(ValueError):
                save('experimental')
            self.assertEqual(save('Studio'),replace(g.policy,hours=6,days=1,name='Studio'))
            self.assertEqual(p.load(root).assignments,report.catalog.assignments)
            with self.assertRaises(ValueError):
                save('Stale')
            self.assertFalse(p.schedules.records(root))

    def test_empty_cancel(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(e.scan(root).groups)
            cancel = Event()
            cancel.set()
            with self.assertRaises(Cancelled):
                e.scan(root,cancel=cancel)
            self.assertFalse(list(root.iterdir()))
