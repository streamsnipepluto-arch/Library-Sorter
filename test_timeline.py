from contextlib import closing
from dataclasses import replace
import os
import unittest
from unittest.mock import patch

import sorter as fs
import pipelines as pp
import receipts
import timeline as tl
import test_pipelines as fixtures
from test_pipelines import photo


class Timeline(unittest.TestCase):
    file=fixtures.PipelineTests.file
    prepare=fixtures.PipelineTests.prepare

    def setUp(self):
        fixtures.PipelineTests.setUp(self)
        pp.save(self.base,self.paths,pp.EVENT)
        self.a=self.file('R50/a.JPG',photo('2026:10:02 23:59:59'))
        self.b=self.file('DJI/b.jpg',photo('2026:10:03 07:00:00','+00:00'))
        self.rows=self.prepare()
        self.clocks={('R50',''):tl.Clock('R50',2,'-07:00'),('DJI',''):tl.Clock('DJI')}

    def plan(self,start=1):
        return tl.preview(self.rows,self.clocks,'LACC',start,tl.FORMATS[0])

    def stage(self,plan):
        with closing(receipts.connect(self.base)) as db:
            tl.stage(plan,self.rows,fs,db)

    def test_corrected_order_and_rollover(self):
        plan=self.plan()
        self.assertEqual([n.dst.name for o,n in plan],['LACC_0001_DJI.jpg','LACC_0002_R50.JPG'])
        self.assertEqual(plan[1][0].dst.name,'a.JPG')
        self.assertIn('2026-10-03',plan[1][1].folder)
        self.assertIn('2026-10-02',plan[1][0].folder)
        self.stage(plan)
        self.assertFalse(self.root.exists())
        self.assertTrue(all(pp.valid_event(r) for r in self.rows))

    def test_missing_zone_and_untrusted_dates(self):
        self.clocks['R50','']=tl.Clock('R50')
        with self.assertRaisesRegex(ValueError,'UTC offset'):
            self.plan()
        for status in ['Missing','Estimate','Conflict','Invalid']:
            self.assertFalse(tl.eligible(replace(self.rows[0],media=replace(self.rows[0].media,status=status))))
        self.assertFalse(tl.eligible(replace(self.rows[0],hold='Duplicate')))
        self.assertFalse(tl.eligible(replace(self.rows[0],checked=False)))

    def test_ties_formats_and_fraction(self):
        for row in self.rows:
            row.media=replace(row.media,date='2026-10-03 12:00:01.123456',status='Local time')
            row.folder=pp.event_folder(row.src,row.event,row.media)
        clocks={key:tl.Clock(key[0]) for key in self.clocks}
        for order in (self.rows,self.rows[::-1]):
            p=tl.preview(order,clocks,'LACC',7,tl.FORMATS[1])
            self.assertEqual(p[0][1].dst.name,'LACC_0007.jpg')
        p[1][0].media=replace(p[1][0].media,date='2026-10-03 12:00:01.123455')
        self.assertEqual(tl.preview(self.rows,clocks,'LACC',9,tl.FORMATS[2])[0][1].dst.name,
                         'LACC_0009_20261003_120001_R50.JPG')

    def test_bad_inputs(self):
        for label,seconds,zone in [('../bad',0,''),('A',86401,''),('A',0,'+14:01')]:
            self.clocks['R50','']=tl.Clock(label,seconds,zone)
            with self.assertRaises(ValueError):
                self.plan()

    def test_atomic_conflict_and_changed_source(self):
        plan=self.plan()
        path=plan[-1][1].dst
        path.parent.mkdir(parents=True)
        path.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError,'already in use'):
            self.stage(plan)
        self.assertEqual(path.read_bytes(),b'keep')
        path.unlink()
        self.a.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Source changed'):
            self.stage(plan)
        self.assertFalse(any(r.naming for r in self.rows))

    def test_verified_copy_rerun_undo_and_late_import(self):
        plan=self.plan()
        self.stage(plan)
        with receipts.Receipt(self.base,'COPY') as journal:
            for r,_ in plan:
                self.assertEqual(fs.transfer(r,False,journal),'Verified copy')
                self.assertEqual(r.src.read_bytes(),r.dst.read_bytes())
            with self.assertRaisesRegex(ValueError,'already used'):
                tl.reserve(journal.db,plan[0][0])
        self.assertEqual(self.prepare(),[])
        self.file('DJI/late.jpg',photo('2026:10:01 00:00:00','+00:00'))
        late,=self.prepare()
        with patch.object(fs,'rename_new',os.rename):
            self.assertEqual(receipts.undo(self.base,journal.batch,fs.restore_entry)[1],0)
        with closing(receipts.connect(self.base)) as db:
            self.assertEqual(tl.next_number(db,late),3)
        self.assertTrue(all(r.src.exists() and not r.dst.exists() for r in self.rows))

    def test_move_undo_restores_original_name(self):
        plan=self.plan()
        self.stage(plan)
        r=plan[1][0]
        data=r.src.read_bytes()
        with patch.object(fs,'rename_new',os.rename):
            with receipts.Receipt(self.base,'MOVE') as journal:
                self.assertEqual(fs.transfer(r,True,journal),'Moved')
            self.assertFalse(self.a.exists())
            self.assertEqual(r.dst.read_bytes(),data)
            self.assertEqual(receipts.undo(self.base,journal.batch,fs.restore_entry)[1],0)
        self.assertFalse(r.dst.exists())
        self.assertEqual(self.a.read_bytes(),data)
