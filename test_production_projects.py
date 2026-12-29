"""Disposable production revision tests."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import production_projects as projects
import sorter
import volumes


class Projects(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        items = []
        for filename in ('A.mov','B.wav'):
            path = self.root/filename
            path.write_bytes(b'original')
            uid,rel = volumes.key(path)
            items.append(dict(uid=uid,rel=rel,signature=json.dumps(sorter.stamp(path))))
        self.data = dict(version=1,items=items,labels=['Canon','Recorder'],groups=[[[0,0],[1,-500]]],
                         favorites=[[[100,300]],[]],waves=[[40,30],[]],track=1,group=0,pos=150,
                         durations=[3000,2000])

    def test_history_and_reconnection(self):
        self.assertFalse(projects.history(self.root))
        old = projects.save(self.root,'Shoot',self.data)
        self.data['groups'][0][1][1] = 200
        new = projects.save(self.root,'Shoot',self.data)
        self.assertEqual([r[0] for r in projects.history(self.root)],[new,old])
        with patch('volumes.online',return_value={}):
            saved = projects.load(self.root,old)
            self.assertEqual(saved['groups'][0][1][1],-500)
            self.assertEqual(len(projects.unavailable(saved)),2)
            with self.assertRaises(ValueError): projects.save(self.root,'Shoot',saved)
        self.assertFalse(projects.unavailable(saved))
        (self.root/'A.mov').write_bytes(b'replaced footage')
        self.assertEqual(len(projects.unavailable(saved)),1)
        self.assertEqual(len(projects.history(self.root)),2)

    def test_malformed_state(self):
        for change in [dict(pos=-1),dict(groups=[[[0,0],[0,0]]]),dict(favorites=[[[0,3001]],[]]),
                       dict(track=2),dict(version=2),dict(waves=[[-1],[]])]:
            with self.assertRaises(ValueError): projects.save(self.root,'Bad',{**self.data,**change})
        self.assertEqual(projects.history(self.root),[])
