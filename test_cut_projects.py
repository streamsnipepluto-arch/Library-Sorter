"""Persistent rough cuts, history forks and missing media."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import camera_angles as angles
import cross_camera as cross
import cut_projects as cuts
import rough_cut
import shoot_alignment
from test_camera_angles import fixture,metric
from test_shoot_alignment import camera


class CutProjects(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        groups = []
        for model in ('Canon','DJI'):
            g = camera(model,[(0,30)])
            clip = replace(g.clips[0],path=self.root/g.clips[0].path)
            groups.append(replace(g,root=self.root,clips=(clip,)))
        bundle = cross.Bundle(tuple(groups),(0,cross.Drift(0,3600,0,.0003,.01,6,True)))
        data = shoot_alignment.align(bundle)
        windows = list(angles.windows(data,include_all=True))
        w = windows[0]
        rows = [metric(90,100),metric(60,95)]
        rows[0]['preview'] = 'do not store thumbnails'
        cache = {0:angles.Review(w,rows,*angles.rank(rows),1)}
        edits = {windows[1].start:None}
        self.state = cuts.State(bundle,data,cache,edits,7,'23.976','.fcpxml',2)

    def test_restore_preserves_history(self):
        first = cuts.save(self.root,'Comic Con',self.state)
        second = cuts.save(self.root,first.name,replace(self.state,minimum=1),first)
        old = cuts.load(self.root,first)
        self.assertEqual(old.bundle,self.state.bundle)
        self.assertEqual(old.data,self.state.data)
        self.assertEqual(old.cache[0].choice,1)
        self.assertNotIn('preview',old.cache[0].rows[0])
        self.assertEqual(old.edits,self.state.edits)
        self.assertEqual((old.minimum,old.fps,old.suffix,old.selected),(7,'23.976','.fcpxml',2))
        third = cuts.save(self.root,first.name,old,first)
        self.assertEqual((third.parent,third.number),(1,3))
        self.assertEqual(cuts.history(self.root),[third,second,first])
        self.assertEqual(cuts.load(self.root,second).minimum,1)
        self.assertEqual(third.pending,1)
        self.assertNotEqual(cuts.save(self.root,first.name,old).project,first.project)

    def test_invalid_data_and_older_revision(self):
        rev = cuts.save(self.root,'Draft',self.state)
        broken = cuts.save(self.root,'Draft',self.state,rev)
        with sqlite3.connect(self.root/cuts.DB) as db:
            db.execute("UPDATE cuts SET payload='{}' WHERE number=2")
        db.close()
        with self.assertRaises(ValueError): cuts.load(self.root,broken)
        self.assertEqual(cuts.load(self.root,rev).minimum,7)
        for invalid in ('','\n','x'*101):
            with self.assertRaises(ValueError): cuts.save(self.root,invalid,self.state)
        with self.assertRaises(ValueError): cuts.save(self.root,'Draft',replace(self.state,selected=100),rev)
        self.assertEqual(len(cuts.history(self.root)),2)
        data = json.loads(cuts.encode(self.state))
        data['groups'][0]['clips'][0]['path'] = '../changed.mov'
        with self.assertRaises(ValueError): cuts.decode(json.dumps(data),{})

    def test_offline_save_and_remount(self):
        bundle,data = fixture(self.root)
        w = next(angles.windows(data))
        state = cuts.State(bundle,data,{}, {0:w.clips[1]},4,'30','.xml',0)
        rev = cuts.save(self.root,'Camera test',state)
        with patch('volumes.online',return_value={}):
            offline = cuts.load(self.root,rev)
            self.assertEqual(offline.edits,state.edits)
            next_rev = cuts.save(self.root,rev.name,offline,rev)
        with patch('volumes.online',return_value={bundle.groups[0].uid:self.root/'remounted'}):
            remapped = cuts.load(self.root,next_rev)
            self.assertTrue(remapped.edits[0].path.is_relative_to(self.root/'remounted'))
        data.clips[1].path.unlink()
        restored = cuts.load(self.root,next_rev)
        parts = rough_cut.assemble(angles.windows(restored.data,include_all=True),{},restored.edits)
        with self.assertRaises((OSError,ValueError)):
            rough_cut.prepare(restored.bundle,parts,30,'.xml',str,None)

    def test_master_revision_and_legacy(self):
        import cut_mix
        old = json.loads(cuts.encode(self.state))
        old.pop('mix')
        self.assertIsNone(cuts.decode(json.dumps(old),{}).mix)
        path = self.root/'audio.wav'
        path.write_bytes(b'test reference')
        mix = dict(item=cut_mix.source(path),master=-3,camera=-21,offset=-850,ppm=-86.5,profile='Natural')
        rev = cuts.save(self.root,'Test mix',replace(self.state,mix=mix))
        path.unlink()
        self.assertEqual(cuts.load(self.root,rev).mix,mix)
        self.assertRaises(ValueError,cuts.encode,replace(self.state,mix=dict(mix,camera=80)))
