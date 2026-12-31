"""Transition planning and matching preview/encoder pixels."""
import unittest
from PIL import Image
from PySide6.QtGui import QImage
from short_effects import Effects,DEFAULT,settings


def pair(length=1500):
    return [dict(start=i*length,end=(i+1)*length,item=str(i),trim=0) for i in range(2)]


class EffectsTests(unittest.TestCase):
    def test_clean_and_bounds(self):
        self.assertIsNone(settings(DEFAULT))
        img = Image.new('RGB',(90,160),'white')
        self.assertIs(Effects(pair(),None).render(img,1500),img)
        for bad in [dict(duration=901),dict(look='Unknown'),dict(push=-1),dict(vignette=90)]:
            self.assertRaises(ValueError,settings,bad)

    def test_auto_and_handles(self):
        for length,kind in [(500,'Cut'),(700,'Zoom'),(1200,'Shutter'),(2400,'Dip to black')]:
            engine = Effects(pair(length),dict(transition='Auto',duration=900))
            self.assertEqual(engine.state(length)[1],kind)
            self.assertEqual(engine.state(length/2)[1],'Cut')
            for _,radius,_ in engine.events: self.assertLessEqual(radius,.30*length)
        same = pair()
        same[1]['item'] = same[0]['item']
        self.assertEqual(Effects(same,dict(transition='Auto')).state(1500)[1],'Zoom')
        same[1]['trim'] = 1500
        self.assertFalse(Effects(same,dict(transition='Dip to black')).events)

    def test_dip_and_shutter(self):
        image = Image.new('RGB',(91,160),'white')
        for transition in ('Dip to black','Shutter'):
            engine = Effects(pair(),dict(transition=transition))
            self.assertIsNone(engine.render(image,1500).getbbox())
            self.assertEqual(engine.render(image,1400).tobytes(),engine.render(image,1600).tobytes())
            self.assertIs(engine.render(image,1700),image)

    def test_preview_matches_export(self):
        image = Image.new('RGB',(91,160),(140,100,30))
        raw = image.tobytes()
        source = QImage(raw,91,160,273,QImage.Format_RGB888)
        for look in ('Monochrome','Warm','Cool'):
            engine = Effects(pair(),dict(look=look,transition='Zoom',push=10,vignette=70))
            preview = engine.paint(source,1450)
            output = engine.render(image,1450)
            for point in [(0,0),(20,36),(45,80)]:
                self.assertEqual(preview.pixelColor(*point).getRgb()[:3],output.getpixel(point))
            self.assertLess(sum(output.getpixel((0,0))),sum(output.getpixel((45,80))))
