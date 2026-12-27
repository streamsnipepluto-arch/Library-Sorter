import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,MagicMock

import dependency_map as dm
import sorter


class MapTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.files={}

    def put(self,name,data=b''):
        p=self.root/name
        p.parent.mkdir(exist_ok=True,parents=True)
        p.write_bytes(data)
        self.files[name]=sorter.stamp(p)

    def scan(self):
        return {n.source.name:n for n in dm.inspect(self.root,self.files,sorter)}

    def test_wavefront_chain(self):
        self.put('x.obj',b'mtllib mats/x.mtl')
        self.put('mats/x.mtl',b'map_Kd ../images/tex color.png\nmap_bump ../absent.png\nmap_Ks -s 1 1 1 test.png')
        self.put('images/tex color.png')
        self.put('unlinked.wav')
        nodes=self.scan()
        self.assertEqual(set(nodes),{'x.obj','x.mtl'})
        self.assertEqual(nodes['x.obj'].links[0].target,nodes['x.mtl'].source)
        self.assertEqual([x.state for x in nodes['x.mtl'].links],['Missing','Unchecked','Included'])

    def test_gltf_embedded_uri_and_external_never_opened(self):
        uris=['a%20b.png','../a.png','https://example.invalid/tex.jpg','data:image/png;base64,AAA','C:/outside.png']
        self.put('model.gltf',json.dumps(dict(asset={},images=[dict(uri=u) for u in uris],
                                              buffers=[dict(uri='missing.bin')])).encode())
        self.put('a b.png')
        original=Path.open
        with patch.object(Path,'open',autospec=True,side_effect=original) as opened:
            node=self.scan()['model.gltf']
            opened.assert_called_once_with(self.root/'model.gltf','rb')
        self.assertEqual([x.state for x in node.links],['Missing','External','External','External','Included'])

    def test_video_audio_and_blender(self):
        self.put('film.fcpxml',b'<fcpxml><asset><media-rep src="file:///D:/clip.mov"/></asset></fcpxml>')
        self.put('a.rpp',b' FILE "take 1.wav" 0\n FILE "take 1.wav" 0')
        self.put('take 1.wav')
        self.put('scene.blend',b'BLENDER-v400\0//albedo.jpg\0')
        self.put('albedo.jpg')
        nodes=self.scan()
        self.assertEqual(nodes['film.fcpxml'].links[0].state,'External')
        self.assertEqual(len(nodes['a.rpp'].links),1)
        self.assertEqual(nodes['a.rpp'].links[0].state,'Included')
        self.assertIn('hints',nodes['scene.blend'].note)
        self.assertEqual(nodes['scene.blend'].links[0].state,'Included')

    def test_unsupported_changed_invalid_and_limited(self):
        self.put('video.prproj')
        self.put('bad.gltf',b'{')
        self.put('changed.obj')
        (self.root/'changed.obj').write_bytes(b'mtllib missing.mtl')
        self.put('huge.blend',b'BLENDER-v400')
        with patch.object(dm,'LIMIT',10):
            nodes=self.scan()
        self.assertEqual(len(nodes),4)
        self.assertTrue(all(n.note and not n.links for n in nodes.values()))

    def test_no_escape_even_when_reentering(self):
        source=self.root/'test.obj'
        for s in ['../'+self.root.name+'/known','\\\\server\\share\\x','D:relative','/dev/null']:
            self.assertEqual(dm.resolve(self.root,source,s,{self.root/'known'}).state,'External')

    def test_pages_and_limit(self):
        self.put('x.mtl',b''.join(f'map_Kd t{i}.png\n'.encode() for i in range(1002)))
        node=self.scan()['x.mtl']
        self.assertEqual(len(node.links),1000)
        self.assertIn('Partial',node.note)
        self.assertEqual(dm.draw(MagicMock(),880,node,9)[0][2],8)
