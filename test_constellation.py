"""Folder graph tests use only synthetic scan rows."""
from pathlib import PureWindowsPath as Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock
import constellation as graph
import spatial
from drive_map import hierarchy


def file(name,size):
    return SimpleNamespace(src=Path('D:/')/name,sig=(0,0,size,0))


def sample():
    return hierarchy(Path('D:/'),[file(f'Folder{i}/Sub/a.mov',100-i) for i in range(15)])


class Constellations(unittest.TestCase):
    def test_descendant_weight_and_ties(self):
        root=hierarchy(Path('D:/'),[file('A/x.wav',8),file('A/sub/x.cr3',3),
                                     file('A/sub/b.jpg',5),file('A/sub/c.pdf',0)])
        a=root.children['a']
        self.assertEqual(graph.describe(a).kind,'Mixed')
        self.assertEqual(graph.describe(a.children['sub']).kind,'Photos')
        self.assertEqual(root.types['Audio'],8)
        self.assertEqual(root.size,16)
        self.assertEqual(graph.dominant({'Video':0}),'Mixed')

    def test_parent_restores_selection(self):
        nav=graph.Navigation(sample())
        self.assertTrue(nav.activate(8))
        self.assertEqual(nav.current.label,'Folder8')
        nav.up()
        self.assertEqual(nav.index,8)
        self.assertEqual(len(nav.visible),15)
        self.assertEqual(nav.maximum,100)

    def test_start_from_tree(self):
        root=sample()
        nav=graph.Navigation(root)
        nav.descend_to(root.children['folder14'].children['sub'])
        self.assertEqual(nav.current.label,'Sub')
        nav.up()
        self.assertEqual(nav.current.label,'Folder14')
        nav.up()
        self.assertEqual(nav.index,14)

    def test_file_selection_never_opens_file(self):
        row=file('test.cr3',0)
        nav=graph.Navigation(hierarchy(Path('D:/'),[row]))
        self.assertFalse(nav.activate(0))
        self.assertEqual(nav.visible[0].path,row.src)
        self.assertFalse(nav.stack)
        self.assertEqual(nav.visible[0].kind,'Photos')
        space=spatial.Space(["a"],{})
        graph.draw(MagicMock(),nav,470,320,space,space.fit(470,320))

    def test_fit_labels_for_drive_root(self):
        nav=graph.Navigation(hierarchy(Path('D:/'),[file(f'Folder{i}/z.wav',32-i) for i in range(32)]))
        space=spatial.Space(list(range(32)),{})
        canvas=MagicMock()
        camera=space.fit(920,570)
        self.assertLess(camera.scale,.55)
        graph.draw(canvas,nav,920,570,space,camera)
        labels=[call.kwargs['text'] for call in canvas.create_text.call_args_list]
        self.assertIn('Folder0',labels)
        self.assertIn('32 B',labels)

    def test_geometry_and_picking(self):
        for n in (1,2,3,4,5,6,12,18):
            nav=graph.Navigation(hierarchy(Path('D:/'),[file(f'{i}/z.wav',1) for i in range(n)]))
            for width,height in [(470,320),(920,700)]:
                view=graph.Explorer.__new__(graph.Explorer)
                space=spatial.Space(list(range(n)),{})
                view.hits=graph.draw(MagicMock(),nav,width,height,space,space.fit(width,height))
                self.assertEqual(len(view.hits),n+1)
                for x,y,r,i in view.hits:
                    self.assertGreaterEqual(min(x-r,y-r),0)
                    self.assertLessEqual(y+r+32,height)
                    self.assertEqual(view.hit(SimpleNamespace(x=x,y=y))[2],i)

    def test_animation_lifecycle(self):
        view=graph.Explorer.__new__(graph.Explorer)
        view.nav=graph.Navigation(sample())
        view.canvas=MagicMock()
        view.canvas.winfo_width.return_value=700
        view.canvas.winfo_height.return_value=500
        view.timer=view.camera=None
        view.space=spatial.Space(list(range(15)),{})
        view.paint(animate=True)
        self.assertFalse(view.hits)
        view.stop()
        view.canvas.after_cancel.assert_called_once()
        view.paint()
        self.assertEqual(len(view.hits),16)
        self.assertIsNone(view.timer)
