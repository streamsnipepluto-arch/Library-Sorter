"""Simulated removable drives, including a real camera receipt."""
import unittest
from unittest.mock import patch
import camera_devices as devices
import test_camera_import


class Devices(unittest.TestCase):
    def setUp(self):
        self.f = f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.m = devices.Monitor(f.root)
        self.addCleanup(self.m.close)

    def test_discovery_cached_until_refresh(self):
        self.m.poll()
        card = self.m.latest[0]
        self.assertEqual((card.hint,card.workflow,card.total,card.fresh),('Canon','Photography',1,1))
        self.assertEqual(len(self.m.latest),3)
        self.assertFalse((self.f.root/'history.sqlite3').exists())
        with patch.object(devices.camera,'inventory',side_effect=AssertionError):
            self.m.poll()
        self.f.run_plan(self.f.plan())
        self.m.poll(True)
        self.assertEqual(self.m.latest[0].fresh,0)
        self.f.photo.write_bytes(self.f.jpg+b'changed')
        self.m.poll(True)
        self.assertEqual(self.m.latest[0].fresh,1)

    def test_dji_companions_and_unknown_history(self):
        self.f.photo.unlink()
        folder = self.f.folder.rename(self.f.card/'100MEDIA')
        for ext in ('MP4','SRT'): (folder/('DJI_01.'+ext)).write_bytes(b'clip')
        (self.f.root/'history.sqlite3').write_bytes(b'invalid')
        self.m.poll()
        card = self.m.latest[0]
        self.assertEqual((card.hint,card.workflow,card.total,card.fresh),('DJI','Shorts',2,None))

    def test_preferences_follow_volume_not_letter(self):
        f = self.f
        self.m.poll()
        card = self.m.latest[0]
        devices.remember(f.root,card,f.source,devices.flow.PRESETS[0])
        root = f.mounts.pop('card')
        f.mounts['replacement'] = root
        with self.assertRaises(ValueError): card.check()
        self.m.poll()
        self.assertNotIn(self.m.latest[0].uid,devices.profiles(f.root))
        f.mounts.pop('replacement')
        f.mounts['card'] = root.rename(f.root/'different')
        self.m.poll()
        now = self.m.latest[0]
        self.assertEqual(now.check(),f.mounts['card']/'DCIM')
        self.assertEqual(devices.profiles(f.root)[now.uid],['R50',2,'Convention video'])
        devices.remember(f.root,now)
        self.assertFalse(devices.profiles(f.root))

    def test_unplug_during_scan(self):
        with patch.object(devices.volumes,'online',side_effect=[self.f.mounts,{}]):
            self.m.poll()
        self.assertFalse(self.m.latest)
        self.assertTrue(self.m.wake.is_set())

    def test_no_traversal_of_unsafe_card(self):
        with patch.object(devices.fs,'unsafe',return_value=True):
            self.m.poll()
        self.assertTrue(all(d.error and not d.hint for d in self.m.latest))

    def test_cancel(self):
        self.m.close()
        with self.assertRaises(devices.duplicates.Cancelled): self.m.poll()
