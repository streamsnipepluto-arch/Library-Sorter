"""Exercise admission, resumption and cancellation without real inactivity."""
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import Mock,patch

import adaptive_performance as ap
import edit_proxies as px
import workload_schedule as jobs
from test_audio_review import make_clip


class Workloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 0
        self.gate = jobs.IdleGate(lambda:self.now)

    def wait(self,seconds):
        self.now += seconds
        self.assertLess(self.now,30)

    def test_legacy_and_persistent_opt_in(self):
        (self.root/ap.FILE).write_text('"Editing"')
        self.assertEqual(ap.settings(self.root),('Editing',False))
        ap.save(self.root,'Auto',True)
        self.assertEqual(ap.settings(self.root),('Auto',True))
        (self.root/ap.FILE).write_text('{"mode":"Auto","idle":"false"}')
        self.assertEqual(ap.settings(self.root),('Auto',False))

    def test_pressure_resets_quiet_window(self):
        messages = []
        with patch.object(jobs,'idle_enough',return_value=True),patch.object(jobs,'Sensors') as sensors:
            sensors.return_value.read.side_effect = [{'CPU':20},{'GPU':85},{'Disk':70},{'RAM':74}]
            self.gate.check(lambda:False,self.wait,messages.append)
            self.assertIn('Waiting for GPU',messages)
            self.assertEqual(self.now,7)
            self.assertTrue(self.gate.running)
            sensors.return_value.close.assert_called_once()

    def test_input_pauses_again_and_missing_counters(self):
        with patch.object(jobs,'idle_enough',return_value=True) as idle,patch.object(jobs,'Sensors') as sensors:
            sensors.return_value.read.side_effect = OSError()
            self.gate.check(lambda:False,self.wait)
            self.now += 2
            idle.side_effect = lambda:self.now>=8
            messages = []
            self.gate.check(lambda:False,self.wait,messages.append)
            self.assertIn('Waiting for 5 minutes without input',messages)
            self.assertEqual(self.now,11)

    def test_override_only_this_job(self):
        with patch.object(jobs,'idle_enough',return_value=False):
            self.gate.check(lambda:False,lambda _:self.gate.override.set())
            self.gate.check(lambda:False,self.fail)
            self.assertFalse(jobs.IdleGate().override.is_set())

    def request(self):
        clip = self.root/'A.mov'
        make_clip(clip)
        return dict(items=[px.location(clip)],parent=str(self.root),limit=960,
                    reports=str(self.root),cancel=str(self.root/'cancel'),idle=True)

    def test_proxy_cancel_while_waiting(self):
        req = self.request()
        messages = []
        def emit(**data):
            messages.append(data)
            if 'waiting' in data: Path(req['cancel']).touch()
        with patch.object(jobs,'idle_enough',return_value=False):
            px.batch(req,emit,ap.Manager('Full speed'))
        self.assertEqual(messages[-1],dict(done='Cancelled'))
        self.assertFalse((self.root/px.FOLDER).exists())

    def test_proxy_destination_replaced(self):
        dest = self.root/'dest'
        dest.mkdir()
        def emit(**data):
            dest.rename(self.root/'old')
            dest.mkdir()
            (self.root/'run-now').touch()
        pacer = jobs.ProxyPacer(Mock(),dest,lambda:False,(self.root/'run-now').exists,emit,px.Cancelled)
        with patch.object(jobs,'idle_enough',return_value=False):
            with self.assertRaisesRegex(ValueError,'destination changed'): pacer.step()

    def test_proxy_run_now(self):
        req = self.request()
        messages = []
        def emit(**data):
            messages.append(data)
            if 'waiting' in data: (self.root/'run-now').touch()
        with patch.object(jobs,'idle_enough',return_value=False):
            px.batch(req,emit,ap.Manager('Full speed'))
        self.assertEqual(messages[-2]['status'],'Created')
        self.assertTrue(px.resolve(req['items'][0],messages[-2]['link']))
