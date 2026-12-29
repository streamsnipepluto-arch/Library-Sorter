"""Exercise actual verified copies and receipt undo in a temporary shoot."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import media_metadata
import media_ratings
import receipts
import shoot
import sorter as fs
import volumes


class Shoot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root/'Card'
        self.parent = self.root/'Projects'
        self.source.mkdir()
        self.parent.mkdir()
        self.rows = [self.item(n) for n in ('still.jpg','clip.mov','bad.jpg','sound.wav')]
        self.rows[0].media = media_metadata.Capture('2026-10-01 23:56:00-07:00',status='Capture')
        media_ratings.save(self.root,self.rows[0],flag='Pick')
        media_ratings.save(self.root,self.rows[1],stars=4)
        media_ratings.save(self.root,self.rows[2],flag='Reject',stars=5)

    def item(self,name):
        path = self.source/name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(name.encode())
        return fs.Row(path,self.root,fs.stamp(path),'Photos','test',volume=volumes.key(path)[0],
                      checked=True,origin=self.source)

    def plan(self,index=0):
        return shoot.prepare(self.root,self.rows,self.parent,'LA COMIC CON',shoot.MODES[index])

    def test_preview_and_threshold(self):
        for index,n in enumerate((1,1,2,2,3)):
            plan = self.plan(index)
            self.assertEqual(len(plan.files),n)
            self.assertNotIn(self.rows[2].src,[f.src for f in plan.files])
            self.assertIn('rejected',plan.review())
            self.assertFalse(plan.target.exists())
        self.assertEqual(plan.files[0].dst,plan.target/'01_Media'/'2026-10-01'/'Photos'/'still.jpg')
        self.assertTrue(all(r.checked for r in self.rows))
        self.assertIn(plan.target/'01_Media'/'Undated'/'Audio'/'sound.wav',[f.dst for f in plan.files])

    def test_verified_copy_and_restore(self):
        plan = self.plan(2)
        shoot.execute(self.root,self.rows,plan,str)
        for f in plan.files: self.assertEqual(f.src.read_bytes(),f.dst.read_bytes())
        for folder in shoot.EXTRAS: self.assertTrue((plan.target/folder).is_dir())
        with self.assertRaises(ValueError): self.plan(2)
        batch = receipts.history(self.root)[0]['batch']
        self.assertIn('SHOOT',batch)
        with patch.object(fs,'rename_new',side_effect=os.rename):
            self.assertEqual(receipts.undo(self.root,batch,fs.restore_entry)[1],0)
        self.assertFalse(plan.target.exists())
        self.assertTrue(all(r.src.exists() for r in self.rows))

    def test_changes_stop_before_writing(self):
        plan = self.plan()
        media_ratings.save(self.root,self.rows[0],flag='Reject')
        with self.assertRaises(ValueError): shoot.execute(self.root,self.rows,plan,str)
        media_ratings.save(self.root,self.rows[0],flag='Pick')
        self.rows[0].src.write_bytes(b'new content')
        with self.assertRaises(ValueError): shoot.execute(self.root,self.rows,plan,str)
        self.assertFalse(plan.target.exists())

    def test_target_rules(self):
        for name in ('../outside','CON.txt','bad.','a:b','a\\b','.hidden',''):
            with self.assertRaises(ValueError):
                shoot.prepare(self.root,self.rows,self.parent,name,shoot.MODES[0])
        with self.assertRaises(ValueError):
            shoot.prepare(self.root,self.rows,self.source,'Nested',shoot.MODES[0])
        plan = self.plan()
        self.parent.rename(self.root/'Replaced')
        self.parent.mkdir()
        with self.assertRaises(ValueError): shoot.execute(self.root,self.rows,plan,str)
        self.assertFalse(plan.target.exists())

    def test_collision_and_protection(self):
        self.rows.append(self.item('other/clip.mov'))
        with self.assertRaises(ValueError): self.plan(-1)
        self.rows[-1].hold = 'Review'
        self.rows[0].partner = self.rows[1].src
        self.rows[1].partner = self.rows[0].src
        self.assertEqual(len(self.plan(-1).files),1)
        (self.source/'edit.prproj').touch()
        with self.assertRaises(ValueError): self.plan(-1)

    def test_production_presets(self):
        import production_templates as layouts
        self.assertEqual(self.plan(),shoot.prepare(self.root,self.rows,self.parent,'LA COMIC CON',shoot.MODES[0],template=layouts.DEFAULT))
        self.assertEqual(len(layouts.PRESETS),7)
        for layout in layouts.PRESETS:
            plan = shoot.prepare(self.root,self.rows,self.parent,'Test',shoot.MODES[-1],template=layout)
            self.assertEqual(plan.target.name,layout.folder('Test'))
            self.assertIn(layout.name,plan.review())
            self.assertEqual(len(plan.files),3)
            self.assertTrue(all(item.src.name==item.dst.name for item in plan.files))
            self.assertTrue(all(extra in plan.review() for extra in layout.extras))

    def test_template_storage_and_snapshot(self):
        import production_templates as layouts
        from dataclasses import replace
        template = layouts.Template('Studio','BS_{shoot}','Sources/{type}/Day_{day}',('Edit/Blender','Edit/Audio','Publish'))
        layouts.change(self.root,None,template)
        saved = layouts.load(self.root)[-1]
        self.assertEqual(template,saved)
        with self.assertRaises(ValueError): layouts.change(self.root,None,replace(template,name='studio'))
        with self.assertRaises(ValueError): layouts.change(self.root,layouts.DEFAULT,None)
        plan = shoot.prepare(self.root,self.rows,self.parent,'Demo',shoot.MODES[0],template=saved)
        updated = replace(template,name='Updated',extras=('Different',))
        layouts.change(self.root,saved,updated)
        with self.assertRaises(ValueError): layouts.change(self.root,saved,None)
        self.assertEqual(layouts.load(self.root)[-1],updated)
        layouts.change(self.root,updated,None)
        self.assertEqual(tuple(layouts.load(self.root)),layouts.PRESETS)
        shoot.execute(self.root,self.rows,plan,str)
        self.assertTrue((self.parent/'BS_Demo/Sources/Photos/Day_2026-10-01/still.jpg').is_file())
        for path in template.extras: self.assertTrue((plan.target/path).is_dir())
        self.assertFalse((plan.target/'Different').exists())
        with patch.object(fs,'rename_new',side_effect=os.rename):
            self.assertEqual(receipts.undo(self.root,receipts.history(self.root)[0]['batch'],fs.restore_entry)[1],0)
        self.assertFalse(plan.target.exists())
        self.assertTrue(self.rows[0].src.exists())

    def test_template_rejects_unsafe_paths(self):
        import production_templates as layouts
        from dataclasses import replace
        for values in (dict(project='../{shoot}'),dict(project='Fixed'),dict(media='{day}/{type}'),
                       dict(media='Media/{day}/{type}/{unknown}'),dict(media='C:/{day}/{type}'),
                       dict(media='Photos/{type}'),dict(extras=('Edit/../Other',)),
                       dict(extras=('NUL.txt',)),dict(extras=('/outside',)),dict(extras=('Edit//Sub',)),
                       dict(extras=('Edit/A','edit/B')),dict(extras=('01_media/extra',))):
            with self.subTest(values=values),self.assertRaises(ValueError):
                shoot.prepare(self.root,self.rows,self.parent,'Demo',shoot.MODES[0],
                              template=replace(layouts.DEFAULT,**values))
        self.assertFalse(list(self.parent.iterdir()))
