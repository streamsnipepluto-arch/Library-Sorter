"""Audio shape, fixed clocks, safe camera alternatives and saved choices."""
from array import array
from dataclasses import replace
from threading import Event
import unittest
import wave

import cut_mix
import cut_playback
import cut_projects as projects
import cut_transitions as tr
import dialogue_cleanup
import dialogue_edit
import test_cut_playback
import test_cut_projects
import transcript_library as lib


class Transitions(unittest.TestCase):
    def test_stereo_crossfade_preserves_duration_and_edges(self):
        raw = (array('h',[16000,-9000])*480+array('h',[-16000,7000])*480).tobytes()
        out = b''.join(tr.smooth((raw[i:i+71] for i in range(0,len(raw),71)),0,0,[(10,4)]))
        self.assertEqual(len(out),len(raw))
        self.assertEqual(out[:6*192],raw[:6*192])
        self.assertEqual(out[14*192:],raw[14*192:])
        samples = array('h',out)
        for ch in (0,1):
            track = samples[ch::2]
            self.assertLess(max(abs(a-b) for a,b in zip(track,track[1:])),150)
        self.assertEqual(tr.blend(bytes(8*192)),bytes(8*192))
        self.assertEqual(b''.join(tr.smooth([raw],0,0,[])),raw)

    def test_invalid_or_truncated_fade(self):
        for fades in [[(5,9)],[(2,1),(3,1)],[(9,2)]]:
            with self.assertRaises(ValueError):
                list(tr.smooth([bytes(10*192)],0,0,fades))

    def test_seek_camera_and_master_wav(self):
        f = test_cut_playback.Playback()
        f.setUp()
        self.addCleanup(f.doCleanups)
        path,mix = f.master()
        t = lib.Transcript(1,'en',0,[[0,200,'A'],[500,790,'B']],['',''])
        edit = dialogue_edit.assemble(f.parts,t,[1,0])
        rows = cut_playback.Sequence(f.bundle,edit.parts).rows
        fades = [(290,8)]
        for i,settings in enumerate([None,dict(mix,dialogue_ranges=edit.ranges,ppm=40)]):
            def render(start):
                return b''.join(cut_mix.render(rows,start,settings,lambda _:None,self.fail,fades))
            full = render(0)
            self.assertEqual(len(full),490*192)
            for at in [282,287,290,291,298]:
                self.assertEqual(render(at),full[at*192:])
            dst = path.with_name(f'check-{i}.wav')
            cut_mix.export(dst,rows,settings,lambda _:None,Event(),fades)
            with wave.open(str(dst),'rb') as sound:
                self.assertEqual(sound.readframes(sound.getnframes()),full)

    def fixture(self):
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        state = f.state
        state.edits[0] = state.cache[0].window.clips[0]
        parts = lib.assembly(state)
        record = lib.Transcript(1,'en',0,[[500,2000,'A'],[2400,4000,'B']],['A','B'])
        return f,state,record,parts

    def test_cover_uses_calibrated_source_and_leaves_audio_alone(self):
        _,state,t,parts = self.fixture()
        edit = dialogue_edit.assemble(parts,t,[0,1])
        join, = tr.joins(edit,state,'Auto')
        self.assertEqual((join.at,join.before,join.after,join.radius),(1500,2000,2400,4))
        self.assertEqual(join.clip.track,1)
        alt = tr.apply(edit,[join],[join.key])
        self.assertEqual(alt.audio_parts,edit.parts)
        self.assertEqual(alt.cues,edit.cues)
        self.assertEqual(alt.parts[1].start-alt.parts[1].clip.start,2400-state.cache[0].window.clips[1].start)
        self.assertEqual(alt.parts[-1].end,edit.parts[-1].end)
        self.assertEqual(edit.parts[1].clip.track,0)
        state.cache[0].rows[1]['score'] = 35
        self.assertIsNone(tr.joins(edit,state,'Off')[0].clip)

    def test_contiguous_skipped_and_short_ranges_capped(self):
        _,state,t,parts = self.fixture()
        t = replace(t,cues=[[0,10,'A'],[10,30,'B'],[60,64,'C']],speakers=['']*3)
        edit = dialogue_edit.assemble(parts,t,[0,1,2])
        point, = tr.joins(edit,state,'16 ms')
        self.assertEqual((point.radius,point.at,point.clip),(2,30,None))
        self.assertFalse(tr.apply(edit,tr.joins(edit,state,'Off'),[]).fades)

    def test_restore_and_legacy(self):
        f,state,t,parts = self.fixture()
        rev = projects.save(f.root,'Studio',state)
        key = f.root,rev.project,lib.key(lib.Sequence(state.bundle,parts).rows,None)
        record = lib.save(f.root,rev,key[-1],'en',0,t.cues,t.speakers,None)
        prefs = dict(mode='4 ms',angles=['2000/2400/1'])
        out = {}
        for options in [prefs,None]:
            dialogue_edit.save(*key,record,parts,'Edit',[0,1],options)
            n = dialogue_edit.history(*key)[0][0]
            self.assertEqual(dialogue_edit.load(*key,n,record,out),[0,1])
            self.assertEqual(out,options or {})
            selections = [dialogue_cleanup.Suggestion(2000,2400,'Silence',1,'gap')]
            dialogue_cleanup.save(*key,record,'Plan',selections,{},options)
            checks = dialogue_cleanup.history(f.root,record.id)[0][-1]
            self.assertEqual(dialogue_cleanup.restore(checks,selections,out),[0])
            self.assertEqual(out,options or {})
