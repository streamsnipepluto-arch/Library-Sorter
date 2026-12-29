"""All cache operations run on disposable media and a private project registry."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import edit_proxies as px
import media_cache as cache
import production_projects as projects
import sorter
from test_audio_review import make_clip


class CacheTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        if os.name!='nt':
            move = patch.object(sorter,'rename_new',side_effect=os.rename)
            move.start()
            self.addCleanup(move.stop)
        self.root = Path(temp.name)
        self.source = self.root/'Camera.mov'
        make_clip(self.source)
        self.item = px.location(self.source)
        self.link = px.generate(self.item,self.root,960,directory=self.root)[1]
        self.movie = px.resolve(self.item,self.link)

    def current(self):
        rows = cache.scan(self.root)
        self.assertEqual(len(rows),1)
        return rows[0]

    def save(self):
        other = self.root/'second.mov'
        if not other.exists(): other.write_bytes(b'original')
        data = dict(version=1,items=[self.item,px.location(other)],labels=['Cam','Mic'],groups=[[[0,0],[1,0]]],
                    durations=[3000,3000],favorites=[[],[]],waves=[[],[]],proxies=[self.link,None],pos=0,track=0,group=0)
        return projects.save(self.root,'Studio',data)

    def hold(self):
        cache.execute(self.root,[self.current()],'Hold','')
        return self.current()

    def test_all_revisions_and_stale_review(self):
        before = self.current()
        first,second = self.save(),self.save()
        cache.set_released(self.root,first,True)
        self.assertEqual(self.current().status,'Protected')
        with self.assertRaises(ValueError): cache.execute(self.root,[before],'Hold','')
        cache.set_released(self.root,second,True)
        held = self.hold()
        self.assertTrue(cache.eligible(held,'Purge'))
        cache.set_released(self.root,first,False)
        with self.assertRaises(ValueError): cache.execute(self.root,[held],'Purge','PURGE 1')
        cache.execute(self.root,[self.current()],'Restore','')
        self.assertEqual(px.resolve(self.item,self.link),self.movie)

    def test_offline_and_foreign_content(self):
        entry = self.current()
        with patch('volumes.online',return_value={}):
            offline = self.current()
            self.assertEqual(offline.status,'Offline')
            self.assertEqual(offline.size,entry.size)
        extra = self.movie.parent/'project.blend'
        extra.write_bytes(b'keep')
        self.assertEqual(self.current().status,'Review')
        with self.assertRaises(ValueError): cache.execute(self.root,[entry],'Hold','')
        self.assertTrue(extra.exists())

    def test_source_changed_or_occupied(self):
        held = self.hold()
        self.assertFalse(self.movie.exists())
        with self.assertRaises(ValueError): px.generate(self.item,self.root,960)
        with self.assertRaises(ValueError): cache.execute(self.root,[held],'Purge','yes')
        self.source.write_bytes(b'replacement')
        self.assertEqual(self.current().status,'Source unavailable')
        with self.assertRaises(ValueError): cache.execute(self.root,[held],'Purge','PURGE 1')
        self.movie.parent.mkdir()
        with self.assertRaises(ValueError): cache.execute(self.root,[self.current_held()],'Restore','')
        self.assertTrue(held.path.exists())

    def current_held(self):
        return next(x for x in cache.scan(self.root) if x.held)

    def test_legacy_has_no_purge_authority(self):
        reports = self.root/'Fresh'
        reports.mkdir()
        cache.register(reports,self.root)
        cache.execute(reports,cache.scan(reports),'Hold','')
        row = cache.scan(reports)[0]
        self.assertFalse(cache.eligible(row,'Purge'))
        cache.execute(reports,[row],'Restore','')
        self.assertTrue(self.movie.is_file())

    @unittest.skipUnless(os.name=='nt','Windows handle checks')
    def test_real_proxy_purge(self):
        held = self.hold()
        count = cache.execute(self.root,[held],'Purge','PURGE 1')
        self.assertEqual(count,held.size)
        self.assertFalse(held.path.exists())
        self.assertEqual(px.location(self.source),self.item)
        self.assertFalse(cache.scan(self.root))
        self.assertEqual(px.generate(self.item,self.root,960,directory=self.root)[0],'Created')

    @unittest.skipUnless(os.name=='nt','Windows handle checks')
    def test_same_stamp_modified_proxy(self):
        held = self.hold()
        st = held.path.stat()
        with held.path.open('r+b') as stream:
            stream.write(b'changed')
        os.utime(held.path,ns=(st.st_atime_ns,st.st_mtime_ns))
        with self.assertRaises(ValueError): cache.execute(self.root,[held],'Purge','PURGE 1')
        self.assertTrue(held.path.exists())
