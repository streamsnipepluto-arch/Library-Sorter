"""SDR color correction, reproducible grades and delivery parity."""
from pathlib import Path
import tempfile
import unittest
from PIL import Image
import short_grade as g
from short_effects import Effects


class GradeTests(unittest.TestCase):
    def test_reference(self):
        for color in [(68,72,80),(188,175,170)]:
            frame = Image.new('RGB',(90,60),color)
            spec = g.auto(frame)
            adjusted = g.apply(frame,spec).getpixel((0,0))
            self.assertLess(abs(sum(adjusted)/3-112),abs(sum(color)/3-112))
            self.assertLess(max(adjusted)-min(adjusted),max(color)-min(color))
            self.assertEqual(frame.getpixel((0,0)),color)
        colored = g.auto(Image.new('RGB',(80,60),(210,62,24)))
        self.assertEqual((colored['warmth'],colored['tint']),(0,0))
        for color in ('white','black'):
            self.assertRaises(ValueError,g.auto,Image.new('RGB',(80,60),color))

    def test_presets_preserve_black_and_ramps(self):
        for spec in [*g.PRESETS.values(),g.LIMITS,dict.fromkeys(g.ZERO,0)]:
            values = g.curves(tuple(spec.values()))
            for c in range(3):
                ramp = values[256*c:256*c+256]
                self.assertEqual(ramp[0],0)
                self.assertEqual(list(ramp),sorted(ramp))
        frame = Image.new('RGB',(90,60),'red')
        self.assertIs(g.apply(frame,g.ZERO),frame)
        self.assertEqual(len(set(g.apply(frame,g.PRESETS['Silver print']).getpixel((0,0)))),1)

    def test_settings_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'grade.json'
            g.save(path,g.PRESETS['Soft film'])
            self.assertEqual(g.load(path),g.PRESETS['Soft film'])
            self.assertRaises(FileExistsError,g.save,path,g.ZERO)
            path.write_text('{"version":1,"grade":{"tint":300}}')
            self.assertRaises(ValueError,g.load,path)
        for invalid in [dict(tint=True),dict(warmth=51),dict(bad=1),[1]]:
            self.assertRaises(ValueError,g.validate,invalid)

    def test_match_and_no_flicker(self):
        source = Image.new('RGB',(71,109),(96,131,172))
        for spec in g.PRESETS.values():
            engine = Effects([dict(start=0,end=2000)],dict(grade=spec))
            expected = g.apply(source,spec)
            self.assertEqual(engine.render(source,1200).tobytes(),expected.tobytes())
            self.assertEqual(g.rgb(engine.paint(g.qt(source),100)).tobytes(),expected.tobytes())
        engine = Effects([dict(start=0,end=2000)],dict(grade=dict(contrast=14),vignette=31,look='Warm'))
        self.assertEqual(engine.render(source,0).tobytes(),g.rgb(engine.paint(g.qt(source),0)).tobytes())
