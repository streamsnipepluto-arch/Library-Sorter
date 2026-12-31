"""Temporary workspaces, real registry transactions and deterministic timer ticks."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import project_registry as reg
import project_monitor as watch
from duplicates import checkpoint


class MonitorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None)
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        self.root = self.dir/'Workspace'
        self.root.mkdir()
        self.file = self.root/'code.py'
        self.file.write_text('one')
        self.rid = reg.register(self.dir, self.root)
        reg.refresh(self.dir)

    def run_once(self, monitor, now=0):
        monitor.tick(now=now)
        self.assertIsNotNone(monitor.thread)
        monitor.thread.join(5)
        self.assertFalse(monitor.thread.is_alive())
        return monitor.tick(now=now)

    def enable(self):
        watch.configure(self.dir, self.rid, 1)
        return watch.Monitor(self.dir)

    def test_disabled_and_validation(self):
        monitor = watch.Monitor(self.dir)
        monitor.tick()
        self.assertIsNone(monitor.thread)
        with self.assertRaises(ValueError):
            watch.configure(self.dir, self.rid, -1)
        with self.assertRaises(ValueError):
            watch.configure(self.dir, 999, 1)

    def test_defer_and_persist(self):
        self.enable()
        monitor = watch.Monitor(self.dir)
        monitor.tick(busy=True, now=0)
        self.assertIsNone(monitor.thread)
        self.file.write_text('changed')
        notice = self.run_once(monitor)
        self.assertIn('1 project', notice)
        self.assertNotIn(str(self.root), notice)
        self.assertEqual(watch.Monitor(self.dir).pending, 1)
        monitor.tick(now=59)
        self.assertIsNone(monitor.thread)
        self.assertIsNone(self.run_once(monitor, 60))
        row = reg.records(self.dir)[0]
        self.assertEqual(row['state'], 'Unchanged')
        self.assertEqual(watch.snapshot(self.dir)[1][row['id']]['action'], 'Modified')

    def test_stale_acknowledgement(self):
        monitor = self.enable()
        self.file.unlink()
        self.run_once(monitor)
        pid, alert = next(iter(watch.snapshot(self.dir)[1].items()))
        self.assertEqual(alert['action'], 'Missing')
        self.file.touch()
        self.run_once(monitor, 60)
        watch.acknowledge(self.dir, pid, alert['event'])
        latest = watch.snapshot(self.dir)[1][pid]
        self.assertEqual(latest['action'], 'Returned')
        watch.acknowledge(self.dir, pid, latest['event'])
        self.assertFalse(watch.snapshot(self.dir)[1])
        self.assertEqual(len(reg.history(self.dir, pid)), 3)

    def test_unwatched_sibling_and_forget(self):
        other = self.dir/'Other'
        other.mkdir()
        reg.register(self.dir, other)
        reg.refresh(self.dir)
        for folder in [self.root, other]:
            (folder/'app').mkdir()
            (folder/'app'/'main.py').touch()
        self.run_once(self.enable())
        self.assertEqual([a['action'] for a in watch.snapshot(self.dir)[1].values()], ['New'])
        self.assertEqual(len(reg.records(self.dir)), 2)
        reg.forget(self.dir, self.rid)
        self.assertEqual(watch.snapshot(self.dir), ({}, {}))

    def test_stop_during_scan(self):
        monitor = self.enable()
        self.file.unlink()
        collect = reg.collect

        def disable(*args):
            result = collect(*args)
            watch.configure(self.dir, self.rid, 0)
            return result

        with patch.object(reg, 'collect', side_effect=disable):
            self.run_once(monitor)
        self.assertEqual(reg.records(self.dir)[0]['state'], 'New')
        self.assertFalse(monitor.rules or monitor.pending)

    def test_busy_interrupt_and_retry(self):
        monitor = self.enable()
        entered = threading.Event()

        def block(root, progress, cancel):
            entered.set()
            cancel.wait(4)
            checkpoint(cancel)

        with patch.object(reg, 'collect', side_effect=block):
            monitor.tick(now=0)
            self.assertTrue(entered.wait(2))
            monitor.tick(busy=True, now=1)
            monitor.thread.join(2)
            monitor.tick(now=2)
        self.assertEqual(monitor.due[self.rid], 7)
        self.assertEqual(reg.records(self.dir)[0]['state'], 'New')
        self.run_once(monitor, 7)
        self.assertEqual(reg.records(self.dir)[0]['state'], 'Unchanged')

    def test_backoff_offline_and_recover(self):
        monitor = self.enable()
        with patch.object(reg.volumes, 'online', return_value={}):
            self.assertIn('Incomplete', self.run_once(monitor))
            self.assertEqual(monitor.due[self.rid], 120)
            self.assertIsNone(self.run_once(monitor, 120))
            self.assertEqual(monitor.due[self.rid], 360)
        self.assertFalse(watch.snapshot(self.dir)[1])
        self.run_once(monitor, 360)
        self.assertEqual(monitor.due[self.rid], 420)

    def test_multiple_roots_one_at_a_time(self):
        monitor = self.enable()
        other = self.dir/'School'
        other.mkdir()
        rid = reg.register(self.dir, other)
        reg.refresh(self.dir, root_id=rid)
        watch.configure(self.dir, rid, 15)
        monitor.reload()
        self.run_once(monitor, 10)
        self.run_once(monitor, 12)
        self.assertEqual(monitor.due, {self.rid: 70, rid: 912})
