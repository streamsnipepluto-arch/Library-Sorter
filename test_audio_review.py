"""Synthetic audio fixtures, no speakers or microphone needed."""
import json
import os
from pathlib import Path
import tempfile
import unittest

import audio_review as ar


def make_clip(path,level=32767,signal=None):
    import av,math
    from fractions import Fraction
    from array import array
    from PIL import Image
    with av.open(str(path),'w') as out:
        video = out.add_stream('mpeg4',rate=10)
        video.width,video.height = 160,120
        video.pix_fmt = 'yuv420p'
        audio = out.add_stream('pcm_s16le',rate=48000)
        audio.layout = 'stereo'
        for i in range(30):
            frame = av.VideoFrame.from_image(Image.new('RGB',(160,120),'blue' if i<10 else 'gray'))
            for packet in video.encode(frame): out.mux(packet)
            amplitude = 0 if i<10 else 8000 if i<20 else level
            data = array('h')
            for j in range(4800):
                sample = int(amplitude*math.sin(2*math.pi*j/120))
                if signal is not None: sample = int(signal[i*4800+j])
                data.extend((sample,-sample))
            samples = av.AudioFrame(format='s16',layout='stereo',samples=4800)
            samples.planes[0].update(data.tobytes())
            samples.sample_rate = 48000
            samples.pts = i*4800
            samples.time_base = Fraction(1,48000)
            for packet in audio.encode(samples): out.mux(packet)
        for stream in (video,audio):
            for packet in stream.encode(): out.mux(packet)


class AudioTests(unittest.TestCase):
    def test_levels(self):
        from array import array
        def samples(n,value):
            return (array('h',[value,-value])*n).tobytes()
        data = ar.measure([samples(450,0),samples(50,200),samples(500,0),samples(100,32767)],
                          1000,2,1100,lambda _:None)
        self.assertEqual(data['quiet'],[(500,1000)])
        self.assertEqual(data['hot'],[[1000,1100]])
        self.assertEqual(data['peak'],0)
        self.assertEqual(data['silent_ms'],500)
        self.assertEqual(len(data['peaks']),22)

    def test_seek_and_output_clock(self):
        import sorter,volumes,miniaudio as ma
        from footage_worker import Reader
        with ar.ExitStack() as stack:
            root = stack.enter_context(tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None))
            path = Path(root)/'test.mov'
            make_clip(path)
            uid,rel = volumes.key(path)
            reader = Reader(dict(uid=uid,rel=rel,signature=json.dumps(sorter.stamp(path))),stack)
            pcm = list(ar.pcm(reader,1000,1400,48000,'stereo'))
            self.assertEqual(sum(map(len,pcm)),76800)
            self.assertTrue(any(pcm[0]))
            marks = []
            ar.play(pcm,1000,1400,marks.append,[ma.Backend.NULL])
            self.assertEqual(marks[-1],1400)
            self.assertEqual(marks,sorted(set(marks)))
            self.assertGreaterEqual(marks[0],1000)

    def test_output_drain_and_missing_audio(self):
        from unittest.mock import patch
        import miniaudio as ma
        marks = []
        class Output:
            backend = 'Test'
            def __enter__(self): return self
            def __exit__(self,*args): marks.append('closed')
            def start(self,gen):
                self.gen = gen
                gen.send(480)
            def sleep(self,seconds):
                if seconds<.05:
                    try: self.gen.send(480)
                    except StopIteration: pass
        device = Output()
        with patch.object(ma,'PlaybackDevice',return_value=device),patch.object(ar.time,'sleep',device.sleep):
            ar.play([bytes(192*25)],410,435,marks.append)
            self.assertEqual(marks,[410,420,430,'closed',435])
            for chunks in ([],[bytes(191)],[bytes(192)]):
                with self.assertRaisesRegex(ValueError,'Incomplete stereo'):
                    ar.play(chunks,0,25,marks.append)

    def test_output_stall_stops(self):
        from unittest.mock import patch
        import miniaudio as ma
        with patch.object(ma,'PlaybackDevice'),patch.object(ar.time,'sleep'), \
             patch.object(ar.time,'monotonic',side_effect=[0,0,6]):
            with self.assertRaisesRegex(ValueError,'output stalled'):
                ar.play([bytes(192*25)],0,25,lambda _:None)
