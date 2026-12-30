import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import cut_shorts
import cut_playback
import rough_cut
import short_render
import test_cut_playback
from test_cut_story import record


class Shorts(unittest.TestCase):
    def test_questions_and_separate_topics(self):
        t = record(['Why silicone?', 'Because it bends.', 'Here is the final result.',
                    'Why resin?', 'Because it cures quickly.', 'Here is the finished helmet.'])
        drafts = cut_shorts.propose(t)
        self.assertEqual(len(drafts),2)
        self.assertEqual({d.lines[:2] for d in drafts},{(0,1),(3,4)})
        self.assertFalse(set(drafts[0].lines).intersection(drafts[1].lines))
        self.assertEqual(drafts,cut_shorts.propose(t))
        self.assertEqual(len(cut_shorts.propose(t,count=1)),1)

    def test_limits(self):
        t = record(['Why silicone?', 'Because it bends.'])
        t.cues[1][1] = 16000
        self.assertFalse(cut_shorts.propose(t,15))
        self.assertEqual(cut_shorts.propose(t,30)[0].duration,15700)
        self.assertRaises(ValueError,cut_shorts.propose,t,30,11)
        self.assertRaises(ValueError,cut_shorts.propose,t,120)

    def test_gaps_and_limits(self):
        for row in [dict(end=91000),dict(end=500,item=None),dict(start=1,end=2,item=True)]:
            self.assertRaises(ValueError,short_render.encode,None,dict(rows=[row]),print)

    def test_portrait_export(self):
        import av
        x = test_cut_playback.Playback()
        x.setUp()
        self.addCleanup(x.doCleanups)
        clip = x.parts[3].clip
        rows = cut_playback.Sequence(x.bundle,[rough_cut.Part(1050,1550,clip,'Manual')]).rows
        with TemporaryDirectory(dir=Path.home()) as tmp:
            path = Path(tmp)/'test.mp4'
            short_render.encode(path,dict(rows=rows,audio=rows,framing=short_render.CROP),print)
            with av.open(str(path)) as a:
                self.assertEqual(a.streams.audio[0].name,'aac')
                stream = a.streams.video[0]
                self.assertEqual((stream.name,stream.width,stream.height),('h264',1080,1920))
                self.assertEqual(sum(1 for f in a.decode(video=0)),15)
            dest = path.with_name('existing.mp4')
            dest.write_bytes(b'original')
            self.assertRaises(OSError,short_render.publish,path,dest)
            self.assertEqual(dest.read_bytes(),b'original')
