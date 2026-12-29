from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, call

import scan_schedule as s


class Scheduling(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.now = datetime(2026,12,28,12)
        self.plan = s.Plan(day=0,minute=721).advance(self.now)
        self.late = self.now+timedelta(days=30)
        drives = patch.object(s.volumes,'online',return_value={'a':self.root})
        self.online = drives.start()
        self.addCleanup(drives.stop)

    def test_off_by_default_invalid_settings_fail_closed(self):
        self.assertFalse(s.load(self.root).enabled)
        for data in ('{}','not json','{"enabled":true,"action":"move"}'):
            (self.root/s.FILE).write_text(data)
            with self.assertRaises(ValueError): s.load(self.root)
        with self.assertRaises(ValueError): s.Plan(day=-1)
        with self.assertRaises(ValueError): s.Plan(compare='yes')

    def test_daily_weekly_and_missed_runs(self):
        self.assertEqual(self.plan.due,'2026-12-28 12:01')
        self.assertEqual(s.Plan(day=7,minute=720).advance(self.now).due,'2026-12-29 12:00')
        s.save(self.root,self.plan)
        self.assertIsNone(s.claim(self.root,self.plan,self.now))
        run = s.claim(self.root,self.plan,self.late)
        self.assertEqual(run.due,'2027-02-01 12:01')
        self.assertIsNone(s.claim(self.root,self.plan,self.late))
        self.assertIsNone(s.claim(self.root,s.load(self.root),self.late))
        s.complete(self.root,run,'Finished',self.late+timedelta(days=8))
        self.assertEqual(s.load(self.root).due,'2027-02-08 12:01')

    def test_busy_offline_idle_and_saved_scan(self):
        plan = s.replace(self.plan,idle=True)
        s.save(self.root,plan)
        with patch.object(s,'idle_enough',return_value=False):
            self.assertIsNone(s.claim(self.root,plan,self.late))
        with patch.object(s,'idle_enough',return_value=True):
            with s.transfer_recovery.exclusive(self.root):
                self.assertIsNone(s.claim(self.root,plan,self.late))
            self.online.return_value={}
            self.assertIsNone(s.claim(self.root,plan,self.late))
            self.online.return_value={'a':self.root}
            s.scan_jobs.write(self.root,{})
            self.assertIsNone(s.claim(self.root,plan,self.late))
            self.assertEqual(s.load(self.root),plan)

    def test_disabling_preserved_on_finish(self):
        s.save(self.root,self.plan)
        run = s.claim(self.root,self.plan,self.late)
        s.save(self.root,s.Plan())
        s.complete(self.root,run,'Finished',self.late)
        self.assertFalse(s.load(self.root).enabled)

    def test_compare_only_after_successful_inventory(self):
        plan=s.replace(self.plan,compare=True)
        with patch.object(s.scan_jobs,'run',return_value=[]) as run:
            s.execute(self.root,None,str,None,plan)
            self.assertEqual(run.call_args_list,[call(self.root,None,str,None,'index'),
                call(self.root,None,str,None,'compare',('File',10<<20,False))])
            run.reset_mock()
            run.return_value=['skipped']
            s.execute(self.root,None,str,None,plan)
            self.assertEqual(run.call_count,1)
