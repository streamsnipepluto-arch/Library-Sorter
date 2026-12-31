"""Delivery grouping, cancellation and actual portrait encoder output."""
import csv
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import short_batch as batch


def profiles():
    return [(name,batch.MODES[0],'Off',position)
            for name,position in zip(batch.TARGETS,('Upper','Lower','Middle'))]


class Batches(unittest.TestCase):
    def test_shared_and_separate(self):
        selections = [('A/B?',(0,1)),('Repeat',(0,1)),('A/B?',(1,0))]
        plan = batch.plan(selections,profiles())
        self.assertEqual(len(plan),2)
        self.assertEqual(plan[0].targets,batch.TARGETS)
        changed = profiles()
        changed[-1] = ('TikTok',batch.MODES[0],'Highlight','Lower')
        split = batch.plan(selections,changed)
        self.assertEqual(len(split),4)
        self.assertEqual(len({j.stem for j in split}),4)
        self.assertFalse(any('/' in j.stem for j in split))
        self.assertFalse(batch.plan(selections,[]))

    def test_cancel_and_preserve(self):
        import sorter
        jobs = batch.plan([('First',(0,)),('Second',(1,))],profiles())
        def prepare(lines):
            return SimpleNamespace(cues=[[0,500,'Hi']],ranges=[]),dict(rows=[dict(end=500)]),None
        def worker(req,msg):
            Path(req['staged']).write_bytes(b'fixture')
            return None if msg.startswith('Rendering   2') else dict(peaks=True)
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            folder = Path(tmp)
            root = batch.start(folder)
            self.assertNotEqual(root,batch.start(folder))
            self.assertEqual(batch.run(root,jobs,prepare,worker),(1,1))
            self.assertEqual(len(list(root.iterdir())),4)
            self.assertFalse((root/(jobs[1].stem+'.mp4')).exists())
            with (root/'Deliveries.csv').open(encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['Audio peak'],'Yes')
            self.assertEqual((root/rows[0]['File']).read_bytes(),b'fixture')
            self.assertRaises(FileExistsError,batch.run,root,jobs,prepare,worker)

    def test_encoded_delivery(self):
        import av,cut_playback,rough_cut,short_render,test_cut_playback
        x = test_cut_playback.Playback()
        x.setUp()
        self.addCleanup(x.doCleanups)
        clip = x.parts[3].clip
        rows = cut_playback.Sequence(x.bundle,[rough_cut.Part(1050,1550,clip,'Manual')]).rows
        def prepare(lines):
            return SimpleNamespace(cues=[[0,500,'Test']],ranges=[]),dict(rows=rows,audio=rows),None
        def encode(req,msg):
            return dict(peaks=short_render.encode(Path(req['staged']),req,lambda _:None))
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            root = batch.start(Path(tmp))
            jobs = batch.plan([('Test',(0,))],profiles())
            count,_ = batch.run(root,jobs,prepare,encode,False)
            self.assertEqual(count,1)
            self.assertEqual(len(list(root.iterdir())),2)
            with av.open(str(next(root.glob('*.mp4')))) as result:
                self.assertEqual(sum(1 for _ in result.decode(video=0)),15)
                self.assertEqual(result.streams.audio[0].name,'aac')
            import brand_kit,base64,io
            from PIL import Image
            png = io.BytesIO()
            Image.new('RGB',(32,32),'red').save(png,'PNG')
            kit = brand_kit.Kit(mark='Logo',image=base64.b64encode(png.getvalue()).decode(),opacity=100)
            marked = batch.start(Path(tmp))
            self.assertEqual(batch.run(marked,jobs,prepare,encode,False,kit=kit,effects=dict(look='Monochrome',vignette=50,grade=dict(exposure=5))),(1,0))
            with (marked/'Deliveries.csv').open(encoding='utf-8-sig') as f:
                entry = next(csv.DictReader(f))
            self.assertEqual(entry['Look'],'Monochrome')
            import json
            self.assertEqual(json.loads(entry['Color grade'])['exposure'],5)
            self.assertEqual((entry['Watermark'],entry['Corner'],entry['Opacity %']),('Logo','Top left','100'))
            with av.open(str(marked/entry['File'])) as result:
                pixels = [frame.to_image().getpixel((100,160)) for frame in result.decode(video=0)]
            self.assertEqual(len(pixels),15)
            self.assertTrue(all(r>220 and g<30 and b<30 for r,g,b in pixels))
            branded = batch.start(Path(tmp))
            kit = brand_kit.Kit(intro='0.5 s',outro='1 s',motion='Curtain',closing_line='Next build')
            self.assertEqual(batch.run(branded,jobs,prepare,encode,kit=kit),(1,0))
            with (branded/'Deliveries.csv').open(encoding='utf-8-sig') as f:
                row = next(csv.DictReader(f))
            self.assertEqual([row[k] for k in ('Duration ms','Intro ms','Outro ms','Motion')],
                             ['2000','500','1000','Curtain'])
            with av.open(str(branded/row['File'])) as result:
                self.assertEqual(sum(1 for _ in result.decode(video=0)),60)
            for ext,decimal in [('srt',','),('vtt','.')]:
                text = next(branded.glob('*.'+ext)).read_text(encoding='utf-8')
                self.assertIn(f'00:00:00{decimal}500 --> 00:00:01{decimal}000',text)
            import short_music,wave
            from array import array
            path = Path(tmp)/'diagnostic.wav'
            with wave.open(str(path),'wb') as file:
                file.setparams((2,2,48000,0,'NONE','NONE'))
                file.writeframes(array('h',([0]*11520+[13000]*1920+[0]*34560)*6).tobytes())
            track = short_music.analyze(path)
            scored = batch.start(Path(tmp))
            count,_ = batch.run(scored,jobs,prepare,encode,False,music=track,kit=kit)
            self.assertEqual(count,1)
            with (scored/'Deliveries.csv').open(encoding='utf-8-sig') as f:
                row = next(csv.DictReader(f))
            self.assertEqual((row['Music start ms'],row['Music duration ms']),('120','500'))
            with av.open(str(scored/row['File'])) as result:
                self.assertEqual(result.streams.video[0].frames,60)
                self.assertEqual(result.streams.audio[0].rate,48000)

    def test_montage_request(self):
        from test_short_montage import bed,shots
        rows = shots()
        def prepare(lines):
            return SimpleNamespace(cues=[],ranges=[]),dict(rows=rows,audio=rows),None
        def worker(req,msg):
            self.assertIs(req['audio'],rows)
            self.assertEqual(len(req['rows']),14)
            self.assertEqual(req['music']['offset'],120)
            Path(req['staged']).write_bytes(b'fixture')
            return dict(peaks=False)
        music = dict(bed(),auto=True,duck=False,level=-18)
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            root = batch.start(Path(tmp))
            jobs = batch.plan([('Montage',(0,))],profiles())
            batch.run(root,jobs,prepare,worker,False,music=music,effects=dict(transition='Auto'))
            with (root/'Deliveries.csv').open(encoding='utf-8-sig') as f:
                entry = next(csv.DictReader(f))
            self.assertEqual(entry['Transitions applied'],'5')
            self.assertEqual((entry['Shots'],entry['Take'],entry['Picture mode']),('14','A',music['montage']))
