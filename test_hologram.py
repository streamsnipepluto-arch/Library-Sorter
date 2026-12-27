import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock
from math import pi
import hologram as h
import storage


class Hologram(unittest.TestCase):
    def setUp(self):
        self.snap=storage.Snapshot(1700000000,{'c':'C:'},{'c':'C:'},{'c':[
            storage.Reading('2023-11-14',1000,831,169,1700000000)]},[],[],None)
        self.stats=dict(files=range(10),types=[('Photos',75),('Video',25)],total=100,
                        old=range(2),archive=18)

    def test_distinct_denominators(self):
        drive,kind,age=h.layers(self.snap,'c',self.stats,12)
        self.assertEqual([drive.value,kind.value,age.value],['83.1%','75.0%','20.0%'])
        self.assertIn('Photos',kind.name)
        self.assertIn('12 months',age.detail)

    def test_offline_does_not_show_live_files(self):
        self.snap.mounts.clear()
        drive,kind,age=h.layers(self.snap,'c',self.stats,6)
        self.assertIn('Last known',drive.detail)
        self.assertIsNone(kind.share)
        self.assertIsNone(age.share)
        self.assertEqual(age.value,'—')

    def test_empty_drive_and_zero_bytes(self):
        self.snap.history.clear()
        stats=storage.breakdown([],'c',self.snap.measured,12)
        self.assertTrue(all(x.share is None for x in h.layers(self.snap,'c',stats,12)))
        stats['files']=[object()]
        _,kind,age=h.layers(self.snap,'c',stats,12)
        self.assertIsNone(kind.share)
        self.assertEqual(age.share,0)

    def test_small_shares(self):
        for fraction,text in [(.00001,'<0.1%'),(.99997,'>99.9%'),(1,'100.0%')]:
            self.assertEqual(h.Layer('',fraction,'','').value,text)

    def test_picking_and_bounds(self):
        for w,height in [(460,320),(1000,610)]:
            for tilt in (.23,.45,.79):
                view=h.Projection(w,height,tilt,.55)
                for i in range(3):
                    r,z=view.ring(i)
                    pos=view.point(r-.04,pi/2,z)
                    self.assertEqual(view.pick(*pos),i)
                    for t in (0,pi/2,pi,1.5*pi):
                        x,y=view.point(1.23,t,z-.1)
                        self.assertTrue(0<=x<=w and 0<=y<=height)
                self.assertIsNone(view.pick(0,0))

    def test_selection_and_drag(self):
        ui=h.Explorer.__new__(h.Explorer)
        ui.view=h.Projection(800,580,.45,.55)
        ui.angle=0
        ui.tilt=.45
        ui.select=MagicMock()
        ui.queued=False
        ui.canvas=MagicMock()
        x,y=ui.view.point(.72,pi/2,-.55)
        click=SimpleNamespace(x=x,y=y)
        ui.press(click)
        ui.release(click)
        ui.select.assert_called_once_with(2)
        ui.press(click)
        move=SimpleNamespace(x=x+100,y=y+200)
        ui.move(move)
        ui.release(move)
        self.assertEqual(ui.tilt,.79)
        self.assertEqual(ui.select.call_count,1)

    def test_render_is_read_only(self):
        canvas=MagicMock()
        layers=h.layers(self.snap,'c',self.stats,12)
        h.draw(canvas,h.Projection(640,410,.45,.44),layers,1,.5)
        self.assertEqual([call.kwargs['text'] for call in canvas.create_text.call_args_list],
                         ['01','02','03'])
        self.assertEqual(self.snap.rows,[])
