from dataclasses import replace
import unittest
from unittest.mock import patch

import cut_mix
import cut_projects
import dialogue_edit as edit
from rough_cut import Part
from shoot_alignment import Clip
import test_cut_projects
import transcript_library as lib


class DialogueEdit(unittest.TestCase):
    def setUp(self):
        self.parts = [Part(100,300,Clip(50,500,0,'a',0),'Single'),
                      Part(300,500,Clip(200,500,1,'b',0),'Manual'),Part(500,600,None,'Gap')]
        self.t = lib.Transcript(1,'en',0,[[30,70,'A'],[150,350,'B'],[370,480,'C']],['Host','Guest',''])

    def test_switch_reorder_and_source_trims(self):
        result = edit.assemble(self.parts,self.t,[1,0])
        self.assertEqual(result.cues,[[0,200,'B'],[200,240,'A']])
        self.assertEqual(result.speakers,['Guest','Host'])
        self.assertEqual([(p.start,p.end,p.clip.path,p.start-p.clip.start) for p in result.parts],
                         [(0,50,'a',200),(50,200,'b',100),(200,240,'a',80)])
        self.assertEqual(self.parts[0].clip.start,50)

    def test_gap(self):
        result = edit.assemble(self.parts,self.t,[2])
        self.assertEqual(result.parts[-1],Part(30,110,None,'Gap'))

    def test_reject_bad_indices(self):
        for order in ([],[1,1],[-1],[False],[3]):
            with self.assertRaises(ValueError): edit.assemble(self.parts,self.t,order)

    def test_master_seek_and_delay(self):
        ranges = edit.assemble(self.parts,self.t,[1,0]).ranges
        settings = dict(dialogue_ranges=ranges,offset=75,ppm=45)
        with patch('cut_mix.bed',return_value=[b'first']) as bed:
            data = b''.join(cut_mix.edited_bed(settings,20,240))
        bed.assert_called_once_with(settings,170,350)
        self.assertEqual(data,b'first'+bytes(40*192))

    def test_persist_and_retime(self):
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        state,d = fixture.state,fixture.root
        rev = cut_projects.save(d,'Interview',state)
        parts = lib.assembly(state)
        source = lib.key(lib.Sequence(state.bundle,parts).rows,None)
        key = d,rev.project,source
        t = lib.save(d,rev,source,'en',0,self.t.cues,self.t.speakers,None)
        edit.save(*key,t,parts,'Guest first',[1,0])
        edit.save(*key,t,parts,'Guest first',[0])
        rows = edit.history(*key)
        self.assertEqual(len(rows),2)
        n = rows[-1][0]
        self.assertEqual(edit.load(*key,n,t),[1,0])
        self.assertEqual(len(cut_projects.history(d)),1)
        updated = lib.save(d,rev,source,'en',0,[[30,70,'Fix'],[150,350,'Speech']],['',''],t.id)
        self.assertEqual(edit.load(*key,n,updated),[1,0])
        with self.assertRaises(ValueError): edit.save(*key,t,parts,'Old',[0])
        with self.assertRaises(ValueError): edit.load(*key,n,replace(t,cues=[[30,80,'Changed']]))
        with self.assertRaises(ValueError): edit.load(d,rev.project,'other',n,t)
