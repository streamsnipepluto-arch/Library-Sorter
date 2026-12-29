import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

import duplicates
import reclamation as rc
import sorter


class Reclaim(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        context = patch.object(rc.volumes,'online',return_value={'live':self.folder})
        context.start()
        self.addCleanup(context.stop)

    def analyze(self):
        return rc.analyze(self.folder,sorter,lambda _:None,threading.Event())

    def test_empty_is_read_only(self):
        report = self.analyze()
        self.assertEqual(list(self.folder.iterdir()),[])
        self.assertIsNone(report.potential)
        self.assertEqual(report.held,0)
        self.assertEqual(report.rows,[])

    def test_cancellation(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled):
            rc.analyze(self.folder,sorter,lambda _:None,stop)

    def test_index_footprints_and_offline(self):
        db = sqlite3.connect(self.folder/rc.universal_index.CACHE)
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE drives(uid,mount,measured,files,folders,size,issues);
            CREATE TABLE items(uid,parent,name,kind,size,modified,files,folders,project,issue);""")
        db.executemany('INSERT INTO drives VALUES(?,?,1750000000,10,2,300,0)',
                       [('live',str(self.folder)),('offline','D:/')])
        db.executemany("INSERT INTO items VALUES(?,?,?,'File',?,1000000000,1,0,?,'')",
                       [('live','Backup','media.zip',500,0),('live','Downloads','setup.msi',3,0),
                        ('live','Film','final.blend',20,1),('offline','Archive','data.zip',900,0)])
        db.commit()
        report = self.analyze()
        self.assertEqual((report.drives,report.offline),(1,1))
        self.assertEqual([r.risk for r in report.ranked()],['Investigate','Protected','Protected','Offline'])
        self.assertEqual(report.ranked(largest=True)[0].name,'data.zip')
        self.assertEqual(report.ranked('Protected','FINAL')[0].category,'Project dependencies')
        self.assertEqual(len(report.ranked(query='media.zip')),1)
        self.assertIsNone(report.potential)

    def test_saved_guards_do_not_inflate_potential(self):
        db = sqlite3.connect(self.folder/rc.matches.RESULT)
        self.addCleanup(db.close)
        db.executescript('''CREATE TABLE summary(data);
            CREATE TABLE groups(kind,digest,size,files,copies,drives,cached,guard,extra);
            CREATE TABLE members(kind,digest,uid,rel,guard,cached);
            CREATE TABLE roots(uid,mount);''')
        db.execute('INSERT INTO summary VALUES(?)',(json.dumps(dict(mode='Both',measured=1700000000)),))
        db.executemany('INSERT INTO groups VALUES(?,?,1,1,2,1,0,?,?)',
                       [('Directory','a','Backup',200),('File','b','Project,Backup',100),
                        ('File','c','Managed',50),('File','d','Project',20)])
        db.commit()
        report = self.analyze()
        self.assertEqual(report.potential,0)
        self.assertEqual([r.size for r in report.ranked('Protected')],[100,50,20])
        self.assertEqual(report.ranked()[0].category,'Backups')

    def test_corrupt_index_does_not_claim_savings(self):
        (self.folder/rc.matches.RESULT).write_bytes(b'invalid')
        report = self.analyze()
        self.assertIsNone(report.potential)
        self.assertIn('Duplicates unavailable',' '.join(report.notes))
