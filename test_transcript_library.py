"""Reopen, search, correct and restore transcripts without media or model downloads."""
from dataclasses import replace
import unittest
import test_cut_projects
import cut_projects as cuts
import transcript_library as lib


class Library(unittest.TestCase):
    def setUp(self):
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root,self.state = fixture.root,fixture.state
        self.rev = cuts.save(self.root,'Comic Con',self.state)
        self.rows = lib.Sequence(self.state.bundle,lib.assembly(self.state)).rows
        self.source = lib.key(self.rows,None)
        self.cues = [[0,700,'Paint the'],[810,1200,'Café sign.'],[1600,2200,'Take 2.']]
        self.speakers = ['Logan','Logan','Guest']

    def store(self,expected=None):
        return lib.save(self.root,self.rev,self.source,'en',0,self.cues,self.speakers,expected)

    def test_offline_phrase_and_speaker(self):
        self.assertEqual(lib.search(self.root),[])
        r = self.store()
        self.assertEqual(lib.latest(self.root,self.rev.project,self.source),r)
        self.assertEqual(lib.search(self.root,'THE    CAFÉ','logan')[0][:5],
                         ('Paint the Café sign.','Logan','Comic Con',1,0))
        self.assertEqual(lib.search(self.root,'take','Guest')[0][4],1600)
        self.assertEqual(lib.search(self.root,'paint','Guest'),[])
        self.assertEqual(lib.search(self.root,'_%'),[])
        self.assertEqual(lib.search(self.root,'','Logan',1,1)[0][4],810)

    def test_correction_history_and_conflict(self):
        original = self.store()
        self.cues[1][2] = 'helmet.'
        edited = self.store(original.id)
        self.assertRaises(ValueError,self.store,original.id)
        self.assertEqual(lib.search(self.root,'sign'),[])
        self.assertEqual(len(lib.search(self.root,'helmet')),1)
        self.assertEqual(lib.latest(self.root,self.rev.project,self.source,edited.id),original)
        self.assertEqual([x[0] for x in lib.versions(self.root,self.rev.project,self.source)],[edited.id,original.id])

    def test_edit_and_project_isolation(self):
        r = self.store()
        other = cuts.save(self.root,'Another shoot',self.state)
        self.assertIsNone(lib.latest(self.root,other.project,self.source))
        lib.save(self.root,other,self.source,'en',0,self.cues,self.speakers,None)
        self.assertEqual(len(lib.search(self.root,'take')),2)
        rev = cuts.save(self.root,'Comic Con',replace(self.state,selected=0),self.rev)
        self.assertEqual(lib.latest(self.root,rev.project,self.source),r)
        for changed in (lib.key(self.rows,{'offset':20}),lib.key(self.rows[1:],None)):
            self.assertIsNone(lib.latest(self.root,rev.project,changed))
            self.assertRaises(ValueError,lib.save,self.root,rev,changed,'en',0,self.cues,self.speakers,None)

    def test_reject_overlapping_times(self):
        self.cues[1][0] = 400
        self.assertRaises(ValueError,self.store)
        self.assertEqual(lib.search(self.root),[])
