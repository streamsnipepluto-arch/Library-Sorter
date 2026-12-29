"""Disposable dashboard evidence, including previous checks and offline records."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import threading
import unittest
from unittest.mock import patch

import duplicates
import production_dashboard as d
import production_recovery as recovery
import test_production_projects as fixtures
import test_production_backups as backups


class Dashboard(unittest.TestCase):
    def setUp(self):
        f = fixtures.Projects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.root = f.root
        self.data = f.data

    def save(self):
        return d.projects.save(self.root,'LA Comic Con',self.data)

    def first(self):
        return d.snapshot(self.root)[0]

    def test_empty_and_link_only(self):
        self.assertEqual(d.snapshot(self.root),[])
        self.assertFalse((self.root/d.projects.DB).exists())
        self.save()
        with patch.object(d.fs,'digest',side_effect=AssertionError):
            item = self.first()
        self.assertFalse(item.blocked)
        self.assertTrue(item.gap)
        self.assertTrue(item.matches('comic','Backup gaps'))
        self.assertTrue(item.matches('A.mov','No media check'))
        self.assertTrue(item.matches('recorder','All revisions'))
        self.assertFalse(item.matches('Canon','Proxy issues'))
        self.assertFalse((self.root/d.media_cache.DB).exists())

    def test_offline_and_return(self):
        self.save()
        with patch.object(d.volumes,'online',return_value={}):
            item = self.first()
            self.assertTrue(item.matches('Offline','Media issues'))
            self.assertEqual(item.missing,2)
        self.assertFalse(self.first().blocked)

    def test_in_place_damage_and_recheck(self):
        rev = self.save()
        recovery.scan(self.root,rev)
        self.assertTrue(self.first().checked)
        path = self.root/'A.mov'
        before = path.stat()
        path.write_bytes(b'modified')
        os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
        recovery.scan(self.root,rev)
        self.assertTrue(self.first().damaged)
        self.assertTrue(self.first().blocked)
        path.write_bytes(b'original')
        os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
        recovery.scan(self.root,rev)
        self.assertFalse(self.first().blocked)

    def test_proxy_receipt_and_protection(self):
        source = self.data['items'][0]
        px = d.edit_proxies
        folder = self.root/px.FOLDER/'Proxies'/px.key(source,720)
        folder.mkdir(parents=True)
        path = folder/'test.mov'
        path.write_bytes(b'proxy')
        link = px.location(path)
        receipt = folder/'receipt.json'
        receipt.write_text(json.dumps(dict(version=1,limit=720,source=source,proxy=link)))
        self.data['proxies'] = [link,None]
        rev = self.save()
        self.assertEqual(self.first().cells()[3],'1 / 1')
        d.media_cache.set_released(self.root,rev,True)
        receipt.unlink()
        result = self.first()
        self.assertEqual(result.unavailable,1)
        self.assertTrue(result.released)
        self.assertTrue(result.matches('test.mov','Proxy issues'))

    def test_bad_revision_does_not_hide_others(self):
        self.save()
        rev = self.save()
        with closing(sqlite3.connect(self.root/d.projects.DB)) as db,db:
            db.execute('UPDATE revisions SET payload=? WHERE id=?',('broken',rev))
        bad,good = d.snapshot(self.root)
        self.assertTrue(bad.error)
        self.assertFalse(good.error)

    def test_cancellation(self):
        self.save()
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): d.snapshot(self.root,cancel=stop)

    def test_backup_history_and_disk_separation(self):
        f = backups.Backups()
        f.setUp()
        self.addCleanup(f.doCleanups)
        dest = f.duplicate()
        self.root = f.f.root
        self.assertTrue(self.first().gap)
        f.audit()
        self.assertFalse(self.first().gap)
        f.devices['extra'] = 0
        f.audit()
        self.assertTrue(self.first().gap)
        f.devices['extra'] = 1
        next(dest.rglob('A.mov')).write_bytes(b'modified')
        f.audit()
        self.assertEqual(self.first().backup_issues,1)
        self.assertTrue(self.first().matches('Failed','Backup gaps'))
        del f.mounts['extra']
        self.assertTrue(self.first().matches('offline','Backup gaps'))
