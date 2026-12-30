import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import operation_metrics as metrics
import workload_queue as jobs
from operations import ScanControl


class DashboardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_no_fabricated_samples(self):
        self.assertEqual(metrics.clean(dict(Disk=102,GPU=float('nan'),RAM=-1,CPU=0,
                                          Write=10**9,Read=0)),dict(CPU=0,Write=10**9,Read=0))

    def test_sampling_cleanup(self):
        monitor = metrics.Monitor()
        with patch.object(metrics,'DashboardSensors') as sensors:
            sensors.return_value.read.side_effect = [OSError(),{'CPU':70}]
            with patch.object(monitor.stop,'wait',side_effect=lambda _:monitor.stop.set() if len(monitor.samples)==2 else None):
                monitor.run()
            sensors.return_value.close.assert_called_once()
            self.assertEqual([s[1] for s in monitor.samples],[{},dict(CPU=70)])

    def test_phase_eta_gap_and_reset(self):
        now = 0
        meter = metrics.WorkMeter(lambda:now)
        meter.sample('Encoding',0)
        self.assertIsNone(meter.latest.eta)
        now = 4
        meter.sample('Encoding',.25)
        self.assertEqual(meter.latest.remaining(5),11)
        self.assertIsNone(meter.latest.remaining(15))
        now = 15
        meter.sample('Encoding',.5)
        self.assertIsNone(meter.latest.eta)
        now = 19
        meter.sample('Encoding',.75)
        self.assertEqual(meter.latest.eta,4)
        meter.sample('Verifying',.8)
        self.assertIsNone(meter.latest.eta)
        meter.sample('Verifying',1)
        self.assertIsNone(meter.latest.eta)

    def test_attempts_survive_restart_and_retry(self):
        token = jobs.add(self.root,'Inventory',{})
        with jobs.owner(self.root):
            jobs.claim(self.root)
        jobs.recover(self.root)
        with patch.object(jobs,'execute',side_effect=[ValueError('offline'),'verified']):
            jobs.drain(self.root,print,ScanControl())
            jobs.edit(self.root,token,'Retry')
            jobs.drain(self.root,print,ScanControl())
        history = jobs.history(self.root)
        self.assertEqual([a['state'] for a in history],['Done','Failed','Interrupted'])
        self.assertIsNone(history[-1]['ended'])
        self.assertTrue(history[0]['ended']>=history[0]['started'])
        self.assertEqual(history[1]['note'],'offline')
        jobs.edit(self.root,token,'Remove')
        self.assertEqual(jobs.history(self.root),[])

    def test_upgrade_keeps_existing_queue(self):
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.root/jobs.DB)) as db,db:
            db.execute('CREATE TABLE jobs(id TEXT PRIMARY KEY, priority INTEGER, kind TEXT, payload TEXT, state TEXT, note TEXT, created TEXT)')
            db.execute("INSERT INTO jobs VALUES('old',1,'Inventory','{}','Pending','','')")
        self.assertEqual(jobs.rows(self.root)[0]['id'],'old')
        self.assertEqual(jobs.history(self.root),[])

    def test_archive_byte_progress(self):
        import production_archive as archive
        from unittest.mock import Mock
        progress = Mock()
        data = dict(files={'x':[10,'a'],'y':[30,'b']})
        files = {'x':(Path('x'),(1,2,10)),'y':(Path('y'),(1,3,30))}
        with patch.object(archive,'transfer',side_effect=[[10,'a'],[30,'b']]):
            archive.process(data,files,progress,None)
        self.assertEqual([c.args[1] for c in progress.work.sample.call_args_list],[0,.25,1])

    def test_native_throughput(self):
        sensors = metrics.DashboardSensors()
        try:
            if os.name=='nt': time.sleep(1.1)
            values = metrics.clean(sensors.read())
            if os.name=='nt':
                self.assertIn('CPU',values)
                for key in ('Read','Write'):
                    if key in sensors.counters: self.assertIn(key,values)
        finally: sensors.close()
