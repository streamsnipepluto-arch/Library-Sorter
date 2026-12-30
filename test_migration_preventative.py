import json
from dataclasses import replace
import unittest
from unittest.mock import patch

from migration_prevention import Finding, Forecast
import migration_preventative as planner
import migration_import as importer
import migration_readiness as checks
from destination_compatibility import Check
from test_migration_multi import Fixture


class Plans(Fixture,unittest.TestCase):
    def test_scoped_order(self):
        def item(rule,scope='web',tool='Node',level='Conflict'):
            return Finding(level,scope,rule,'evidence','review',rule,tool)
        rows = (item('packages'),item('manager'),item('lock'),item('pins','api','Python'),
                item('manager','client'),item('lock'),item('inspection','ZIP','','Review'))
        plan = planner.build(Forecast(rows,''))
        self.assertEqual(plan.steps,planner.build(Forecast(rows[::-1],'')).steps)
        steps = plan.steps
        self.assertEqual(len(steps),9)
        for step in steps:
            self.assertTrue(all(n<step.number for n in step.after))
        deps = next(s for s in steps if s.rule=='packages')
        self.assertEqual([(steps[n-1].rule,steps[n-1].scope) for n in deps.after],
                         [('inspection','ZIP'),('manager','web'),('lock','web')])
        self.assertEqual(steps[-1].after,(steps[-2].number,))

    def test_history_never_requires_a_change(self):
        f = Finding('History','Node / Launch','Module','2 ZIPs','review','pins','Node')
        steps = planner.build(Forecast((f,),'')).steps
        self.assertEqual(steps[0].priority,'Optional')
        self.assertEqual(steps[0].rule,'history')
        self.assertFalse(any(1 in s.after for s in steps))
        self.assertEqual([s.rule for s in planner.build(Forecast((),'')).steps],
                         ['destination','validate','trial'])

    def test_import_check_refresh(self):
        self.project({'web/package.json':'{"dependencies":{"demo":"^2.0.0"}}',
                      'web/package-lock.json':'{"lockfileVersion":3,"packages":{"node_modules/demo":{"version":"1.0.0"}}}'})
        with patch('subprocess.Popen',side_effect=AssertionError):
            plan = importer.preview(self.zip,self.workspace,'third',directory=self.workspace)
            check = Check('Node.js','>=20','18','Blocked','Choose Node.')
            forecast = plan.forecast.destination([check])
            first = planner.build(forecast)
            self.assertEqual(first.forecast.digest,plan.digest)
            self.assertTrue(any(s.rule=='lock' and s.scope=='web' for s in first.steps))
            self.assertTrue(any(s.rule=='runtime' and s.tool=='Node' for s in first.steps))
            second = planner.build(forecast.destination([replace(check,state='Matched')]))
            self.assertFalse(any(s.rule in ('destination','runtime') for s in second.steps))
            self.assertFalse(plan.target.exists())

    def test_private_snapshot(self):
        report = self.project({'requirements.txt':'demo==1\ndemo==2\n# private-marker'})
        review = checks.preview(checks.setup.Plan(report,()),'index.py',directory=self.workspace)
        plan = planner.build(review.forecast)
        steps = {s.rule:s for s in plan.steps}
        self.assertIn(steps['pins'].number,steps['packages'].after)
        self.assertNotIn('destination',steps)
        for folder in (self.root,self.root/'assets',self.workspace/planner.backup.VAULT):
            folder.mkdir(exist_ok=True)
            with self.assertRaises(ValueError):
                planner.save(plan,folder)
        path = planner.save(plan,self.workspace)
        text = path.read_text()
        data = json.loads(text)
        self.assertEqual(data['executable_sha256'],review.tool_hash)
        self.assertEqual(data['entry'],'index.py')
        self.assertNotIn('private-marker',text)
        self.assertNotIn(self.workspace.name,text)
        self.assertFalse(data['changes_applied'] or data['build_tested'])
        self.assertNotEqual(path,planner.save(plan,self.workspace))
