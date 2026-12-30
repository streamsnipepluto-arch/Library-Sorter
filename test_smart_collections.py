"""Dynamic membership and rule safety on disposable media."""
import unittest
from datetime import date

import asset_library as assets
import smart_collections as smart
import test_camera_import
import test_media_catalog
import volumes


class Collections(unittest.TestCase):
    def fixture(self,cls=test_media_catalog.Catalog):
        f = cls()
        f.setUp()
        self.addCleanup(f.doCleanups)
        return f

    def test_metadata_and_versioned_ratings(self):
        f = self.fixture()
        f.build(None)
        row = assets.fs.Row(f.path,f.folder,assets.fs.stamp(f.path),'','',volume=f.uid)
        assets.media_ratings.save(f.root,row,stars=4,flag='Pick')
        query = 'camera:Canon camera:R50 from:2026-10-01 to:2026-10-01 stars:4+ flag:pick ext:.jpg'
        self.assertEqual(assets.search(f.root,query)[0],1)
        for term in ('stars:5','to:2026-09-30','from:2026-10-02','flag:reject'):
            self.assertEqual(assets.search(f.root,term)[0],0)
        f.path.write_bytes(b'replacement')
        f.build(None)
        self.assertEqual(assets.search(f.root,'flag:pick')[0],0)

    def test_dynamic_rules(self):
        f = self.fixture()
        f.build(None)
        rule = smart.Rule('Live','tag:"Red stage"','Photos')
        smart.save(f.root,rule)
        def count():
            saved, = smart.load(f.root)
            return assets.search(f.root,saved.query,saved.kind,saved.scope)[0]
        for tags,n in [('Stage, Red Stage',1),('Red Stage Left',0)]:
            assets.media_catalog.annotate(f.root,assets.media_catalog.search(f.root)[2],'tags',tags)
            self.assertEqual(count(),n)
        (f.folder/'LA Comic Con.jpg').write_bytes(b'new')
        f.build(None)
        self.assertEqual(assets.search(f.root,smart.BUILTINS[0].query)[0],1)

    def test_group_exclusion(self):
        f = self.fixture()
        (f.folder/'Stage right.jpg').write_bytes(f.original)
        assets.media_identity.index(f.root,f.folder,volumes.key(f.folder),str,None)
        self.assertEqual(assets.search(f.root,'path:photo',scope='Backup review')[:2],(1,1))
        self.assertEqual(assets.search(f.root,'path:photo -path:"Stage right"')[0],0)
        self.assertEqual(assets.search(f.root,'path:photo path:stage')[0],0)

    def test_disconnect(self):
        f = self.fixture(test_camera_import.Camera)
        f.run_plan(f.plan())
        self.assertEqual(assets.search(f.root,scope='Backup review')[0],0)
        f.mounts.pop('archive')
        self.assertEqual(assets.search(f.root,scope='Backup review')[0],1)

    def test_storage_conflicts(self):
        f = self.fixture()
        a,b = smart.Rule('My photos'),smart.Rule('Two')
        smart.save(f.root,a)
        smart.save(f.root,b)
        with self.assertRaises(ValueError): smart.save(f.root,smart.Rule('TWO'),a)
        self.assertEqual(smart.load(f.root),[a,b])
        with self.assertRaises(ValueError): smart.save(f.root,smart.Rule('picks'))
        smart.save(f.root,smart.Rule('Two','ext:jpg'),b)
        with self.assertRaises(ValueError): smart.remove(f.root,b)
        smart.remove(f.root,a)
        self.assertEqual(f.path.read_bytes(),f.original)

    def test_validation_and_dates(self):
        self.assertEqual(smart.conditions('last:2',today=date(2026,1,1))[1],['2025-12-31','2026-01-01'])
        for query in ('stars:6','tag:','from:no','last:0','unknown:abc','"open','flag:yes','a '*33):
            with self.assertRaises(ValueError): smart.conditions(query)
        for rule in smart.BUILTINS:
            smart.conditions(rule.query,rule.kind,rule.scope)
