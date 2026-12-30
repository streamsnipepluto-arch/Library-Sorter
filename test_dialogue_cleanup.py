import unittest
from dataclasses import replace
from types import SimpleNamespace as Obj
import cut_projects
import cut_speech
import dialogue_cleanup as clean
from rough_cut import Part
from shoot_alignment import Clip
import test_cut_projects
import transcript_library as lib


def example():
    words = [[200,400,' We'],[420,640,' um,'],[660,850,' use'],[850,1100,' resin.'],
             [2500,2700,' We'],[2700,2900,' we'],[2900,3150,' ca-'],[3150,3450,' cast.']]
    timing = dict(words=words,quiet=[[1100,2500]])
    return lib.Transcript(1,'en',0,[[200,1100,'We um, use resin.'],[2500,3450,'We we ca- cast.']],['A','B']),timing


class Cleanup(unittest.TestCase):
    def setUp(self):
        self.t,self.timing = example()
        self.items = clean.candidates(self.t,self.timing)
        self.parts = [Part(100,4100,Clip(0,4500,0,'a',0),'Single')]

    def test_candidates_and_captions(self):
        self.assertEqual([s.kind for s in self.items],['Filler','Silence','Repeat','False start'])
        self.assertEqual((self.items[1].start,self.items[1].end),(1260,2340))
        edit = clean.build(self.parts,self.t,self.items)
        self.assertEqual(edit.cues,[[200,880,'We use resin.'],[1200,1700,'we cast.']])
        self.assertEqual(edit.speakers,['A','B'])
        self.assertEqual(edit.parts[-1].end,2250)
        self.assertEqual(edit.parts[-1].start-edit.parts[-1].clip.start,3250)
        self.assertEqual(self.t.cues[0][-1],'We um, use resin.')

    def test_only_checked_and_preserve_heads(self):
        edit = clean.build(self.parts,self.t,self.items[:1])
        self.assertEqual(edit.ranges,[(0,420,0),(420,3780,640)])
        self.assertEqual(edit.cues[-1],[2280,3230,'We we ca- cast.'])
        self.assertEqual(clean.build(self.parts,self.t,[]).cues,self.t.cues)
        with self.assertRaises(ValueError): clean.build(self.parts,self.t,self.items*2)

    def test_whole_line_and_exact_words(self):
        t = replace(self.t,cues=[[0,300,'Um.'],[300,600,'Umbrella.']],speakers=['A','B'])
        items = clean.candidates(t,dict(words=[[0,300,' Um.'],[300,600,' Umbrella.']],quiet=[]))
        self.assertEqual(len(items),1)
        self.assertEqual(clean.build(self.parts,t,items).cues,[[0,300,'Umbrella.']])
        self.assertEqual(clean.candidates(replace(t,missing=1),self.timing),[])
        self.assertFalse(clean.candidates(replace(t,cues=[[0,300,'Correction']]),
                                         dict(words=[[0,300,' Um.']],quiet=[])))

    def test_measure_stereo_and_chunk_boundaries(self):
        audio = bytes(800*192)+b'\0\0\x20\x20'*960+bytes(780*192)
        quiet = []
        self.assertEqual(b''.join(clean.measure([audio[:33],audio[33:]],quiet)),audio)
        self.assertEqual(quiet,[[0,800]])

    def test_recognize_and_repeat(self):
        class Model:
            def transcribe(self,*args,**kwargs):
                return [Obj(words=[Obj(start=i*.2,end=(i+1)*.2,word=w)
                        for i,w in enumerate([' I',' mean',' I',' mean',' it.'])])],None
        timing = {}
        cues = cut_speech.recognize(Model(),[b'\x20\x20'*96000],1000,'en',lambda *_:None,timing)
        t = replace(self.t,cues=cues,speakers=['B'])
        items = clean.candidates(t,timing)
        self.assertEqual(len(items),1)
        self.assertEqual(clean.build(self.parts,t,items).cues,[[0,600,'I mean it.']])

    def test_saved_checks(self):
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        rev = cut_projects.save(f.root,'Test',f.state)
        source = lib.key(lib.Sequence(f.state.bundle,lib.assembly(f.state)).rows,None)
        args = f.root,rev,source,'en',0,self.t.cues,self.t.speakers
        t = lib.save(*args,None,self.timing)
        self.assertEqual(clean.evidence(f.root,t.id),self.timing)
        key = f.root,rev.project,source,t,'Trim',self.items[1:3],self.timing
        clean.save(*key)
        checks = clean.history(f.root,t.id)[0][-1]
        self.assertEqual(clean.restore(checks,self.items),[1,2])
        other = lib.save(*args,t.id,t.id)
        self.assertEqual(clean.evidence(f.root,other.id),self.timing)
        self.assertEqual(len(clean.history(f.root,other.id)),1)
        with self.assertRaises(ValueError): clean.save(*key)
