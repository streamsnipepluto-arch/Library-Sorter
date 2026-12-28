"""Synthetic export fixtures. Never inspect the real installed applications."""
from contextlib import closing
import json
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import app_cleanup as ac
import review_export as export
import universal_index as index


class Reports(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory=Path(tmp.name)
        a=ac.App('secret-key','Test Trial','Example','1',4096)
        b=ac.App('private-key','Audio Driver',family='secret-family')
        self.view=SimpleNamespace(directory=self.directory,apps=[a,b],visible=[a],
                kept={ac.identity(b)},notes=['Packaged apps unavailable','error at private-path'])

    def test_all_and_filtered(self):
        with patch.dict(os.environ,USERNAME='FixtureUser'):
            raw=export.report(self.view)
            data=json.loads(raw)
            self.assertEqual(data['app_count'],2)
            self.assertTrue(data['apps'][1]['protected'])
            self.assertTrue(data['apps'][1]['keep'])
            self.assertEqual(data['apps'][0]['estimated_bytes'],4096)
            self.assertTrue(data['apps'][0]['review_reason'])
            for value in ['secret-key','private-key','secret-family','private-path']:
                self.assertNotIn(value,raw)
            self.assertFalse((self.directory/index.CACHE).exists())
            filtered=json.loads(export.report(self.view,True,False))
            self.assertEqual(filtered['app_count'],1)
            self.assertNotIn('saved_storage',filtered)

    def test_sensitive_app_fields(self):
        with patch.dict(os.environ,USERNAME='FixtureUser'):
            for value in ['FixtureUser tools',r'C:\Users\FixtureUser\Private','FixtureUser@example.org',r'\\server\FixtureUser']:
                self.assertNotIn('FixtureUser',export.clean(value))

    def test_storage_uses_only_fixed_categories(self):
        with closing(index.connect(self.directory)) as db, db:
            db.executescript("""CREATE TABLE drives(uid,mount,measured,files,folders,size,issues);
                CREATE TABLE items(uid,parent,name,kind,size);
                INSERT INTO drives VALUES('private-id','C:',1700000000,3,5,100,4);""")
            for parent,name,size in [('.','Users',80),('.','secret-client',20),
                    ('Users','PersonalName',80),(r'Users\PersonalName','Downloads',40),
                    (r'Users\PersonalName','AppData',40),(r'Users\PersonalName\AppData','Local',35),
                    (r'Users\PersonalName\AppData\Local','Temp',25)]:
                db.execute("INSERT INTO items VALUES('private-id',?,?,'Directory',?)",(parent,name,size))
        raw=export.report(self.view)
        for secret in ('private-id','PersonalName','secret-client'):
            self.assertNotIn(secret,raw)
        d=json.loads(raw)['saved_storage'][0]
        self.assertEqual(d['root_bytes']['Other root entries'],20)
        self.assertEqual(d['within_Users_bytes_all_profiles']['Downloads'],40)
        self.assertEqual(d['within_Users_bytes_all_profiles']['Local Temp (within AppData)'],25)

    def test_unavailable_cache_and_unique_edited_saves(self):
        (self.directory/index.CACHE).write_bytes(b'bad')
        self.assertIn('unavailable',export.storage(self.directory))
        first=Path(export.save(self.directory,'edited'))
        second=Path(export.save(self.directory,'other'))
        self.assertNotEqual(first,second)
        self.assertEqual(first.read_text(),'edited')
        self.assertEqual(first.parent,self.directory/'Share')
