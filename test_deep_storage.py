"""Private synthetic indexes and simulated Windows drive identities."""
import json
import os
from pathlib import Path,PureWindowsPath
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

import deep_storage as deep
import app_cleanup
import review_export
import universal_index


class DeepStorage(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.cache=self.folder/universal_index.CACHE
        self.now=1800000000
        self.db=sqlite3.connect(self.cache)
        self.addCleanup(self.db.close)
        self.db.executescript("""CREATE TABLE drives(uid,mount,measured,files,folders,size,issues);
            CREATE TABLE items(uid,parent,name,kind,size,modified,files,folders,project,issue);""")
        self.db.executemany('INSERT INTO drives VALUES(?,?,?,50,20,100000,3)',
                            [('private-id','C:/',self.now),('off','D:/',self.now)])
        for cm in [patch.dict(os.environ,SystemDrive='C:'),
                   patch.object(deep.volumes,'online',return_value={'private-id':PureWindowsPath('C:/')})]:
            cm.start()
            self.addCleanup(cm.stop)

    def put(self,path,size=1,kind='Directory',uid='private-id',age=181,issue=''):
        p=PureWindowsPath(path)
        self.db.execute('INSERT INTO items VALUES(?,?,?,?,?,?,1,0,0,?)',
            (uid,str(p.parent),p.name,kind,size,(self.now-age*86400)*10**9,issue))

    def analyze(self,**kwargs):
        self.db.commit()
        return deep.analyze(self.folder,software=lambda:([app_cleanup.App('id','Real App')],[]),**kwargs)

    def test_global_and_per_drive_top_100(self):
        for i in range(140):
            self.put(f'folder{i}',i)
            self.put(f'folder{i}/file',i,'File')
        self.put('offline',2,uid='off')
        self.put('denied',9999,issue='access denied')
        a=self.analyze()
        for group in (deep.FOLDERS,deep.FILES):
            self.assertEqual([e.size for e in a.rows(group)],list(range(139,39,-1)))
        self.assertEqual(a.rows(deep.FOLDERS,'off')[0].name,'offline')
        self.assertFalse(a.drives['off']['online'])
        self.assertEqual(a.counts['private-id',deep.FOLDERS],140)

    def test_breakdowns_and_hints(self):
        for path in ['Games/steamapps/common/Example','XboxGames/Example','Games/SteamApps/workshop/content/45',
                     'Users/J/Desktop/Event','Users/J/Downloads/Old','Users/J/AppData/Local/Temp',
                     'Users/J/AppData/Roaming/Adobe','Users/J/AppData/Roaming/Adobe/Common/Media Cache Files','render/blendcache_cut',
                     'Program Files/Real App','Program Files/MaybeOrphan']:
            self.put(path)
        for path in ['Users/J/AppData/Local/Docker/wsl/disk/docker_data.vhdx','wsl/Test/ext4.vhdx',
                     'Archive/old.zip','Archive/setup.exe','Archive/scene.blend1']:
            self.put(path,5,'File')
        self.put('new.msi',1,'File',age=179)
        self.put('project.exe',1,'File')
        a=self.analyze()
        self.assertEqual(len(a.rows(deep.GAMES)),3)
        self.assertEqual(len(a.rows(deep.CACHE)),4)
        self.assertEqual(len(a.rows(deep.DESKTOP)),1)
        self.assertEqual(len(a.rows(deep.DOWNLOADS)),1)
        self.assertEqual(len(a.rows(deep.APPS)),2)
        self.assertEqual(len(a.rows(deep.OLD)),2)
        self.assertEqual({r.category for r in a.rows(deep.DISKS)},{'Docker','Possible WSL'})
        self.assertEqual([e.name for e in a.rows(deep.LEFT)],['MaybeOrphan'])
        partial=deep.analyze(self.folder,software=lambda:([],['partial']))
        self.assertFalse(partial.rows(deep.LEFT))

    def test_share_excludes_raw_names_and_reuses_ids(self):
        self.put('Users/Dana/Desktop/Secret Client',100)
        self.put('Users/Dana/Desktop/Secret Client/private.mov',100,'File')
        self.put('other',10,uid='off')
        a=self.analyze()
        raw=deep.share(a,'private-id')
        for name in ('Secret Client','Dana','private.mov','private-id','C:/','D:/','D2'):
            self.assertNotIn(name,raw)
        data=json.loads(raw)['views']
        self.assertEqual(data[deep.DESKTOP]['top'][0][0],data[deep.FOLDERS]['top'][0][0])
        self.assertEqual(data[deep.FILES]['top'][0][2],data[deep.FOLDERS]['top'][0][0])
        self.assertEqual(data[deep.FILES]['top'][0][3],'Video')
        p=Path(review_export.save(self.folder,raw,True))
        self.assertTrue(p.name.startswith('Deep-storage-'))

    def test_nested_navigation_and_refresh_guard(self):
        self.put('Top/Child')
        self.put('Top/Child/item',3,'File')
        a=self.analyze()
        folder=a.rows(deep.FOLDERS)[0]
        self.assertEqual(deep.children(self.folder,folder,self.now)[0].name,'item')
        with self.assertRaises(ValueError): deep.children(self.folder,folder,self.now-1)

    def test_duplicate_scope_and_incomplete_report(self):
        self.put('one',9,'File')
        self.put('two',9,'File')
        path=self.folder/'duplicates-test.jsonl'
        header=dict(groups=1,candidates=2,include_targets=False,extra_bytes=9,notes=0)
        path.write_text(json.dumps(header)+'\n')
        self.assertIsNone(self.analyze().duplicate)
        path.write_text(json.dumps(header)+'\n'+json.dumps(dict(files=[],sha256='x'))+'\n')
        self.assertIsNone(self.analyze().duplicate)
        group=dict(files=[dict(path=p,volume='off',size=9) for p in ('one','two')],sha256='b'*64,extra_bytes=9)
        path.write_text(json.dumps(header)+'\n'+json.dumps(group)+'\n')
        self.assertEqual(self.analyze().duplicate['extra_bytes'],9)

    def test_cancel_and_no_side_effects(self):
        event=threading.Event()
        event.set()
        self.put('Test')
        self.db.commit()
        before=self.cache.read_bytes()
        with self.assertRaises(deep.duplicates.Cancelled): self.analyze(cancel=event)
        self.assertEqual(before,self.cache.read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError): deep.analyze(Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()),[])
