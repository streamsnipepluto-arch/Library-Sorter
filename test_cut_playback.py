"""Known source trims, PCM lengths and output-driven cut playback."""
from dataclasses import replace
from pathlib import Path
import os
import tempfile
import unittest

import audio_review
import cut_playback
import rough_cut
import shoot_alignment
import sorter
from test_camera_angles import fixture
from test_audio_review import make_clip


def example(root):
    bundle,_ = fixture(root)
    g = bundle.groups[1]
    c = g.clips[0]
    make_clip(c.path)
    g = replace(g,clips=(replace(c,sig=sorter.stamp(c.path),duration=3),))
    bundle = replace(bundle,groups=(bundle.groups[0],g))
    a,b = shoot_alignment.align(bundle).clips
    parts = [rough_cut.Part(500,700,a,'Manual'),rough_cut.Part(700,900,a,'Manual'),
             rough_cut.Part(900,1000,None,'Manual gap'),rough_cut.Part(1000,1300,b,'Manual'),
             rough_cut.Part(1300,1500,None,'Review')]
    return bundle,parts


class Playback(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        self.bundle,self.parts = example(Path(temp.name))
        self.seq = cut_playback.Sequence(self.bundle,self.parts)

    def test_half_open_and_trim(self):
        self.assertEqual(self.seq.starts,[0,400,500,800])
        self.assertEqual(self.seq.locate(0)[2],500)
        self.assertEqual(self.seq.locate(399)[2],899)
        self.assertIsNone(self.seq.locate(400)[1]['item'])
        self.assertEqual(self.seq.locate(500)[2],1000)
        self.assertEqual(self.seq.locate(777)[2],1277)
        self.assertEqual(self.seq.locate(self.seq.duration)[1]['label'],'Review')

    def test_silence_and_seek(self):
        notes = []
        pcm = b''.join(cut_playback.soundtrack(self.seq.rows,0,notes.append))
        self.assertEqual(notes,[0])
        self.assertEqual(len(pcm),192000)
        self.assertFalse(any(pcm[:500*192]))
        self.assertTrue(any(pcm[500*192:800*192]))
        self.assertFalse(any(pcm[800*192:]))
        tail = b''.join(cut_playback.soundtrack(self.seq.rows,620,notes.append))
        self.assertEqual(tail,pcm[620*192:])

    def test_stale_source_silent(self):
        self.parts[3].clip.path.write_bytes(b'changed')
        notes = []
        pcm = b''.join(cut_playback.soundtrack(self.seq.rows,500,notes.append))
        self.assertEqual(notes,[500])
        self.assertEqual(pcm,bytes(500*192))

    def test_audio_clock(self):
        import miniaudio as ma
        marks = []
        audio_review.play(cut_playback.soundtrack(self.seq.rows,370,lambda _:None),
                          370,self.seq.duration,marks.append,[ma.Backend.NULL])
        self.assertEqual(marks,sorted(set(marks)))
        self.assertGreaterEqual(marks[0],370)
        self.assertEqual(marks[-1],1000)

    def master(self):
        import wave,cut_mix
        from array import array
        path = self.parts[0].clip.path.parent/'master.wav'
        with wave.open(str(path),'wb') as f:
            f.setparams((2,2,48000,0,'NONE','NONE'))
            f.writeframes(array('h',(i//96+10000 for i in range(96000))).tobytes())
        return path,dict(item=cut_mix.source(path),offset=0,master=0,camera=-61)

    def test_master_continuous(self):
        import cut_mix
        from array import array
        path,settings = self.master()
        def render(start,**kw):
            return b''.join(cut_mix.mix(self.seq.rows,start,dict(settings,**kw),self.fail,self.fail))
        result = render(0)
        self.assertEqual(len(result),192000)
        self.assertEqual(list(array('h',result)[::96]),list(range(10000,11000)))
        self.assertEqual(render(490),result[490*192:])
        self.assertEqual(render(0,offset=80),bytes(80*192)+result[:-80*192])
        self.assertEqual(render(0,offset=-80),result[80*192:]+bytes(80*192))
        self.assertEqual(render(980,offset=-80),bytes(20*192))
        self.assertRaises(ValueError,render,0,offset=1100)

    def test_mix_and_overload(self):
        import cut_mix
        from array import array
        path,settings = self.master()
        levels = []
        def render(**kw):
            return array('h',b''.join(cut_mix.mix(self.seq.rows,500,dict(settings,**kw),
                                                  self.fail,lambda:levels.append(True))))
        cam = render(master=-61,camera=0)
        both = render(master=-6,camera=-12)
        self.assertTrue(any(cam))
        for i in (0,189,8950,19001,32000):
            self.assertEqual(both[i],round((10500+i//96)*10**(-6/20)+cam[i]*10**(-12/20)))
        self.assertFalse(levels)
        self.assertEqual(max(render(master=12)),32767)
        self.assertEqual(levels,[True])

    def test_wav_publication(self):
        import wave,cut_mix,duplicates
        from threading import Event
        src,settings = self.master()
        dest = src.with_name('mix.wav')
        stop = Event()
        def export(): return cut_mix.export(dest,self.seq.rows,settings,lambda _:None,stop)
        stop.set()
        self.assertRaises(duplicates.Cancelled,export)
        self.assertFalse(dest.exists())
        stop.clear()
        self.assertFalse(export())
        with wave.open(str(dest)) as f:
            self.assertEqual(f.getparams()[:4],(2,2,48000,48000))
        self.assertRaises(FileExistsError,export)
        dest.unlink()
        src.write_bytes(b'changed')
        self.assertRaises(ValueError,export)
        self.assertFalse(dest.exists())

    def test_master_sync_recorded_camera(self):
        import numpy as np
        import cut_mix,master_sync,wave
        from threading import Event
        camera = self.parts[3].clip.path
        data = np.random.default_rng(44).normal(0,4000,144000).astype('int16')
        make_clip(camera,signal=data)
        path = camera.with_name('recorder.wav')
        with wave.open(str(path),'wb') as f:
            f.setparams((1,2,48000,0,'NONE','NONE'))
            f.writeframes(bytes(12000*2)+data.tobytes())
        settings = dict(item=cut_mix.source(path),offset=0,master=0,camera=-61)
        row = dict(item=cut_mix.source(camera),start=0,end=2500,trim=300)
        result = master_sync.analyze([row],settings,str,Event())
        self.assertEqual((result['offset'],result['ppm']),(-550,0))
        stop = Event()
        stop.set()
        import duplicates
        self.assertRaises(duplicates.Cancelled,master_sync.analyze,[row],settings,str,stop)

    def test_master_clock_and_seek(self):
        import numpy as np
        import cut_mix,master_sync,wave
        from threading import Event
        root = self.parts[0].clip.path.parent
        def save(name,data):
            path = root/name
            with wave.open(str(path),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','NONE'))
                f.writeframes(data.astype('int16').tobytes())
            return cut_mix.source(path)
        x = np.arange(48*8000)
        ref = np.random.default_rng(234).normal(0,4100,len(x))
        rec = np.interp((x-333*8)/.9998,x,ref,left=0,right=0)
        item = save('reference.wav',ref)
        rows = [dict(item=item,start=0,end=48000,trim=0)]
        mix = dict(item=save('external.wav',rec),master=0,camera=-61,offset=0)
        result = master_sync.analyze(rows,mix,str,Event())
        self.assertEqual(result['offset'],-333)
        self.assertAlmostEqual(result['ppm'],200,delta=8)
        mix.update(offset=result['offset'],ppm=result['ppm'])
        def render(t): return b''.join(cut_mix.bed(mix,t,48000))
        tail = render(44000)
        self.assertEqual(len(tail),4000*192)
        self.assertEqual(render(44567),tail[567*192:])
        self.assertFalse(any(tail[-300*192:]))
        self.assertRaises(ValueError,master_sync.analyze,rows,
                          dict(mix,item=save('silent.wav',np.zeros_like(ref))),str,Event())

    def test_sync_outliers_and_limits(self):
        import master_sync,cut_mix
        _,mix = self.master()
        for ppm in (-175,125):
            pts = [(t,350+t*ppm/1e6,.9) for t in range(0,100001,10000)]
            hit = master_sync.fit(pts+[(34000,-330,.99)],105000)
            self.assertEqual((hit['offset'],hit['ppm']),(350,ppm))
        for pts in [[],[(0,0,.9),(5000,50,.9)],[(t,t*.001,.9) for t in range(0,100001,10000)]]:
            self.assertRaises(ValueError,master_sync.fit,pts,105000)
        for v in (501,True,float('nan')):
            self.assertRaises(ValueError,cut_mix.validate,dict(mix,ppm=v))

    def test_dialogue_noise_rumble_and_level(self):
        import numpy as np
        import dialogue,cut_mix
        t = np.arange(96000)/48000
        def process(x):
            raw = np.column_stack((x,-x)).astype('int16').tobytes()
            data = b''.join(dialogue.process(cut_mix.blocks([raw]),cut_mix.zeros(2000),1,0,'Dialogue',0))
            out = np.frombuffer(data,'int16').reshape(-1,2).astype(float)
            self.assertTrue(np.array_equal(out[:,0],-out[:,1]))
            return out[:,0]
        noise = np.random.default_rng(474).normal(0,200,len(t))
        self.assertLess(process(noise).std(),noise.std()*.7)
        rumble = 4000*np.sin(2*np.pi*30*t)
        self.assertLess(process(rumble).std(),rumble.std()*.12)
        voice = np.where(t<1,2000,15000)*np.sin(2*np.pi*480*t)
        leveled = process(voice)
        self.assertGreater(leveled[12000:36000].std(),voice[12000:36000].std()*1.5)
        self.assertLess(leveled[-36000:-12000].std(),voice[-36000:-12000].std()*.7)
        self.assertFalse(process(t*0).any())

    def test_dialogue_limiter_and_preview(self):
        import cut_mix,dialogue,numpy as np,wave
        from threading import Event
        path,settings = self.master()
        with wave.open(str(path),'wb') as f:
            f.setparams((2,2,48000,0,'NONE','NONE'))
            data = np.random.default_rng(475).normal(0,8000,(48000,2)).astype('int16')
            data[23999:24001] = 32000
            f.writeframes(data.tobytes())
        settings.update(item=cut_mix.source(path),master=12,camera=6,profile='Dialogue')
        def render(at):
            return b''.join(cut_mix.mix(self.seq.rows,at,settings,lambda _:None,self.fail))
        full = render(0)
        self.assertEqual(len(full),192000)
        self.assertEqual(abs(np.frombuffer(full,'int16').astype(float)).max(),dialogue.CEILING)
        for t in (0,405,515,999):
            self.assertEqual(render(t),full[t*192:])
        path_out = path.with_name('dialogue.wav')
        cut_mix.export(path_out,self.seq.rows,settings,str,Event())
        with wave.open(str(path_out)) as f:
            self.assertEqual(f.readframes(48000),full)
        self.assertRaises(ValueError,cut_mix.validate,dict(settings,profile='invalid'))

    def test_dialogue_streaming_seek(self):
        import numpy as np,cut_mix,dialogue
        raw = np.random.default_rng(481).normal(0,3000,(48*3207,2)).astype('int16').tobytes()
        def render(at):
            origin = max(0,(at//500-1)*500)
            return b''.join(dialogue.process(cut_mix.blocks([raw[origin*192:]]),
                cut_mix.zeros(3207-origin),1,0,'Wind reduction',(at-origin)*48))
        full = render(0)
        self.assertEqual(len(full),len(raw))
        self.assertEqual(render(1827),full[1827*192:])
        self.assertEqual(render(3101),full[3101*192:])
