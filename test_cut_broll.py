"""Disposable scene catalog and edit timeline. No model downloads."""
from contextlib import closing
from dataclasses import replace
import json
from threading import Event
import unittest
from unittest.mock import patch

import archive_index
import cut_broll as br
import cut_playback
import cut_projects as cuts
import dialogue_edit
import duplicates
import media_catalog
import receipts
import scene_tags
import sorter
import test_cut_projects
import transcript_library as lib
import visual_tags
import volumes


def index(directory,path,tag,vector=None,hidden=False,previews=None):
    uid,rel = volumes.key(path)
    key = uid,archive_index.key(rel),json.dumps(sorter.stamp(path))
    archive_index.index_folder(directory,path.parent,sorter)
    frames = [dict(at=3,scene=1,tags=[tag],hidden=[tag] if hidden else [])]
    with closing(receipts.connect(directory)) as db,db:
        media_catalog.schema(db)
        scene_tags.schema(db)
        db.execute('INSERT INTO scene_tags VALUES(?,?,?,?,?,?,?,?)',
                   (*key,scene_tags.VERSION,'scan',tag,json.dumps(dict(duration=6,frames=frames)),previews))
        if vector is not None:
            db.execute('INSERT INTO scene_vectors VALUES(?,?,?,?,?)',(*key,visual_tags.REV,scene_tags.pack(vector)))


class BRoll(unittest.TestCase):
    def setUp(self):
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.root,self.state = f.root,f.state
        self.state.edits[0] = self.state.cache[0].window.clips[0]
        self.parts = lib.assembly(self.state)
        self.rec = lib.Transcript(1,'en',0,[[0,2000,'Welcome.'],[2500,4900,'Paint the helmets.'],
                                           [5300,7300,'Another helmet.']],['Host']*3)
        self.edit = dialogue_edit.assemble(self.parts,self.rec,[0,1,2])
        self.path = self.root/'Inserts'/'detail.mp4'
        self.path.parent.mkdir()
        self.path.write_bytes(b'example')

    def find(self,encoder=None):
        return br.suggest(self.root,self.state,self.edit,str,None,encoder)[0]

    def plan(self):
        index(self.root,self.path,'helmet')
        return dict(source=br.fingerprint(self.edit),items=self.find())

    def test_match_cover_jump_and_preserve_audio(self):
        plan = self.plan()
        self.assertEqual(len(plan['items']),1)
        s, = plan['items']
        self.assertLess(s['start'],2000)
        self.assertGreater(s['end'],2000)
        self.assertEqual(s['line'],1)
        result = br.apply(self.state,self.edit,plan)
        video = cut_playback.Sequence(result.picture_bundle,result.parts)
        audio = cut_playback.Sequence(result.picture_bundle,result.audio_parts)
        self.assertEqual(video.duration,audio.duration)
        self.assertEqual(video.locate(s['start'])[2],s['trim'])
        self.assertEqual(video.locate(2000)[1]['label'],'B-roll')
        self.assertNotEqual(audio.locate(2000)[1]['label'],'B-roll')
        self.assertEqual(result.cues,self.edit.cues)
        self.assertEqual(result.speakers,self.edit.speakers)
        self.assertEqual(result.audio_parts,self.edit.parts)
        self.assertEqual(len(self.state.bundle.groups),2)
        self.assertTrue(all(a.end==b.start for a,b in zip(result.parts,result.parts[1:])))

    def test_hidden_and_offline(self):
        index(self.root,self.path,'helmet',hidden=True)
        self.assertFalse(self.find())
        with patch.object(volumes,'online',return_value={}): self.assertFalse(self.find())

    def test_transcript_and_replaced_source(self):
        plan = self.plan()
        with self.assertRaises(ValueError):
            br.apply(self.state,replace(self.edit,cues=[]),plan)
        self.path.write_bytes(b'updated source')
        with self.assertRaises(ValueError): br.apply(self.state,self.edit,plan)
        self.assertFalse(self.find())

    def test_protect_cutaway(self):
        plan = self.plan()
        self.edit.parts[0] = replace(self.edit.parts[0],reason='Cutaway')
        with self.assertRaises(ValueError): br.apply(self.state,self.edit,plan)

    def test_vector_match_and_cancellation(self):
        import numpy as np
        class Encoder:
            def encode(self,phrases):
                return np.eye(3,512,dtype='float32')
        index(self.root,self.path,'unrelated',np.eye(3,512)[1])
        found, = self.find(Encoder())
        self.assertEqual(found['line'],1)
        self.assertIn('Frame similarity',found['reason'])
        stop = Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled):
            br.suggest(self.root,self.state,self.edit,str,stop)

    def test_saved_plan(self):
        plan = self.plan()
        rev = cuts.save(self.root,'Workshop',self.state)
        key = self.root,rev.project,lib.key(lib.Sequence(self.state.bundle,self.parts).rows,None)
        record = lib.save(self.root,rev,key[2],'en',0,self.rec.cues,self.rec.speakers,None)
        dialogue_edit.save(*key,record,self.parts,'Test',[0,1,2],dict(broll=plan))
        settings = {}
        dialogue_edit.load(*key,dialogue_edit.history(*key)[0][0],record,settings)
        self.assertEqual(settings['broll'],plan)
