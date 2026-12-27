from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock
from math import dist
import spatial
import constellation


class SpatialTests(TestCase):
    def test_cursor_anchor(self):
        camera = spatial.Camera(-553,332,.4)
        for factor in (1.2,.6,3000,.00001):
            before = camera.world(-27,159)
            camera.zoom(-27,159,factor)
            self.assertLess(dist(before,camera.world(-27,159)),1e-6)

    def test_spacing(self):
        scene = spatial.Space(list(range(180)),{5:(1234,501),7:(1234,501)})
        self.assertTrue(scene.rejected)
        self.assertEqual(scene.points[5],(1234,501))
        for i,p in scene.points.items():
            self.assertTrue(all(dist(p,q)>=spatial.GAP for j,q in scene.points.items() if i!=j))
        self.assertFalse(scene.move(5,(0,0)))
        self.assertFalse(scene.move(5,scene.points[4]))
        self.assertTrue(scene.move(5,(5000,9000)))
        self.assertFalse(scene.move(5,(float('nan'),0)))

    def test_large_folder(self):
        scene = spatial.Space(range(10000),{})
        wide = list(scene.visible(scene.fit(800,500),800,500))
        self.assertEqual(sum(n for _,_,n in wide),10000)
        self.assertLess(len(wide),600)
        close = list(scene.visible(spatial.Camera(*scene.points[9999]),800,500))
        self.assertIn(9999,[i for i,_,n in close])
        self.assertLess(len(close),100)

    def test_independent_positions_after_reorder(self):
        with TemporaryDirectory() as tmp:
            directory=Path(tmp)
            store=spatial.Layouts(directory)
            self.assertEqual(store.read(('id','media')),{})
            self.assertFalse(store.path.exists())
            for uid in ['id','other']:
                store.put((uid,'media'),'d:images',(851,345))
            reopened=spatial.Layouts(directory)
            key=('id','media')
            scene=spatial.Space(['f:new','d:images'],reopened.read(key))
            self.assertEqual(scene.points[1],(851,345))
            self.assertEqual(reopened.read(('id','other')),{})
            reopened.clear(key)
            self.assertEqual(reopened.read(key),{})
            self.assertIn('d:images',store.read(('other','media')))

    def test_gesture_separates_click_drag_pan(self):
        ui=constellation.Explorer.__new__(constellation.Explorer)
        ui.nav=MagicMock()
        ui.hits=[(40,40,12,0)]
        ui.drag=ui.timer=None
        ui.camera=spatial.Camera()
        ui.paint=ui.highlight=ui.activate=ui.status=MagicMock()
        ui.activate=MagicMock()
        ui.names=['f:x']
        ui.key=('uid','folder')
        ui.store=MagicMock()
        ui.space=spatial.Space(ui.names,{})
        point=lambda a,b:SimpleNamespace(x=a,y=b)
        ui.press(point(40,40))
        ui.release(point(80,60))
        ui.activate.assert_not_called()
        ui.store.put.assert_called_once_with(ui.key,'f:x',(214,20))
        ui.press(point(300,300))
        ui.release(point(350,320))
        self.assertEqual((ui.camera.x,ui.camera.y),(-50,-20))
        ui.press(point(40,40))
        ui.release(point(41,41))
        ui.activate.assert_called_once_with(0)
        self.assertEqual(ui.store.put.call_count,1)
