"""Known recording start differences and ambiguous audio."""
import unittest
import numpy as np
from audio_sync import estimate,RATE


class SyncTests(unittest.TestCase):
    def test_signed_lags_gain_polarity_and_noise(self):
        rng = np.random.default_rng(431)
        a = rng.normal(0,4000,5*RATE)
        b = -.5*a[1500:]+rng.normal(0,600,len(a)-1500)
        self.assertEqual(estimate(a,b)['offset'],-375)
        self.assertEqual(estimate(b,a)['offset'],375)
        self.assertEqual(estimate(a,a)['offset'],0)

    def test_ambiguous(self):
        rng = np.random.default_rng(31)
        a = rng.normal(0,4000,4*RATE)
        repeated = np.tile(a[:RATE],4)
        for pair in [(a,np.zeros_like(a)),(a,a[::-1]),(repeated,repeated),(a,a[:RATE])]:
            with self.assertRaises(ValueError):
                estimate(*pair)

    def test_calibration_decoder(self):
        import tempfile,os
        from pathlib import Path
        from test_audio_review import make_clip
        import sorter,volumes,camera_clock
        from incoming_shoots import Clip,Suggestion
        data = np.random.default_rng(4).normal(0,4000,162000)
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as tmp:
            root = Path(tmp)
            def group(name,stamp,samples):
                path = root/(name+'.mov')
                make_clip(path,signal=samples)
                clip = Clip(path,sorter.stamp(path),'2026-01-12T10:00:'+stamp,'Capture',False)
                return Suggestion('test',volumes.key(path)[0],root,sorter.folder_id(root),'Test',name,'',(clip,))
            a = group('A','00',data[:144000])
            b = group('B','05.375',data[18000:])
            for left,right,value in [(a,b,-5),(b,a,5)]:
                result = camera_clock.calibrate(left,right)
                self.assertEqual(result.seconds,value,result.rows)
                self.assertIn('375 ms',result.rows[0][4])

    def test_six_pair_drift_decoder(self):
        from pathlib import Path
        from datetime import datetime,timedelta
        import os
        from tempfile import TemporaryDirectory
        from test_audio_review import make_clip
        from incoming_shoots import Clip,Suggestion
        import camera_clock as clock,sorter,volumes
        with TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as d:
            root=Path(d)
            a,b=[],[]
            for i in range(6):
                data=np.random.default_rng(15+i).normal(0,4000,160000)
                for cam,clips,shift,delay in [('Canon',a,0,0),('DJI',b,i*2400,17+i*.35)]:
                    path=root/f'{cam}{i}.mov'
                    make_clip(path,signal=data[shift:shift+144000])
                    date=datetime(2026,10,1,10)+timedelta(seconds=600*i+delay)
                    clips.append(Clip(path,sorter.stamp(path),date.isoformat(),'Local time',False,3))
            def group(cam,clips):return Suggestion('dev',volumes.key(root)[0],root,sorter.folder_id(root),'Test',cam,'',tuple(clips))
            r=clock.calibrate(group('Canon',a),group('DJI',b))
            self.assertIsNotNone(r.drift,r.rows)
            self.assertEqual(r.drift.count,6)
            self.assertAlmostEqual(r.drift.rate*3600,-1.799,delta=.002)
            self.assertAlmostEqual(r.drift.initial,-17,delta=.001)
            self.assertAlmostEqual(r.drift.at(r.drift.end),-18.5,delta=.001)
