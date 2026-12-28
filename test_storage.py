"""Dashboard tests use private fixtures and fake capacity readings."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
import json
import tempfile
import threading
import unittest

import dashboard
import duplicates
import selection
import sorter as s
import storage
import volumes


class StorageTests(unittest.TestCase):
    def test_early_archive_cutoff(self):
        class WindowsDate(datetime):
            def timestamp(self):
                if self<datetime.fromtimestamp(0):
                    raise OSError(22,'Invalid argument')
                return super().timestamp()
        with patch.object(storage,'datetime',WindowsDate):
            for now in (-1,0,7,1000):
                self.assertEqual(storage.cutoff(now,12),0)

    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.now=int(datetime(2026,12,26,12).timestamp())
        self.uid=volumes.key(self.base)[0]
        self.mounts={self.uid:Path(self.base.anchor)}

    def read(self,t,used):
        value=SimpleNamespace(total=1000,used=used,free=1000-used)
        with patch.object(storage.shutil,'disk_usage',return_value=value):
            return storage.capacities(self.base,self.mounts,t,[])[1][self.uid]

    def test_one_sample_per_day(self):
        self.read(self.now,100)
        self.assertEqual([p.used for p in self.read(self.now+60,200)],[200])
        self.assertEqual([p.used for p in self.read(self.now+86400,90)],[200,90])

    def test_offline_history_retained(self):
        self.read(self.now,100)
        drives,history=storage.capacities(self.base,{},self.now+86400,[])
        self.assertIn(self.uid,drives)
        self.assertEqual(history[self.uid][0].used,100)

    def test_unavailable_has_no_fake_zero(self):
        notes=[]
        with patch.object(storage.shutil,'disk_usage',side_effect=OSError('removed')):
            _,hist=storage.capacities(self.base,self.mounts,self.now,notes)
        self.assertFalse(hist)
        self.assertTrue(notes)

    def test_period(self):
        self.read(self.now-90*86400,100)
        self.read(self.now-89*86400,125)
        data=self.read(self.now,150)
        self.assertEqual([p.used for p in storage.period(data,90)],[125,150])

    def test_calendar_cutoff(self):
        day=datetime(2024,2,29,12)
        self.assertEqual(datetime.fromtimestamp(storage.cutoff(day.timestamp(),12)),datetime(2023,2,28,12))

    def test_categories_age_and_drive_scope(self):
        def row(path,size,age,uid='a'):
            return s.Row(Path(path),self.base,(1,1,size,(self.now-age*86400)*10**9),'','',volume=uid)
        rows=[row('A/test.cr3',10,380),row('A/sub/demo.mov',20,40),
              row('A/empty.txt',0,500),row('B/other.wav',100,900,'b')]
        stats=storage.breakdown(rows,'a',self.now,12)
        self.assertEqual(stats['total'],30)
        self.assertEqual(stats['archive'],10)
        self.assertEqual(len(stats['old']),1)
        self.assertEqual(stats['folders'],[(Path('A/sub'),20,1),(Path('A'),10,2)])
        self.assertEqual(stats['types'][0],('Video',20))
        self.assertEqual(storage.category(Path('mesh.stl')),'3D printing')

    def test_duplicate_report_fallback(self):
        self.assertIsNone(storage.last_report(self.base))
        header=dict(candidates=2,groups=1,extra_bytes=47,notes=0,include_targets=True)
        (self.base/'duplicates-1.jsonl').write_text(json.dumps(header)+'\n{}\n')
        (self.base/'duplicates-2.jsonl').write_text(json.dumps(header)+'\n')
        (self.base/'duplicates-3.jsonl').write_text('invalid')
        self.assertEqual(storage.last_report(self.base)['extra_bytes'],47)

    def test_scope_overlap_no_hash(self):
        src=self.base/'Input'
        for name in ['keep','skip']:
            (src/name).mkdir(parents=True)
            (src/name/'file.txt').write_text('12345')
        scope=selection.Scope()
        uid,rel=volumes.key(src/'skip')
        scope.set(uid,Path(rel),False)
        scope.save(self.base)
        block=s.blocked
        with patch.object(s,'blocked',lambda n:n.casefold()!='appdata' and block(n)), patch.object(s,'digest',side_effect=AssertionError('unexpected hash')):
            result=storage.collect(self.base,[volumes.key(src),volumes.key(src/'keep')],s,lambda _:None)
        self.assertEqual(len(result.rows),1)
        self.assertEqual(result.rows[0].sig[2],5)

    def test_cancel(self):
        stop=threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled):
            storage.collect(self.base,[],s,lambda _:None,stop)

    def test_remount_during_measurement(self):
        with patch.object(volumes,'online',side_effect=[self.mounts,{}]),self.assertRaises(ValueError):
            storage.collect(self.base,[],s,lambda _:None)

    def test_charts(self):
        stats=storage.breakdown([],self.uid,self.now,12)
        first=self.read(self.now,100)
        second=self.read(self.now+86400,100)
        for series in [[],first,second]:
            canvas=MagicMock()
            dashboard.draw(canvas,820,series,False,False,stats,None,12)
            labels=[call.kwargs['text'] for call in canvas.create_text.call_args_list]
            self.assertIn('Offline',labels)
            self.assertIn('No scan yet',labels)
            self.assertIn('LAST KNOWN CAPACITY' if series else 'CAPACITY UNAVAILABLE',labels)
