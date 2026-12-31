from dataclasses import replace
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import migration_import as importer
import migration_prevention as engine
import migration_readiness as checks
import test_migration_knowledge as fixtures


class Prevention(fixtures.Fixture,unittest.TestCase):
    def test_preview_and_scope(self):
        report = self.project({'requirements.txt':'Demo_name==1.0\ndemo-name==2.0',
                               '.python-version':'99.1.0','src/app.py':'pass',
                               'web/package.json':'{"dependencies":{"demo":"^2.0.0"}}',
                               'web/package-lock.json':'{"lockfileVersion":3,"packages":{"node_modules/demo":{"version":"1.0.0"}}}'})
        with patch('subprocess.Popen',side_effect=AssertionError):
            plan = importer.preview(self.zip,self.workspace,'third',directory=self.workspace)
            rows = plan.forecast.rows
            self.assertTrue(any(r.scope=='web' and r.title=='npm version drift' for r in rows))
            self.assertFalse(plan.target.exists())
            review = checks.preview(checks.setup.Plan(report,()),'src/app.py',directory=self.workspace)
        self.assertEqual({r.title for r in review.forecast.rows if r.level=='Conflict'},
                         {'Conflicting Python pins','Python runtime'})
        self.assertIn('No prepared dependencies',{r.title for r in review.forecast.rows})
        self.assertFalse(any(r.scope=='web' for r in review.forecast.rows))
        with self.assertRaises(ValueError):
            checks.verify(review)

    def test_evidence(self):
        inv = engine.Inventory()
        for name,value in [('requirements.txt','demo==1.0.0\ndemo==1\ndemo==2;os_name=="nt"'),
                           ('package.json','{"scripts":{"postinstall":"private-marker"},"dependencies":{"demo":"~1.1.0"}}'),
                           ('package-lock.json','{"lockfileVersion":2,"packages":{"node_modules/demo":{"version":"1.1.1"}}}'),
                           ('yarn.lock',''),('app/Cargo.toml',''),('lib/a.csproj','<Project />')]:
            inv.inspect(name,False,len(value),value.encode)
        report = engine.assess(inv,'x',self.root)
        self.assertEqual([r.title for r in report.rows if r.level=='Conflict'],['Node.js manager'])
        self.assertNotIn('private-marker',repr(report))
        self.assertTrue({'app','lib'}<={r.scope for r in report.rows})
        self.assertIsNone(engine.npm_check(inv,'.'))
        check = engine.setup.compatibility.Check('Node.js','>=20','18','Blocked','Change runtime.')
        self.assertEqual(report.destination([check]).rows[1].scope,'This PC')

    def test_partial_and_cancel(self):
        inv = engine.Inventory()
        inv.inspect('package.json',False,2,lambda:b'{}')
        inv.inspect('package-lock.json',False,999999,None)
        self.assertEqual(engine.npm_check(inv,'.')[0],'Review')
        (self.workspace/'migration-history.sqlite3').write_bytes(b'broken')
        self.assertIn('unavailable',engine.assess(inv,'x',self.root,self.workspace).history)
        cancel = Event()
        cancel.set()
        with self.assertRaises(Cancelled):
            engine.assess(inv,'x',self.root,self.workspace,cancel)

    def test_recurrence(self):
        inv = engine.Inventory()
        inv.inspect('main.py',False,0,None)
        for i in range(2):
            f = fixtures.Knowledge('test_other_archive_only')
            self.addCleanup(f.doCleanups)
            fixtures.Fixture.setUp(f)
            f.folder = self.workspace
            f.plan = f.trial('pass',source='if bad%d : :'%i)
            f.report = f.plan.review.report
            f.track()
            f.run_trial()
            if not i:
                f.run_trial()
                self.assertFalse(engine.assess(inv,'x',self.root,self.workspace).rows)
        def forecast(digest='x',root=self.root,**changes):
            review = replace(f.plan.review,**changes)
            return engine.assess(inv,digest,root,self.workspace,review=review).rows
        item, = forecast()
        self.assertEqual(item.level,'History')
        self.assertIn('2 distinct other ZIPs',item.evidence)
        self.assertFalse(forecast(f.report.digest))
        self.assertFalse(forecast(root=f.report.root))
        self.assertFalse(forecast(tool_hash='a'*64))
        self.assertFalse(forecast(fingerprint='a'*64))
        self.assertFalse(forecast(kind='Node'))
