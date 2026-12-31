from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from duplicates import Cancelled
import recovery_analytics as a

DAY = 86400
NOW = 1750000000


def series(n=6):
    return [a.Run(NOW-i*DAY,'Passed',a.LATEST,75,10.,'Live source excluded',0)
            for i in reversed(range(n))]


def analyze(runs,**changes):
    rule = dict(id=1,source='C:/src/app',vault='D:/save',paused=0,days=1)
    rule.update(changes)
    return a.analyze(rule,runs,NOW)


class Analytics(unittest.TestCase):
    def test_sparse_stale_and_clock(self):
        for rows in ([],series(4),series(1)*8,series()[:-3]*2,
                     [replace(r,started=r.started-3*DAY) for r in series()],
                     series()+[replace(series(1)[0],started=NOW+1)]):
            item = analyze(rows)
            self.assertIsNone(item.forecast)
            self.assertTrue(item.withheld)
        self.assertIsNone(analyze(series(),paused=1).forecast)

    def test_estimate_and_fallback(self):
        runs = series()
        self.assertEqual(analyze(runs).forecast,7/8)
        runs[-2] = replace(runs[-2],coverage='Older fallback',status='Passed · review')
        item = analyze(runs)
        self.assertEqual(item.ratio,'5/6')
        self.assertEqual(item.forecast,6/8)
        self.assertIn('Fewer latest-copy passes',item.signals)
        runs[-1] = replace(runs[-1],coverage='Older fallback')
        self.assertIsNone(analyze(runs).forecast)

    def test_cancel_does_not_clear_failure(self):
        rows = series()
        rows[-1] = replace(rows[-1],status='Failed')
        for state in a.EXCLUDED:
            item = analyze(rows+[replace(rows[-1],status=state)])
            self.assertEqual(item.priority,'Act now')
            self.assertEqual(item.ratio,'5/6')
            self.assertIsNone(item.forecast)

    def test_recurring_and_unknown(self):
        rows = series()
        for i in (-4,-2):
            rows[i] = replace(rows[i],status='Check scratch folder',score=None)
        item = analyze(rows)
        self.assertEqual(item.priority,'Review')
        self.assertIn('2 failures in last 5 results',item.signals)
        self.assertEqual(item.ratio,'4/6')
        rows[-1] = replace(rows[-1],status='New format')
        self.assertIsNone(analyze(rows).forecast)

    def test_median_and_score_trends(self):
        rows = series()
        rows[-1] = replace(rows[-1],elapsed=100.,score=30)
        self.assertEqual(analyze(rows).priority,'Stable')
        rows[-2] = replace(rows[-2],elapsed=16.,score=70)
        item = analyze(rows)
        self.assertEqual(item.duration,(10.,16.))
        self.assertEqual(item.scores,(75,70))
        self.assertIn('Longer drills',item.signals)
        self.assertEqual(item.priority,'Review')
        rows[-1] = replace(rows[-1],status='Failed')
        self.assertFalse(analyze(rows).duration)

    def test_review_and_missing_copy(self):
        for status in ('Review metadata','No verified copy','Vault check failed'):
            rows = series()
            rows[-1] = replace(rows[-1],status=status)
            self.assertEqual(analyze(rows).ratio,'5/6')
            self.assertIsNone(analyze(rows).forecast)
        rows = series()
        rows[-1] = replace(rows[-1],status='Passed · review',finding='External inputs')
        self.assertEqual(analyze(rows).priority,'Review')
        self.assertEqual(analyze(rows).ratio,'6/6')

    def test_readonly_bounded_and_separate(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            self.assertFalse(a.scan(root))
            self.assertFalse(list(root.iterdir()))
            with a.drills.database(root) as db:
                for key in (1,2):
                    db.execute('INSERT INTO drills(id,source,vault,days,paused) VALUES(?,?,?,?,0)',
                               (key,'C:/src/app',f'D:/vault{key}',1))
                for r in series(15):
                    db.execute('INSERT INTO trials(drill,started,status,coverage,score,elapsed) VALUES(1,?,?,?,?,?)',
                               (r.started,r.status,r.coverage,r.score,r.elapsed))
            path = root/a.drills.DB
            before = path.read_bytes()
            empty,healthy = a.scan(root,now=NOW)
            self.assertEqual((empty.key,healthy.key),(2,1))
            self.assertEqual(healthy.ratio,'12/12')
            self.assertFalse(empty.attempts)
            self.assertEqual(before,path.read_bytes())
            stop = Event()
            stop.set()
            with self.assertRaises(Cancelled):
                a.scan(root,cancel=stop)

    def test_recent_sample_after_long_gap(self):
        old = [replace(r,started=r.started-40*DAY,status='Failed') for r in series()]
        self.assertIsNone(analyze(old+series(1)).forecast)
        item = analyze(old+series(5))
        self.assertEqual(item.forecast,6/7)
        self.assertEqual(item.ratio,'5/11')
