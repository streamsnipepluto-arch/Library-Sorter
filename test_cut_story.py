"""Deterministic narrative planning and integration with saved dialogue edits."""
import unittest
import cut_story as story
import cut_projects
import test_cut_projects
import dialogue_edit
import transcript_library as lib


def record(texts,speakers=None):
    cues = [[i*1500,i*1500+1200,text] for i,text in enumerate(texts)]
    return lib.Transcript(1,'en',0,cues,speakers or ['Host']*len(cues))


def draft(t,*args):
    sections = story.propose(t,*args)
    return story.flatten(sections,{r.lines for r in sections if r.include})


class Story(unittest.TestCase):
    def test_sequence_and_source_order(self):
        t = record(['Thanks for watching!','Pour the resin.','The goal is a thin shell.',
                    'Here is the final result.','Welcome back.','Because we need even coverage.'])
        self.assertEqual(draft(t),[4,2,1,5,3,0])
        self.assertEqual(draft(t,0,True),list(range(6)))
        self.assertEqual(t.cues[0][-1],'Thanks for watching!')

    def test_question_reply_and_continuation(self):
        t = record(['Why are we','using silicone?','Because the surface','picks up fine details.','All done.'],
                   ['Host','Host','Artist','Artist','Host'])
        first = story.propose(t)[0]
        self.assertEqual((first.role,first.lines,first.duration),('Q&A',(0,1,2,3),4800))
        self.assertEqual(draft(t,4),[4])
        self.assertEqual(draft(t,5),[0,1,2,3])

    def test_unanswered_question(self):
        t = record(['What happens next?','Thanks for watching.'])
        self.assertEqual(draft(t),[1])
        t.cues[1] = [6000,7000,'An unrelated comment.']
        self.assertEqual(draft(t),[1])

    def test_repetition_preserves_other_speaker(self):
        t = record(['Take 3.','Mix the two colors well.','Mix the two colors well!',
                    'Mix the two colors well.','Uh.'],['A','A','A','B','B'])
        self.assertEqual(draft(t),[1,3])
        sections = story.propose(t)
        self.assertEqual(len(story.flatten(sections,{s.lines for s in sections})),5)

    def test_duration_budget(self):
        t = record(['Welcome back.','Our goal is a lightweight helmet.','Mix the resin.',
                    'Here is the finished helmet.','Thanks for watching!'])
        self.assertEqual(draft(t,1),[])
        self.assertEqual(draft(t,4),[0,2,3])
        for seconds in range(1,8):
            selected = draft(t,seconds)
            self.assertLessEqual(1200*len(selected),seconds*1000)
            self.assertEqual(selected,draft(t,seconds))
        with self.assertRaises(ValueError): draft(t,-1)

    def test_empty_and_unicode(self):
        self.assertEqual(draft(record([])),[])
        self.assertEqual(draft(record(['你好。','Café déjà vu.','こんにちは。'])),[0,1,2])

    def test_save_reopen_and_preserve_source(self):
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        state = f.state
        rev = cut_projects.save(f.root,'Studio',state)
        parts = lib.assembly(state)
        key = f.root,rev.project,lib.key(lib.Sequence(state.bundle,parts).rows,None)
        t = record(['Next, pour the resin.','Welcome back.','Take one.','The final result.'])
        saved = lib.save(f.root,rev,key[-1],'en',0,t.cues,t.speakers,None)
        dialogue_edit.save(*key,saved,parts,'Story',draft(saved))
        order = dialogue_edit.load(*key,dialogue_edit.history(*key)[0][0],saved)
        self.assertEqual(order,[1,0,3])
        edit = dialogue_edit.assemble(parts,saved,order)
        self.assertEqual(edit.ranges,[(0,1200,1500),(1200,2400,0),(2400,3600,4500)])
        self.assertEqual(lib.latest(*key),saved)
