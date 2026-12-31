from dataclasses import replace
from threading import Event
import unittest

from duplicates import Cancelled
import migration_knowledge as knowledge
import test_migration_build_history as fixtures
from test_migration_multi import Fixture


class Knowledge(Fixture,unittest.TestCase):
    trial = fixtures.BuildHistory.trial
    track = fixtures.BuildHistory.track
    run_trial = fixtures.BuildHistory.run_trial

    def setUp(self):
        super().setUp()
        self.folder = self.workspace/'reports'
        self.folder.mkdir()
        self.plan = self.trial('print("private-marker")')
        self.report = self.plan.review.report
        self.track()

    def other(self,**changes):
        report = replace(self.report,digest='a'*64,root=self.workspace/'other')
        review = replace(self.plan.before.review,report=report,**changes)
        return replace(self.plan.before,review=review)

    def test_other_archive_only(self):
        self.run_trial()
        self.run_trial()
        self.assertFalse(knowledge.catalog(self.folder,self.plan.before).rows)
        other = self.other()
        row, = knowledge.catalog(self.folder,other).rows
        self.assertEqual(row.counts[knowledge.FULL],2)
        self.assertEqual(len(row.launched),1)
        self.assertNotIn('private-marker',repr(row))
        self.assertNotIn('main.py',repr(row))
        for report in (replace(other.report,digest=self.report.digest),replace(other.report,root=self.root)):
            self.assertFalse(knowledge.catalog(self.folder,replace(other,review=replace(other.review,report=report))).rows)

    def test_different_context(self):
        self.run_trial()
        row, = knowledge.catalog(self.folder,self.other(tool_hash='b'*64)).rows
        self.assertEqual(row.context,'Different executable')
        row, = knowledge.catalog(self.folder,self.other(fingerprint='c'*64)).rows
        self.assertEqual(row.context,'Different package setup')
        current = self.other()
        for change in (dict(stage='Launch'),dict(signal='Something else'),dict(category='unknown')):
            result = replace(current,repair=replace(current.repair,**change))
            self.assertFalse(knowledge.catalog(self.folder,result).rows)

    def test_observations_and_forget(self):
        self.assertTrue(knowledge.remember(self.folder,self.plan.before))
        knowledge.remember(self.folder,self.plan.before)
        row, = knowledge.catalog(self.folder).rows
        self.assertEqual(row.verdict,'Observed only')
        self.run_trial(False)
        row, = knowledge.catalog(self.folder).rows
        self.assertEqual(row.verdict,'Build only')
        self.assertFalse(row.launched)
        knowledge.history.history.forget(self.folder,self.key)
        self.assertFalse(knowledge.catalog(self.folder).rows)

    def test_sdk_failure_without_trial(self):
        review = replace(self.plan.before.review,kind='NuGet')
        diagnosis = replace(self.plan.before.repair,stage='Build',category='sdk',signal='NETSDK1045')
        result = replace(self.plan.before,review=review,repair=diagnosis)
        knowledge.remember(self.folder,result)
        row, = knowledge.catalog(self.folder).rows
        self.assertEqual(row.issue.signal,'NETSDK1045')
        self.assertFalse(row.counts)

    def test_conflicting_evidence(self):
        self.run_trial()
        self.file.write_text('raise SystemExit(3)')
        self.plan = knowledge.history.repair.prepare(self.plan.before,original=self.root/'main.py',replacement=self.file)
        self.run_trial()
        row, = knowledge.catalog(self.folder).rows
        self.assertEqual(row.verdict,'Mixed results')
        self.assertEqual(row.counts['Later failure'],1)

    def test_unfinished_and_malformed(self):
        self.run_trial(False)
        knowledge.history.begin(self.folder,self.plan,True)
        with knowledge.history.history.database(self.folder) as db:
            db.execute("UPDATE build_trials SET outcome='All checks passed' WHERE finished IS NOT NULL")
        result = knowledge.catalog(self.folder)
        self.assertFalse(result.rows)
        self.assertEqual(result.skipped,1)
        with knowledge.history.history.database(self.folder) as db:
            db.execute("UPDATE build_trials SET evidence='malformed'")
        self.assertEqual(knowledge.catalog(self.folder).skipped,1)

    def test_opt_out_and_cancel(self):
        folder = self.workspace/'empty'
        folder.mkdir()
        self.assertFalse(knowledge.remember(folder,self.plan.before))
        self.assertFalse(knowledge.catalog(folder).rows)
        self.assertFalse(list(folder.iterdir()))
        self.run_trial()
        stop = Event()
        stop.set()
        with self.assertRaises(Cancelled):
            knowledge.catalog(self.folder,cancel=stop)

    def test_distinct_zip_trials(self):
        self.run_trial()
        another = Knowledge('test_opt_out_and_cancel')
        self.addCleanup(another.doCleanups)
        Fixture.setUp(another)
        another.folder = self.folder
        another.plan = another.trial('pass',source='if other : :')
        another.report = another.plan.review.report
        self.assertNotEqual(another.report.digest,self.report.digest)
        another.track()
        another.run_trial()
        self.assertEqual(len(knowledge.catalog(self.folder).rows[0].archives),2)
        row, = knowledge.catalog(self.folder,self.plan.before).rows
        self.assertEqual(row.archives,{another.report.digest})
