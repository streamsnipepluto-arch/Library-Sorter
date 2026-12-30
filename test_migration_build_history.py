from dataclasses import replace
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import migration_build_history as log
import test_migration_build_repair as fixtures


class BuildHistory(fixtures.Fixture,unittest.TestCase):
    trial = fixtures.BuildRepair.trial

    def setUp(self):
        super().setUp()
        self.folder = self.workspace/'reports'
        self.folder.mkdir()
        self.plan = self.trial('print("private-marker")')
        self.report = self.plan.review.report

    def track(self):
        log.history.record(self.folder,self.report,track=True)
        self.entry = log.history.dashboard(self.folder)[0]
        self.key = self.entry.key

    def run_trial(self,launch=True):
        return log.execute(self.folder,self.plan,approved=True,launch=launch)

    def rows(self):
        return log.timeline(self.folder,self.key)

    def test_opt_in(self):
        self.assertIsNone(log.tracked(self.folder,self.report))
        with self.assertRaises(ValueError):
            self.run_trial()
        self.assertFalse(list(self.folder.iterdir()))
        self.assertIsNone(log.execute(None,self.plan,approved=True).attempt)

    def test_history_and_forget(self):
        self.track()
        result = self.run_trial()
        copy = log.accept(self.folder,result,self.workspace,approved=True)
        row = self.rows()[0]
        self.assertEqual(row.status,'Kept')
        self.assertEqual(row.evidence['after']['steps'][1]['state'],'Passed')
        self.assertNotIn('private-marker',repr(row))
        self.assertNotIn('fixed.py',repr(row))
        self.assertEqual(log.verify_copy(row),'Contents match')
        (copy/'main.py').write_text('edited')
        self.assertEqual(log.verify_copy(row),'Contents changed')
        copy.rename(self.workspace/'moved')
        self.assertEqual(log.verify_copy(row),'Unavailable')
        log.history.forget(self.folder,self.key)
        self.assertFalse(self.rows())
        self.assertTrue((self.workspace/'moved').is_dir())

    def test_unfinished_restart_requires_review(self):
        self.track()
        log.begin(self.folder,self.plan,True)
        row = self.rows()[0]
        self.assertEqual(row.outcome,'Unfinished')
        with patch.object(log.repair.checks,'invoke') as run:
            review = log.restart(self.entry,row)
            self.assertEqual(review.entry,'main.py')
            with self.assertRaises(ValueError):
                log.restart(self.entry,replace(row,copy=self.key+1))
            (self.root/'main.py').write_text('old')
            with self.assertRaises(ValueError):
                log.restart(self.entry,row)
            run.assert_not_called()

    def test_failure_and_cancel(self):
        self.track()
        event = Event()
        event.set()
        with self.assertRaises(Cancelled):
            log.execute(self.folder,self.plan,cancel=event,approved=True)
        (self.root/'main.py').write_text('edited')
        with self.assertRaises(ValueError):
            self.run_trial()
        self.assertEqual([x.status for x in self.rows()],['Stopped','Cancelled'])
        self.assertFalse(log.suggestions(self.folder,self.key,log.signature(self.plan.before)))

    def test_rank_and_scope(self):
        self.track()
        self.run_trial()
        self.run_trial(False)
        signature = log.signature(self.plan.before)
        self.assertEqual(self.rows()[0].outcome,'Build checks passed')
        self.assertEqual(log.suggestions(self.folder,self.key,signature)[0][1],'All checks passed')
        self.assertFalse(log.suggestions(self.folder,self.key+1,signature))
        self.assertFalse(log.suggestions(self.folder,self.key,'other'))

    def test_publish_interruption(self):
        self.track()
        result = self.run_trial()
        with patch.object(log.repair.importer,'publish',side_effect=OSError):
            with self.assertRaises(OSError):
                log.accept(self.folder,result,self.workspace,approved=True)
        row = self.rows()[0]
        self.assertEqual(row.status,'Check publication')
        self.assertEqual(log.verify_copy(row),'Unavailable')

    def test_failed_trial_has_no_suggestion(self):
        self.track()
        self.file.write_text('if broken : :')
        bad = log.repair.prepare(self.plan.before,original=self.root/'main.py',replacement=self.file)
        result = log.execute(self.folder,bad,approved=True)
        self.assertFalse(result.passed)
        self.assertEqual(self.rows()[0].status,'Still failing')
        self.assertFalse(log.suggestions(self.folder,self.key,self.rows()[0].signature))

    def test_no_approval_no_record(self):
        self.track()
        with self.assertRaises(ValueError):
            log.execute(self.folder,self.plan)
        self.assertFalse(self.rows())

    def test_reconcile_interruption_after_publish(self):
        self.track()
        result = self.run_trial()
        publish = log.repair.importer.publish
        def crash(stage,target):
            publish(stage,target)
            raise OSError('lost final acknowledgement')
        with patch.object(log.repair.importer,'publish',crash),self.assertRaises(OSError):
            log.accept(self.folder,result,self.workspace,approved=True)
        row = self.rows()[0]
        self.assertEqual(row.status,'Check publication')
        self.assertEqual(log.reconcile(self.folder,row),'Contents match')
        self.assertEqual(self.rows()[0].status,'Kept')
