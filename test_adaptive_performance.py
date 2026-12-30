import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock,patch

import adaptive_performance as ap
import edit_proxies as px
from operations import ScanControl
from test_audio_review import make_clip


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 0
        self.waits = []
        self.manager = ap.Manager('Auto',lambda:self.now,self.waits.append)
        self.addCleanup(self.manager.close)

    def test_settings(self):
        self.assertEqual(ap.load(self.root),'Auto')
        ap.save(self.root,'Editing')
        self.assertEqual(ap.load(self.root),'Editing')
        with self.assertRaises(ValueError): ap.save(self.root,'unknown')
        (self.root/ap.FILE).write_text('{')
        self.assertEqual(ap.load(self.root),'Auto')

    def test_pressure_and_recovery(self):
        for key in ('CPU','RAM','GPU','Disk'):
            m = self.manager
            for n,delay in [(85,.06),(97,.15),(81,.15),(70,.15),(74,0)]:
                m.adjust({key:n})
                self.assertEqual(m.delay,delay)

    def test_engines(self):
        self.assertEqual(ap.gpu_peak([('pid_1_luid_a_eng_1',35),('pid_2_luid_a_eng_1',55),
                                      ('pid_1_luid_a_eng_2',40)]),90)

    def test_missing_counters_and_bounded_sampling(self):
        with patch.object(ap,'Sensors') as sensor:
            sensor.return_value.read.side_effect = [{'GPU':99},OSError(),{}]
            for self.now in (.1,1,1.01,1.02,3.2,5.4): self.manager.step()
            self.assertEqual(sensor.return_value.read.call_count,3)
            self.assertEqual(self.waits,[.15,.15])
            self.assertEqual(self.manager.delay,0)
            self.manager.mode = 'Full speed'
            self.now = 6
            self.manager.step()
            sensor.return_value.close.assert_called_once()

    def test_manual_switch_and_stop(self):
        c = ScanControl()
        c.pacer = self.manager
        with patch.object(ap,'Sensors') as sensor:
            for self.now,mode in [(1,'Editing'),(2,'Full speed'),(3,'Editing')]:
                self.manager.mode = mode
                self.assertFalse(c.is_set())
            c.set()
            self.now = 4
            self.assertTrue(c.is_set())
            sensor.assert_not_called()
            self.assertEqual(self.waits,[.15,.15])

    def test_proxy_pacing_and_reuse(self):
        clip = self.root/'A.mov'
        make_clip(clip)
        item = px.location(clip)
        pacer = Mock()
        status,link = px.generate(item,self.root,960,pacer=pacer)
        self.assertEqual(status,'Created')
        self.assertGreater(pacer.step.call_count,20)
        self.assertEqual(px.generate(item,self.root,960,pacer=pacer),('Reused',link))
        self.assertEqual(item,px.location(clip))

    def test_native_sampling(self):
        sensors = ap.Sensors()
        try:
            if os.name=='nt': time.sleep(1.1)
            values = sensors.read()
            if os.name=='nt':
                for key in ('RAM','CPU'):
                    self.assertIn(key,values)
                    self.assertTrue(0<=values[key]<=100)
            else: self.assertEqual(values,{})
        finally:
            sensors.close()
            sensors.close()
