from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import recovery_drills as d
import test_recovery_readiness as fixtures


class Drills(unittest.TestCase):
    def setUp(self):
        f = self.f = fixtures.RecoveryTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.app = f.app
        f.sentinel.unlink()
        self.enroll()

    def enroll(self):
        d.enroll(self.app,self.f.review(),str(self.f.src),self.f.scratch,7)

    def rule(self):
        return d.rules(self.app)[0]

    def test_success_and_repeat(self):
        first = self.rule()
        with self.assertRaises(ValueError):
            self.enroll()
        with patch.object(d.time,'time',return_value=first['due']+999999):
            self.assertTrue(d.run(self.app,first).startswith('Passed'))
            self.assertEqual(self.rule()['due'],first['due']+999999+7*86400)
        self.assertEqual(list(self.f.scratch.iterdir()),[])
        self.assertEqual(self.rule()['score'],60)
        with self.assertRaises(Cancelled):
            d.run(self.app,first)
        with self.assertRaises(Cancelled):
            d.run(self.app,self.rule())
        receipt, = d.history(self.app,first)
        self.assertGreaterEqual(receipt['elapsed'],0)
        self.assertEqual(receipt['snapshot'],self.f.first.name)
        self.assertNotIn('private fixture',repr(dict(receipt)))

    def test_damage_and_fallback_regression(self):
        d.run(self.app,self.rule())
        f = self.f
        (f.src/'code.py').write_text('new revision')
        latest = f.save()
        digest = next(x.digest for x in d.backup.read_index(latest)[2] if x.name=='code.py')
        d.backup.object_path(f.vault,digest).unlink()
        d.change(self.app,self.rule(),'Queue now')
        self.assertIn('declined',d.run(self.app,self.rule()))
        receipt = d.history(self.app,self.rule())[0]
        self.assertEqual(receipt['coverage'],'Older fallback')
        self.assertEqual(receipt['snapshot'],f.first.name)
        f.first.unlink()
        d.change(self.app,self.rule(),'Queue now')
        self.assertIn('No verified copy',d.run(self.app,self.rule()))
        self.assertEqual(self.rule()['score'],0)

    def test_identity_and_leftovers(self):
        f = self.f
        for path in (f.vault,f.scratch):
            moved = path.rename(path.with_name('moved'))
            path.mkdir()
            with self.assertRaises(ValueError):
                d.run(self.app,self.rule())
            self.assertTrue(self.rule()['paused'])
            path.rmdir()
            moved.rename(path)
            d.change(self.app,self.rule(),'Resume')
        f.sentinel.write_text('untouched')
        with self.assertRaises(ValueError):
            d.run(self.app,self.rule())
        f.clean()

    def test_interrupted_claim(self):
        rule = self.rule()
        d.begin(self.app,rule)
        self.assertEqual(self.rule()['status'],'Unfinished')
        self.assertTrue(self.rule()['paused'])
        with self.assertRaises(ValueError):
            d.change(self.app,rule,'Remove')
        d.change(self.app,self.rule(),'Resume')
        self.assertEqual(self.rule()['status'],'Interrupted')
        d.run(self.app,self.rule())
        self.assertEqual(len(d.history(self.app,rule)),2)
        d.change(self.app,self.rule(),'Remove')
        self.assertFalse(d.rules(self.app))
        self.assertFalse(d.history(self.app,rule))
        self.assertTrue(self.f.first.exists())

    def test_cancel_during_restore(self):
        stop = Event()
        def progress(msg):
            if 'Restoring and verifying' in msg:
                stop.set()
        with self.assertRaises(Cancelled):
            d.run(self.app,self.rule(),progress,stop)
        self.assertEqual(self.rule()['status'],'Stopped')
        self.assertFalse(self.rule()['paused'])
        self.assertFalse(list(self.f.scratch.iterdir()))

    def test_restrict_scope(self):
        f = self.f
        other = f.src.parent/'unrelated'
        other.mkdir()
        (other/'a.py').write_text('pass')
        d.backup.create(d.backup.preview(other,f.dest))
        f.src.rename(f.src.with_name('offline'))
        with patch.object(d.backup,'restore',wraps=d.backup.restore) as restore:
            d.run(self.app,self.rule())
        restore.assert_called_once()
        self.assertEqual(restore.call_args.args[0],f.first)

    def test_bad_location_and_pause(self):
        f = self.f
        with self.assertRaises(ValueError):
            d.enroll(self.app,f.review(),str(f.src),f.src/'empty',1)
        d.change(self.app,self.rule(),'Pause')
        with self.assertRaises(Cancelled):
            d.run(self.app,self.rule())
        self.assertFalse(d.history(self.app,self.rule()))

    def test_new_external_input_even_with_unchanged_score(self):
        d.run(self.app,self.rule())
        (self.f.src/'package.json').write_text('{"dependencies":{"demo":"file:../outside"}}')
        self.f.save()
        d.change(self.app,self.rule(),'Queue now')
        d.run(self.app,self.rule())
        latest,prior = d.history(self.app,self.rule())
        self.assertEqual(latest['score'],prior['score'])
        self.assertEqual(latest['finding'],'External inputs')
        self.assertTrue(latest['regressed'])
