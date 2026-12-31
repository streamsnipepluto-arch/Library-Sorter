"""Brand settings stay local and never silently replace another template."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

import brand_kit as kits
import post_copy


class BrandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_defaults_and_recommendations(self):
        self.assertEqual(kits.active(self.root),kits.DEFAULT)
        self.assertFalse(list(self.root.iterdir()))
        for kit in kits.PRESETS.values():
            self.assertEqual(kits.validate(kit),kit)
        for title,name in [('360 helmet','Product reveal'),('Workshop','Workshop build'),
                           ('Interview with a sculptor','Interview'),('','Berserk Studios')]:
            self.assertEqual(kits.recommend(title),name)

    def test_switch_and_revert(self):
        custom = replace(kits.DEFAULT,name='Shop',shape='1:1 square',font='Georgia')
        kits.activate(self.root,custom)
        self.assertEqual(kits.active(self.root),custom)
        kits.activate(self.root,kits.DEFAULT)
        kits.activate(self.root,kits.library(self.root)[0]['Shop'])
        kits.remove(self.root,'Shop')
        self.assertEqual(kits.library(self.root),(kits.PRESETS,kits.DEFAULT))
        with self.assertRaises(ValueError):
            kits.remove(self.root,kits.DEFAULT.name)

    def test_protect_existing(self):
        active = kits.activate(self.root,replace(kits.DEFAULT,name='Studio'))
        for changes in [dict(name=' studio '),dict(font='Impact'),dict(style='Invalid'),
                        dict(tag='oops'),dict(name=' '),dict(footer='x'*1001),
                        dict(name='Interview'),dict(position='Outside')]:
            with self.assertRaises(ValueError):
                kits.activate(self.root,replace(active,**changes))
        self.assertEqual(kits.active(self.root),active)

    def test_copy(self):
        kit = replace(kits.DEFAULT,prefix='Shop',tag='#Toys #HelmetBuild',footer='More builds every week.')
        drafts = post_copy.suggestions('Helmet reveal','',kit)
        self.assertEqual(drafts[1].title,'Shop | Helmet reveal')
        for draft in drafts:
            self.assertEqual(draft.tags,'#Toys #HelmetBuild')
            self.assertTrue(draft.description.endswith(kit.footer))

    def test_watermark_policy(self):
        self.assertIsNone(kits.watermark(kits.DEFAULT,'Highlight','Upper'))
        kit = replace(kits.DEFAULT,name='Build',mark='Logo + name')
        kits.activate(self.root,kit)
        self.assertEqual(kits.active(self.root),kit)
        self.assertEqual(kits.watermark(kit,'Highlight','Upper')['corner'],'Bottom left')
        self.assertEqual(kits.watermark(kit,'Off','Upper')['corner'],'Top left')
        explicit = replace(kit,corner='Top right')
        self.assertEqual(kits.watermark(explicit,'Subtitles','Upper')['corner'],'Top right')
        for invalid in [dict(opacity=101),dict(size=0),dict(mark='Script'),dict(corner='Bad')]:
            with self.assertRaises(ValueError):
                kits.validate(replace(kit,**invalid))

    def test_legacy_watermark_off(self):
        import json
        from contextlib import closing
        kits.activate(self.root,replace(kits.DEFAULT,name='Legacy'))
        with closing(kits.connect(self.root)) as db,db:
            db.execute('UPDATE kits SET data=?',(json.dumps(dict(name='Legacy',logo=True)),))
        self.assertEqual(kits.active(self.root).mark,'Off')

    def test_brand_sequence_budget(self):
        auto = replace(kits.DEFAULT,name='Auto',intro='Auto',outro='Auto',motion='Rise')
        kits.activate(self.root,auto)
        self.assertEqual(kits.active(self.root),auto)
        self.assertIsNone(kits.sequence(kits.DEFAULT,15000))
        self.assertIsNone(kits.sequence(auto,4999))
        for duration,expected in [(5000,(500,500)),(15000,(1000,1500)),(89500,(0,500))]:
            spec = kits.sequence(auto,duration)
            self.assertEqual((spec['intro'],spec['outro']),expected)
        self.assertIsNone(kits.sequence(auto,90000))
        self.assertRaises(ValueError,kits.sequence,replace(auto,intro='1 s'),89500)
        self.assertRaises(ValueError,kits.validate,replace(auto,motion='Unknown'))
