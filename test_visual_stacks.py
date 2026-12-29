"""Visual group boundaries and cross-page catalog coverage."""
from pathlib import Path
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import duplicates
import media_catalog
import media_ratings
import sorter
import visual_stacks as vs
import volumes


def photo(name,value,**extra):
    return dict(uid='drive',rel='card/'+name,jpeg=bytes([value])*192,**extra)


def compare(items):
    return vs.build(items,lambda data:(data,1),str)


class Stacks(unittest.TestCase):
    def test_direct_reference_only(self):
        rows = [photo('original',100),photo('near',110),photo('drift',120)]
        result = compare(rows)
        self.assertEqual(len(result.stacks),1)
        ref,group = result.stacks[0]
        self.assertEqual(ref['rel'],'card/original')
        self.assertEqual([r['rel'] for r,_,_ in group],['card/near'])
        self.assertIn('jpeg',rows[0])
        self.assertNotIn('jpeg',ref)

    def test_burst_requires_visual_and_temporal_match(self):
        def shot(n,sec,value=120,device='Canon',status='Capture'):
            return photo(n,value,capture=f'2026-10-01 10:00:0{sec}',camera=device,evidence=status)
        rows = [shot('one',0,100),shot('two',2)]
        self.assertTrue(compare(rows).stacks[0][1][0][2])
        for item in [shot('late',3),shot('change',1,150),shot('other',1,device='DJI'),
                     shot('estimate',1,status='Estimate'),shot('elsewhere/file',1)]:
            self.assertFalse(compare([rows[0],item]).stacks)

    def test_missing_preview_aspect_and_cancel(self):
        rows = [photo('a',100),photo('b',100),dict(jpeg=None)]
        shapes = iter((1,1.5))
        result = vs.build(rows,lambda data:(data,next(shapes)),str)
        self.assertEqual((result.unavailable,result.stacks),(1,[]))
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled): vs.build(rows,None,str,stop)

    def test_cross_page_offline_filters_and_pick_priority(self):
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as tmp:
            root = Path(tmp)
            folder = root/'Card'
            folder.mkdir()
            for i in range(51): (folder/f'image{i:02}.jpg').write_bytes(b'test')
            (folder/'movie.mov').write_bytes(b'test')
            media_catalog.cache_folder(root,folder,lambda *args:bytes([99])*192,str)
            path = folder/'image50.jpg'
            row = sorter.Row(path,folder,sorter.stamp(path),'','',volume=volumes.key(path)[0])
            media_ratings.save(root,row,stars=3,flag='Pick')
            with patch.object(volumes,'online',return_value={}):
                result = media_catalog.search(root,kind='Photos',state='Offline',consume=compare)
                ref,members = result.stacks[0]
                self.assertEqual((result.scanned,len(members)),(51,50))
                self.assertEqual(Path(ref['rel']).name,path.name)
                self.assertEqual(media_catalog.search(root,'image0','Photos',consume=compare).scanned,10)
                self.assertFalse(media_catalog.search(root,kind='Photos',minimum=3,consume=compare).stacks)
                self.assertEqual(media_catalog.previews(root,[ref]),[bytes([99])*192])
                self.assertEqual(media_ratings.load(root,[row]),{0:(3,'Pick')})
                self.assertEqual(path.read_bytes(),b'test')
