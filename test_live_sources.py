from pathlib import Path
from types import SimpleNamespace
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import live_sources as live
import sorter as fs
import volumes


class Monitoring(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.source=self.folder/'Inbox'
        self.source.mkdir()
        self.key=volumes.key(self.source)
        self.monitor=live.Monitor(self.folder,[self.key],fs)
        self.addCleanup(lambda:[signal.close() for signal in self.monitor.signals.values()])

    def cycle(self):
        self.monitor.due[self.key]=0
        self.monitor.cycle()
        return self.monitor.latest[1]

    def test_baseline_settling_edits_and_removal(self):
        path=self.source/'clip.mov'
        path.write_bytes(b'a')
        changes=live.Changes()
        changes.update({path:1},0)
        changes.update({path:2},1)
        changes.update({path:3},10)
        changes.update({path:3},19)
        self.assertFalse(changes.ready)
        changes.update({path:3},20)
        self.assertEqual(changes.ready,{path:3})
        changes.update({},21)
        self.assertFalse(changes.ready)

    def test_nested_import_scope_protection_and_offline(self):
        uid,rel=self.key
        skip=self.source/'Excluded'
        skip.mkdir()
        scope=live.selection.Scope()
        scope.set(uid,Path(rel)/skip.name,False)
        scope.save(self.folder)
        original=self.source/'previous.pdf'
        original.write_bytes(b'first')
        with patch.object(live.time,'monotonic',return_value=100) as clock:
            self.assertFalse(self.cycle())
            event=self.source/'LA COMIC CON'
            event.mkdir()
            clip=event/'video.mp4'
            clip.write_bytes(b'1')
            (skip/'skip.pdf').touch()
            (event/'camera.mov.part').touch()
            project=self.source/'project'
            project.mkdir()
            (project/'Scene.blend').touch()
            (project/'Assets.png').touch()
            original.write_bytes(b'second')
            self.assertFalse(self.cycle())
            clock.return_value=111
            self.assertEqual(set(self.cycle()),{(uid,clip),(uid,original)})
            clip.unlink()
            self.assertEqual(set(self.cycle()),{(uid,original)})
            with patch.object(volumes,'online',return_value={}):
                self.assertFalse(self.cycle())
                self.assertIn('1 saved offline',self.monitor.latest[0])
            self.assertEqual(set(self.cycle()),{(uid,original)})

    def test_review_rejects_changed_signature_and_partial_pair(self):
        def row(path,sig,partner=None):
            return SimpleNamespace(src=path,volume='u',sig=sig,partner=partner)
        rows=[row('still',1,'movie'),row('movie',2,'still'),row('ok',3),row('other',4)]
        keys={('u','still'):1,('u','movie'):5,('u','ok'):3}
        result=live.review((rows,'settings','notes'),keys)
        self.assertEqual(result[0],[rows[2]])
        self.assertEqual(result[1],'settings')
        keys['u','movie']=2
        self.assertEqual(live.review((rows,None,'notes'),keys)[0],rows[:3])

    def test_unchanged_source_does_not_repeat_walk(self):
        with patch.object(fs,'scan',wraps=fs.scan) as scan:
            self.cycle()
            self.monitor.cycle()
            self.assertEqual(scan.call_count,1)

    def restart(self):
        for signal in self.monitor.signals.values(): signal.close()
        self.monitor=live.Monitor(self.folder,[self.key],fs)

    def test_restart_recovers_ready_pending_and_offline_imports(self):
        old=self.source/'before.pdf'
        old.touch()
        a,b,c=[self.source/(name+'.pdf') for name in 'abc']
        with patch.object(live.time,'monotonic',return_value=100) as clock:
            self.assertFalse(self.cycle())
            a.touch()
            self.cycle()
            b.touch()
            clock.return_value=111
            self.assertEqual(set(self.cycle()),{(self.key[0],a)})
            self.restart()
            c.touch()
            clock.return_value=200
            self.assertEqual(set(self.cycle()),{(self.key[0],a)})
            clock.return_value=211
            all_items=self.cycle()
            self.assertEqual(set(all_items),{(self.key[0],p) for p in (a,b,c)})
            self.monitor.dismiss(all_items)
            self.restart()
            self.assertFalse(self.cycle())
            a.write_bytes(b'edited')
            self.assertFalse(self.cycle())
            clock.return_value=222
            ready=self.cycle()
            self.monitor.dismiss(all_items)
            self.assertEqual(set(ready),{(self.key[0],a)})
            self.restart()
            self.assertEqual(self.cycle(),ready)

    def test_removed_source_drops_only_metadata(self):
        original=self.source/'a.pdf'
        original.write_bytes(b'personal')
        self.cycle()
        live.inbox.prune(self.folder,[])
        with live.inbox.database(self.folder) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM files').fetchone()[0],0)
        self.assertEqual(original.read_bytes(),b'personal')

    def test_group_keeps_camera_cards_together_and_respects_nested_sources(self):
        shoot=self.source/'LA COMIC CON'
        clip=shoot/'Card 01'/'DCIM'/'clip.mp4'
        modes={('uid',self.source):live.pipelines.INBOX}
        self.assertEqual(live.inbox.group(clip,'uid',modes),shoot)
        self.assertEqual(live.inbox.group(self.source/'DCIM'/'a.mov','uid',modes),self.source)
        modes['uid',shoot]=live.pipelines.EVENT
        self.assertEqual(live.inbox.group(clip,'uid',modes),shoot)

    def test_native_recursive_change_and_rearm(self):
        if os.name!='nt': return
        child=self.source/'child'
        child.mkdir()
        signal=live.Signal(self.source)
        self.addCleanup(signal.close)
        self.assertTrue(signal.handle)
        for name in ('a.jpg','b.jpg'):
            (child/name).touch()
            deadline=time.monotonic()+5
            while not signal.changed():
                self.assertLess(time.monotonic(),deadline)
                time.sleep(.02)
            self.assertTrue(signal.handle)
