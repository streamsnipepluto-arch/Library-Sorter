"""Combined candidate gates using only isolated, disposable projects."""
from pathlib import Path
import os
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import development_audit as audit
import project_dashboard as dashboard
import project_registry as registry
import project_recovery_center as center
import recovery_policies as p
import recovery_readiness as readiness
import recovery_remediation as planning
import recovery_execution as execution
import recovery_effectiveness as evidence
import recovery_optimization as optimization
import migration_history
from duplicates import Cancelled


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.app = self.root/'settings'
        self.app.mkdir()

    def test_milestone_coverage(self):
        self.assertEqual(len(audit.MILESTONES),50)
        self.assertEqual(len(set(audit.MILESTONES)),50)
        for module in audit.MILESTONES:
            self.assertTrue(Path(__file__).with_name('test_'+module+'.py').is_file(),module)

    def test_missing_corrupt_cancel(self):
        self.assertTrue(all(r.status=='Unused' for r in audit.inspect(self.app)))
        self.assertFalse(list(self.app.iterdir()))
        path = self.app/p.DB
        path.write_bytes(b'broken')
        self.assertEqual([r.filename for r in audit.inspect(self.app) if r.status=='Review'],[p.DB])
        self.assertEqual(path.read_bytes(),b'broken')
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            audit.inspect(self.app,cancel=stop)

    def test_orphan_and_missing_table(self):
        registry.roots(self.app)
        with closing(sqlite3.connect(self.app/'project-registry.sqlite3')) as db,db:
            db.execute('PRAGMA foreign_keys=OFF')
            db.execute('INSERT INTO project_watch VALUES (5,60,1)')
        with closing(sqlite3.connect(self.app/p.DB)) as db,db:
            db.execute('CREATE TABLE other(id INTEGER)')
        issues = [r.detail for r in audit.inspect(self.app) if r.status=='Review']
        self.assertEqual(len(issues),2)
        self.assertIn('foreign key',issues[0])
        self.assertIn('Missing tables',issues[1])

    def test_discovery_to_recovery(self):
        workspace = self.root/'workspace'
        src = workspace/'Demo'
        dest,scratch = self.root/'archive',self.root/'scratch'
        for path in (src,dest,scratch):
            path.mkdir(parents=True)
        original = {'app.py':b'# disposable\r\n','requirements.txt':b'','asset.bin':b'\x00\xff'}
        for name,data in original.items():
            (src/name).write_bytes(data)
        entry, = dashboard.build(workspace,dashboard.Options(intelligence=True)).entries
        self.assertEqual(entry.project.path,src)
        self.assertIsNotNone(entry.profile)
        registry.register(self.app,workspace)
        registry.refresh(self.app)
        saved, = registry.records(self.app)
        self.assertEqual(workspace/saved['path'],src)
        with migration_history.database(self.app):
            pass
        index = p.schedules.enroll(self.app,p.backup.preview(src,dest),168,True)
        vault = dest/p.backup.VAULT
        snapshot, = center.scan(self.app,verify=True).items
        self.assertEqual((snapshot.project,snapshot.ref),(str(src),index))
        p.drills.enroll(self.app,readiness.assess(self.app,vault),str(src),scratch,7)
        self.assertTrue(p.drills.run(self.app,p.drills.rules(self.app)[0]).startswith('Passed'))
        self.assertFalse(list(scratch.iterdir()))
        p.save(self.app,p.load(self.app),sources=[str(src)],assign='Mission-critical',approved=True)
        plan, = planning.scan(self.app)
        approved = planning.review(self.app,plan,True,confirmed=True)
        action = next(a for a in execution.actions(approved) if a.kind=='Backup')
        receipt = execution.execute(self.app,approved,action,confirmed=True)
        self.assertEqual(evidence.scan(self.app)[0].state,'Pending')
        evidence.drift.check(self.app)
        self.assertEqual(optimization.scan(self.app).groups[0].backup.cleared,1)
        execution.rollback(self.app,receipt,confirmed=True)
        self.assertEqual(evidence.scan(self.app)[0].state,'Rolled back')
        self.assertEqual(p.schedules.records(self.app)[0]['hours'],168)
        reports = audit.inspect(self.app)
        self.assertTrue(all(r.status=='Checked' for r in reports),reports)
        src.rename(workspace/'offline')
        restored = p.backup.restore(index,scratch)
        self.assertEqual({f.name:f.read_bytes() for f in restored.iterdir()},original)
        self.assertFalse(src.exists())
