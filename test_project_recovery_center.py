from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from duplicates import Cancelled
import project_recovery_center as center
import test_migration_lifecycle as life
import test_migration_build_history as builds
import test_migration_preventative_history as prevention
import test_backup_dashboard as backups


class Recovery(unittest.TestCase):
    def fixture(self,cls):
        f = cls()
        self.addCleanup(f.doCleanups)
        f.setUp()
        return f

    def test_empty_cancel_and_partial(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            self.assertFalse(center.scan(root).items)
            self.assertFalse(list(root.iterdir()))
            stop = Event()
            stop.set()
            with self.assertRaises(Cancelled):
                center.scan(root,cancel=stop)
            f = self.fixture(backups.DashboardTests)
            (root/'migration-history.sqlite3').write_bytes(b'bad')
            report = center.scan(root,locations=[f.vault,root/'offline'])
            self.assertTrue(report.warnings)
            self.assertEqual(len(report.items),2)

    def test_linked_snapshot_and_interruption(self):
        f = self.fixture(life.Lifecycle)
        f.link()
        f.interrupt()
        report = center.scan(f.base)
        self.assertEqual(report.priorities,{str(f.src):0})
        self.assertEqual([i.area for i in report.items],['Migration','Backup'])
        self.assertEqual(report.items[0].status,'Interrupted repair')
        self.assertTrue(f.entry().pending)

    def test_same_name_and_damaged(self):
        f = self.fixture(backups.DashboardTests)
        other = f.target.parent/'other'/f.src.name
        other.mkdir(parents=True)
        (other/'demo.py').write_bytes(b'pass')
        b = backups.b
        b.create(b.preview(other,f.target))
        report = center.scan(f.target,locations=[f.vault,f.target])
        self.assertEqual(len(report.items),3)
        self.assertEqual(len(report.priorities),2)
        self.assertEqual({r.rank for r in report.items},{2})
        _,_,files = b.read_index(f.last,None)
        obj = b.object_path(f.vault,files[0].digest)
        obj.write_bytes(b'X'*files[0].size)
        verified = center.scan(f.target,locations=[f.vault],verify=True)
        self.assertEqual(verified.items[0].status,'Damaged')
        self.assertEqual(verified.priorities[str(other)],3)
        self.assertEqual(verified.priorities[str(f.src)],0)

    def test_build_history(self):
        f = self.fixture(builds.BuildHistory)
        f.track()
        f.run_trial()
        f.run_trial()
        token = builds.log.begin(f.folder,f.plan,True)
        report = center.scan(f.folder)
        rows = [i for i in report.items if i.area=='Build']
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0].ref[1],token)
        self.assertEqual(rows[0].rank,0)
        self.assertEqual(rows[1].rank,3)
        self.assertNotIn('private-marker',repr(rows))

    def test_preventative_match_and_ambiguity(self):
        f = self.fixture(prevention.Receipts)
        f.save(f.run_trial())
        source = f.trial.item
        def entry(n):
            event = center.history.Event('UTC','Tracked','Files match',2,2)
            return center.history.Entry(n,f.workspace/str(n),source.archive,source.digest,(),(event,),'Available',(),(),())
        with patch.object(center.history,'dashboard',return_value=(entry(1),)):
            report = center.scan(f.folder)
            self.assertEqual(len(report.priorities),1)
            self.assertEqual(report.priorities[str(entry(1).root)],2)
        with patch.object(center.history,'dashboard',return_value=(entry(1),entry(2))):
            report = center.scan(f.folder)
            self.assertEqual(len(report.priorities),3)
            self.assertTrue(all(i.project==str(source.archive) for i in report.items if i.area=='Preventative'))

    def test_schedule(self):
        f = self.fixture(backups.DashboardTests)
        s = center.schedules
        s.enroll(f.target,s.backup.preview(f.src,f.target),24,False)
        self.assertEqual(len(center.scan(f.target).items),3)
        f.vault.rename(f.target/'offline')
        report = center.scan(f.target)
        self.assertEqual(report.items[0].status,'Vault unavailable')
