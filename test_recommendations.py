import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import archive_index
import recommendations as rec
import sorter
import storage
import transfer_plan
import volumes


class Recommendations(unittest.TestCase):
    def setUp(self):
        self.root=Path('A')
        self.now=1800000000
        self.data=storage.Snapshot(self.now,{},dict(a=self.root,b=Path('B')),{},[],[],None)
        self.folder=self.root/'Film'
        self.data.coverage['a',self.folder]=1
        self.add(self.folder/'movie.mp4',50)

    def add(self,p,n,mtime=1):
        self.data.rows.append(sorter.Row(p,Path('Library'),(1,2,n,mtime),'','',volume='a'))

    def suggest(self,months=12):
        stats=storage.breakdown(self.data.rows,'a',self.now,months)
        return rec.suggest(self.data,'a',stats,months)

    def disk(self,uid,free,age=0):
        self.data.history[uid]=[storage.Reading('2027-01-15',10**12,10**12-free,free,self.now-age)]

    def test_complete_parent_or_eligible_child(self):
        sub=self.folder/'shoot'
        self.data.coverage['a',self.folder]=2
        self.data.coverage['a',sub]=1
        self.add(sub/'still.jpg',80)
        self.assertEqual([(x.path,x.size) for x in self.suggest()],[(self.folder,130)])
        self.data.coverage['a',self.folder]=3
        self.assertEqual([x.path for x in self.suggest()],[sub])
        self.data.coverage['a',sub]=2
        self.assertEqual(self.suggest(),[])

    def test_age_change_and_zero_size(self):
        self.data.coverage['a',self.folder]=2
        self.add(self.folder/'clip.mp4',4,(self.now-250*86400)*10**9)
        self.assertEqual(self.suggest(),[])
        self.assertEqual(self.suggest(6)[0].size,54)
        self.data.coverage['a',self.folder]=3
        self.add(self.folder/'empty.txt',0)
        self.assertEqual(self.suggest(6),[])

    def test_target_current_distinct_online_and_reserved(self):
        self.disk('a',10**11)
        self.disk('offline',10**11)
        self.disk('b',rec.RESERVE+49)
        self.assertIsNone(self.suggest()[0].target)
        self.disk('b',rec.RESERVE+50)
        self.assertEqual(self.suggest()[0].target,'b')
        self.data.mounts['c']=Path('C')
        self.disk('c',rec.RESERVE+51)
        self.assertEqual(self.suggest()[0].target,'c')
        self.disk('c',rec.RESERVE+51,1)
        self.assertEqual(self.suggest()[0].target,'b')
        del self.data.mounts['a']
        self.assertEqual(self.suggest(),[])

    def test_index_outermost_and_missing(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        self.assertEqual(rec.indexed(db,self.data.mounts),())
        archive_index.schema(db)
        for rel in ('Film/a.blend','Film/sub/b.psd','Film/sub/c.jpg','Film/missing.jpg','../bad.blend'):
            db.execute(archive_index.UPSERT,archive_index.record('a',rel,(1,2,30,4),self.now,'Archive'))
        db.execute("UPDATE catalog SET missing=1 WHERE name='missing.jpg'")
        self.data.projects=rec.indexed(db,self.data.mounts)
        self.assertEqual([(x.kind,x.size) for x in self.suggest()],[('Project',90)])

    def test_report_evidence_no_transfer(self):
        group=dict(sha256='f'*64,files=[dict(path='A/a.jpg',volume='a',size=90),
                    dict(path='B/a.jpg',volume='b',size=90)],extra_bytes=90)
        with tempfile.TemporaryDirectory() as d:
            header=dict(groups=1,notes=0,candidates=2,extra_bytes=90,include_targets=True)
            (Path(d)/'duplicates-1.jsonl').write_text(json.dumps(header)+'\n'+json.dumps(group)+'\n')
            self.data.report=storage.last_report(Path(d))
        self.disk('b',2**32)
        first,second=self.suggest()
        self.assertEqual((first.kind,first.size,first.target),('Duplicates',90,None))
        self.assertEqual(second.target,'b')
        self.assertIsNone(rec.duplicate(dict(group,sha256='bad')))
        self.assertIsNone(rec.duplicate(dict(group,files=group['files'][:1]*2)))
        group['files'][0]['size']=12
        self.assertIsNone(rec.duplicate(group))

    def test_real_scan_accounts_for_unknown_files(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'shoot'
            src.mkdir()
            file=src/'clip.mp4'
            file.write_bytes(b'clip')
            os.utime(file,(1000000000,1000000000))
            uid,rel=volumes.key(src)
            mounts={uid:Path(src.anchor)}
            blocked=sorter.blocked
            with patch.object(volumes,'online',return_value=mounts), patch.object(sorter,'blocked',
                    lambda n:n.lower()!='appdata' and blocked(n)):
                def scan():
                    snap=storage.collect(Path(d),[(uid,rel)],sorter,lambda _:None)
                    return rec.suggest(snap,uid,storage.breakdown(snap.rows,uid,snap.measured,12),12)
                self.assertEqual(scan()[0].size,4)
                (src/'metadata.unknown').touch()
                self.assertEqual(scan(),[])

    def test_wrong_destination_cannot_enter_plan(self):
        planner=MagicMock(suggested='b',destination=None)
        with patch.object(volumes,'online',return_value=self.data.mounts), \
                patch.object(transfer_plan.filedialog,'askdirectory',return_value='C/target'), \
                patch.object(volumes,'key',return_value=('c','target')), \
                patch.object(transfer_plan.messagebox,'showerror') as error:
            transfer_plan.Planner.pick(planner,False)
            error.assert_called_once()
            self.assertIsNone(planner.destination)

    def test_project_move_rejected_even_without_live_marker(self):
        disk=MagicMock(free=2**32)
        route=transfer_plan.Route((),disk,disk,10,force_copy=True)
        with self.assertRaises(ValueError):
            transfer_plan.execute(route,True,None,None,None)
