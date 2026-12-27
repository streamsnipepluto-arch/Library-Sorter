from datetime import date,timedelta
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import MagicMock,patch
import zlib

import selection
import storage
import time_machine as tm
import volumes


def point(day,used,total=1000):
    return storage.Reading(str(date(2026,1,1)+timedelta(days=day)),total,used,total-used,day*86400)


class Playback(unittest.TestCase):
    def setUp(self):
        self.series=[point(0,200),point(7,270),point(14,340)]

    def test_sparse_times(self):
        self.assertEqual(tm.positions([point(0,1),point(1,2),point(10,3)],1096),[68,168,1068])
        self.assertEqual(tm.positions([point(1,2)],800),[400])

    def test_forecast(self):
        self.assertIn('2026-03-22',tm.forecast(self.series))
        self.assertIn('needs',tm.forecast(self.series[:2]))
        self.assertIn('needs',tm.forecast([point(i,i) for i in range(10)]))
        self.assertIn('needs',tm.forecast(self.series+[point(21,500,2000)]))
        self.assertIn('needs',tm.forecast(self.series+[point(105,500)]))
        self.assertIn('No sustained',tm.forecast(list(map(lambda i:point(i,400-i),[0,7,14]))))
        self.assertIn('No free',tm.forecast([point(1,1000)]))

    def test_no_future_leakage_and_offline(self):
        canvas=MagicMock()
        tm.draw(canvas,820,self.series,1,False)
        labels=[call.kwargs['text'] for call in canvas.create_text.call_args_list]
        self.assertTrue(any('OFFLINE' in s for s in labels))
        self.assertTrue(any('needs' in s for s in labels))
        tm.draw(canvas,820,[],0,False)
        tm.draw(canvas,820,self.series[:1],0,True)

    def test_absence_is_unknown(self):
        self.assertEqual(tm.compare({'A':0,'B':8,'new':99},{'A':9,'B':4,'old':81}),
                         [('A',0,-9),('B',8,4),('new',99,None)])
        self.assertIsNone(tm.unpack(b'broken'))
        self.assertIsNone(tm.unpack(zlib.compress(json.dumps({'A':-1}).encode())))
        self.assertFalse(tm.compare(None,{}))

    def test_only_included_and_observed_direct_children(self):
        base=Path('D')
        paths=['A','A/sub','A/excluded','A/empty']
        coverage={('disk',base/p):1 for p in paths}
        rows=[SimpleNamespace(volume='disk',src=base/p/'clip.mp4',sig=(1,2,10,0))
              for p in paths[:3]+['missing']]
        scope=selection.Scope([('disk','A/excluded',False)])
        result=storage.folder_totals(rows,coverage,{'disk':base},scope)
        self.assertEqual(result['disk'],{'A':10,str(Path('A/sub')):10,str(Path('A/empty')):0})

    def test_daily_replacement_offline_history_and_legacy(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(volumes,'identify',return_value='disk'), \
                patch.object(storage.shutil,'disk_usage',return_value=SimpleNamespace(total=500,used=200,free=300)):
            root=Path(folder)
            mounts={'disk':root}
            start=1767268800
            storage.capacities(root,mounts,start,[])
            for i in [1,2]:
                storage.capacities(root,mounts,start+86400,[],{'disk':{'A':i}})
            days={}
            _,history=storage.capacities(root,{},start+172800,[],{},days)
            self.assertEqual(len(history['disk']),2)
            self.assertEqual(len(days),1)
            self.assertEqual(tm.unpack(days['disk',history['disk'][-1].day]),{'A':2})
            days={}
            storage.capacities(root,mounts,start+86400,[],{},days)
            self.assertFalse(days)
