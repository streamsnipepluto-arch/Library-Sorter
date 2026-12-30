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


class Reframing(unittest.TestCase):
    def test_lock_loss_cut_and_interpolation(self):
        import subject_track as track
        face = [(.16,.45,.06)]
        points = track.follow([(0,face,[],True),(200,[(.22,.45,.05),(.9,.45,.1)],[],False),
                               (400,[],[],False),(1000,[],[],False),(1200,[(.89,.5,.03)],[],True)])
        self.assertLess(track.at(points,100)[0],.22)
        self.assertGreater(track.at(points,100)[0],.16)
        self.assertEqual(points[2][3],'Hold')
        self.assertEqual(points[3][3],'Center')
        self.assertEqual(track.at(points,1199)[0],points[3][1])
        self.assertEqual(track.at(points,1200)[0],.89)

    def test_crop_bounds(self):
        import subject_track as track
        for w,h in [(1920,1080),(400,1200),(720,1280)]:
            for p in [(0,0),(.5,.5),(1,1)]:
                x,y,u,v = track.box(w,h,p)
                self.assertTrue(0<=x<u<=w and 0<=y<v<=h)
                self.assertAlmostEqual((u-x)/(v-y),9/16)

    def test_motion(self):
        import subject_track as track
        import numpy as np
        previous = None
        samples = []
        for i in range(11):
            gray = np.zeros((240,400),dtype=np.uint8)
            gray[80:145,40+i*25:100+i*25] = 255
            moves,cut = track.motion(previous,gray) if i else ([],True)
            samples.append((i*200,[],moves,cut))
            previous = gray
        points = track.follow(samples)
        self.assertLess(points[0][1],.3)
        self.assertGreater(points[-1][1],.65)
        self.assertAlmostEqual(track.at(points,2100)[0],.83125,delta=.04)
        self.assertEqual(track.motion(previous,255-previous),([],True))

    def test_tracked_video(self):
        import subject_track as track
        import av
        x = test_cut_playback.Playback()
        x.setUp()
        self.addCleanup(x.doCleanups)
        parts = [rough_cut.Part(1050,1550,x.parts[3].clip,'Manual')]
        rows = cut_playback.Sequence(x.bundle,parts).rows
        paths = track.analyze(rows,lambda _:None)
        self.assertEqual(len(paths[0]),3)
        self.assertEqual(paths[0][0][3],'Center')
        with TemporaryDirectory(dir=Path.home()) as tmp:
            dest = Path(tmp)/'tracked.mp4'
            short_render.encode(dest,dict(rows=rows,audio=rows,framing=track.TRACK,paths=paths),lambda _:None)
            with av.open(str(dest)) as result:
                self.assertEqual(sum(1 for _ in result.decode(video=0)),15)


class DynamicCaptions(unittest.TestCase):
    def test_remap_and_cleanup(self):
        import dialogue_edit,dynamic_captions
        edit = dialogue_edit.Edit([],[[0,500,'Finish.'],[500,1150,'We build.']],[],
                                  [(0,500,2000),(500,800,100),(800,1150,700)])
        timing = dict(words=[[100,400,' We'],[400,700,' um'],[700,1050,' build.'],[2000,2500,' Finish.']])
        words,estimated = dynamic_captions.plan(edit,timing)
        self.assertEqual(estimated,0)
        self.assertEqual(words,[[0,500,'Finish.',0],[500,800,'We',1],[800,1150,'build.',1]])
        edit.cues[1][2] = 'New words.'
        words,estimated = dynamic_captions.plan(edit,timing)
        self.assertEqual(estimated,1)
        self.assertEqual(words[-1][1],1150)
        self.assertEqual(words[-1][2],'words.')

    def test_painted_frames(self):
        from PySide6.QtGui import QGuiApplication
        import dynamic_captions as captions
        from PIL import Image
        app = QGuiApplication.instance() or QGuiApplication(['test','-platform','offscreen'])
        for style in captions.STYLES[1:]:
            overlay = captions.Overlay([[100,300,'The',0],[300,600,'reveal',0]],style,'Lower')
            self.assertIsNone(overlay.get(99))
            self.assertIsNone(overlay.get(600))
            first = Image.new('RGB',(1080,1920))
            second = first.copy()
            overlay.burn(first,120)
            overlay.burn(second,310)
            x,y,u,v = first.getbbox()
            self.assertTrue(x>=80 and u<=1000 and y>1000 and v<1650)
            self.assertEqual(first.tobytes()==second.tobytes(),style=='Subtitles')

    def test_captioned_mp4(self):
        import av
        x = test_cut_playback.Playback()
        x.setUp()
        self.addCleanup(x.doCleanups)
        parts = [rough_cut.Part(1050,1550,x.parts[3].clip,'Manual')]
        rows = cut_playback.Sequence(x.bundle,parts).rows
        spec = dict(words=[[0,200,'Hello',0]],style='Highlight',position='Upper')
        with TemporaryDirectory(dir=Path.home()) as tmp:
            dest = Path(tmp)/'captioned.mp4'
            short_render.encode(dest,dict(rows=rows,audio=rows,framing=short_render.FIT,captions=spec),lambda _:None)
            with av.open(str(dest)) as result:
                peaks = [f.to_image().crop((250,380,830,535)).convert('L').getextrema()[1]
                         for f in result.decode(video=0)]
                self.assertEqual(len(peaks),15)
                self.assertGreater(min(peaks[:6]),220)
                self.assertLess(max(peaks[6:]),30)


class Pacing(unittest.TestCase):
    def sample(self,text='A clean edge is the goal.'):
        import short_pacing as pace
        t = record(['Watch how we cast this helmet.', 'The goal is a clean edge.',text,
                    'First, mix the resin.', 'Here is the finished helmet.'])
        draft = cut_shorts.propose(t,count=1)[0]
        return draft,pace.analyze(t,draft)

    def test_repeat_and_payoff(self):
        import short_pacing as pace
        draft,beats = self.sample()
        keep = pace.suggest(beats)
        self.assertEqual(keep,{0,1,3,4})
        self.assertEqual(pace.revised(draft,beats,keep).lines,(0,1,3,4))
        self.assertEqual(pace.summary(beats,keep)[2:],(0,3600))
        self.assertEqual(draft.lines,(0,1,2,3,4))
        self.assertRaises(ValueError,pace.revised,draft,beats,{4})

    def test_protect_correction(self):
        import short_pacing as pace
        for text in ['A clean edge is not the goal.', 'A clean edge is goal 2.']:
            draft,beats = self.sample(text)
            self.assertIn(2,pace.suggest(beats,True))

    def test_tight_and_linked_answers(self):
        import short_pacing as pace
        t = record(['Why silicone?', 'Because it bends.', 'A little later.', 'Here is the final result.'])
        t.cues[2][:2] = [3000,6200]
        t.cues[3][:2] = [6300,9900]
        draft = cut_shorts.propose(t,count=1)[0]
        beats = pace.analyze(t,draft)
        self.assertEqual(beats[0].lines,(0,1))
        self.assertEqual(pace.suggest(beats),{0,1,2})
        self.assertEqual(pace.suggest(beats,True),{0,2})
        self.assertEqual(pace.revised(draft,beats,{0,2}).lines,(0,1,3))
