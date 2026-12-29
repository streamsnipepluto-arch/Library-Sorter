"""Disposable handoff fixtures, including stale plans and related files."""
from pathlib import Path
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import editor_handoff as e
import media_ratings
import production_templates as layouts
import sorter as fs


class Editors(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def put(self,name,data=b'fixture'):
        path = self.root/name
        path.write_bytes(data)
        return e.Source.file(path)

    def test_profiles_and_layouts(self):
        for name,ext in zip(e.PROFILES,['CR3','psd','mov','blend']):
            item = self.put('example.'+ext)
            plan = e.inspect(self.root,name,[item])
            self.assertEqual(e.verify(self.root,plan,[item]),(self.root/('example.'+ext),))
            layout = e.PROFILES[name].layout
            layouts.change(self.root,None,layout)
            self.assertIn(layout,layouts.load(self.root))
            self.assertFalse((self.root/layout.folder('Example')).exists())
            with self.assertRaises(ValueError): layouts.change(self.root,None,layout)

    def test_all_or_nothing(self):
        a,b = self.put('one.jpg'),self.put('two.jpg')
        plan = e.inspect(self.root,'Photoshop',[a,b])
        for entries in ([a,a],[],[a,self.put('stop.exe')],[a,self.put('movie.mov')]):
            with self.assertRaises(ValueError): e.inspect(self.root,'Photoshop',entries)
        with patch.object(e.volumes,'online',return_value={}):
            with self.assertRaises(ValueError): e.verify(self.root,plan,[a,b])
        self.put('two.jpg',b'changed original')
        with self.assertRaises(ValueError): e.verify(self.root,plan,[a,b])

    def test_sidecar_appears_and_reject(self):
        a = self.put('one.jpg')
        plan = e.inspect(self.root,'Lightroom Classic',[a])
        self.put('one.XMP')
        with self.assertRaises(ValueError): e.verify(self.root,plan,[a])
        plan = e.inspect(self.root,'Lightroom Classic',[a])
        self.assertEqual(plan.related[0][0],self.root/'one.XMP')
        self.assertEqual(plan.paths,(self.root/'one.jpg',))
        row = fs.Row(plan.paths[0],self.root,a.sig,'','',volume=a.uid)
        media_ratings.save(self.root,row,flag='Reject')
        with self.assertRaisesRegex(ValueError,'Reject'): e.verify(self.root,plan,[a])

    def test_scene_local_and_external(self):
        scene = self.put('scene.blend',b'BLENDER-v400\x00//panel.png\x00')
        with self.assertRaisesRegex(ValueError,'Missing'): e.inspect(self.root,'Blender',[scene])
        self.put('panel.png')
        plan = e.inspect(self.root,'Blender',[scene])
        self.assertEqual(plan.related[0][0],self.root/'panel.png')
        self.put('panel.png',b'new texture')
        with self.assertRaises(ValueError): e.verify(self.root,plan,[scene])
        model = self.put('scene.gltf',json.dumps(dict(asset={},images=[dict(uri='../outside.jpg')])).encode())
        plan = e.inspect(self.root,'Blender',[model])
        self.assertIn('External',plan.notes[0])
        self.assertFalse(plan.related)
