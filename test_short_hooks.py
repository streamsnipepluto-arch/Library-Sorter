import unittest
from types import SimpleNamespace
import short_hooks
import cut_shorts


def options(texts,skip=()):
    record = SimpleNamespace(cues=[[i*1500,i*1500+1200,t] for i,t in enumerate(texts)],
                             speakers=['Host']*len(texts))
    lines = tuple(i for i in range(len(texts)) if i not in skip)
    draft = cut_shorts.Draft(lines,'Demo','Excerpt',1200*len(lines),0)
    return short_hooks.propose(record,draft)


class Hooks(unittest.TestCase):
    def test_reveal_and_pacing(self):
        result = options(['We are back.','Extra line.','Mix the resin.','The finished helmet.'],[1])
        self.assertEqual(result[0].lines,(0,2,3))
        self.assertEqual(result[1].kind,'Reveal')
        self.assertEqual(result[1].lines,(3,0,2))
        self.assertTrue(all(sorted(v.lines)==[0,2,3] for v in result))

    def test_question_and_reply(self):
        result = options(['First, sculpt the clay.','Why silicone?','Because it bends.','A fine detail.'])
        self.assertEqual(result[1].lines,(1,2,0,3))
        self.assertEqual(result[1].duration,2400)
        self.assertTrue(all(v.lines[0]!=2 for v in result))

    def test_dependent_or_incomplete(self):
        self.assertEqual(len(options(['Our first build.','Then we paint.','Unfinished'])),1)
        self.assertEqual(len(options(['Why silicone?','Because it bends.'])),1)

    def test_diversity_and_limit(self):
        versions = options(['Today we build.']+[f'Mix batch {i}.' for i in range(10)]+['Our goal is light weight.'])
        self.assertEqual(len(versions),6)
        self.assertEqual(versions[2].kind,'Goal')
        self.assertEqual(len({v.lines for v in versions}),6)
