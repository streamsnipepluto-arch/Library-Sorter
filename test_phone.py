import os
import unittest
from unittest.mock import patch

import filing_rules
import media_metadata
import phone
import pipelines as pp
import receipts
import selection
import sorter as fs
import test_pipelines as fixtures
import weekly
from test_media_metadata import apple, box
from test_pipelines import photo


def clip(t):
    return box(b'moov',apple(dict(creationdate=t)))


class Phone(unittest.TestCase):
    file=fixtures.PipelineTests.file

    def setUp(self):
        fixtures.PipelineTests.setUp(self)
        pp.save(self.base,self.paths,pp.PHONE)

    def prepare(self,rules=()):
        with weekly.Index(self.base) as index:
            config=pp.sources(self.paths,index.mounts,pp.load(self.base))
            rows,self.notes=fs.scan([(self.src,self.root)],index=index,rules=rules,config=config)
            media_metadata.enrich(rows,index.db,fs,lambda _:None)
            pp.prepare(rows,config,self.base,index.mounts,fs,self.notes)
            self.filed=index.filed
        return rows

    def pair(self,stamp='2026-12-01T00:00:00-0800'):
        self.file('DCIM/100APPLE/IMG_1.JPG',photo('2026:11:30 23:59:59','-08:00'))
        self.file('DCIM/100APPLE/IMG_1.MOV',clip(stamp))

    def test_pair_copy_rerun_new_month_and_undo(self):
        self.pair()
        rows=self.prepare()
        self.assertEqual(len(rows),2)
        self.assertFalse(self.root.exists())
        with receipts.Receipt(self.base,'COPY') as log:
            for r in rows:
                self.assertTrue(r.checked)
                self.assertEqual(r.folder,phone.ROOT+'/2026/11/Live Photos')
                self.assertEqual(fs.transfer(r,False,log),'Verified copy')
                self.assertEqual(r.src.read_bytes(),r.dst.read_bytes())
        self.assertEqual(self.prepare(),[])
        self.assertEqual(self.filed,2)
        self.file('DCIM/100APPLE/IMG_2.MOV',clip('2026-12-24T15:05:00-0800'))
        late,=self.prepare()
        self.assertEqual(late.folder,phone.ROOT+'/2026/12/Videos')
        with patch.object(fs,'rename_new',os.rename):
            self.assertEqual(receipts.undo(self.base,log.batch,fs.restore_entry)[1],0)
        self.assertTrue(all(r.src.exists() and not r.dst.exists() for r in rows))

    def test_pair_controls_and_change(self):
        self.pair()
        rows=self.prepare()
        batch=selection.Batch(rows)
        batch.toggle(rows[0].src)
        batch.apply()
        self.assertFalse(any(r.checked for r in rows))
        with receipts.Receipt(self.base,'COPY') as log:
            with self.assertRaises(ValueError):
                fs.transfer(rows[0],True,log)
            rows[1].src.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'companion changed'):
                fs.transfer(rows[0],False,log)
        self.assertFalse(self.root.exists())

    def test_still_date_with_missing_video_date(self):
        self.file('IMG_3.jpeg',photo('2024:02:29 12:34:56'))
        self.file('IMG_3.mov',box(b'moov',b''))
        rows=self.prepare()
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r.checked and r.folder.endswith('2024/02/Live Photos') for r in rows))

    def test_pair_conflict_blocks_both(self):
        self.pair()
        target=self.prepare()[0].dst
        target.parent.mkdir(parents=True)
        target.write_bytes(b'occupied')
        rows=self.prepare()
        self.assertEqual({r.status for r in rows},{'Conflict','Review'})
        self.assertFalse(any(r.checked for r in rows))

    def test_excluded_companion(self):
        self.pair()
        r,=self.prepare([filing_rules.Rule('Skip','Exclude',extensions='mov')])
        self.assertEqual(r.status,'Review')
        self.assertFalse(r.checked)

    def test_conflicting_clocks(self):
        self.pair('2026-12-01T12:00:00-0800')
        rows=self.prepare()
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r.status=='Review' and not r.checked for r in rows))

    def test_screen_dates_and_nonmedia(self):
        self.file('Screenshot_20260228-150000.png',b'\x89PNG\r\n\x1a\n')
        self.file('Screenshots/IMG_2.jpg',photo('2025:01:01 00:00:02','+11:00'))
        self.file('IMG_3.jpg',photo('2026:12:31 23:59:59','-08:00'))
        self.file('Screenshot 2026-02-29.png',b'\x89PNG\r\n\x1a\n'+box(b'IEND',b''))
        self.file('notes.pdf')
        rows={r.src.name:r for r in self.prepare()}
        for name,end in [('Screenshot_20260228-150000.png','2026/02/Screenshots'),
                         ('IMG_2.jpg','2025/01/Screenshots'),('IMG_3.jpg','2026/12/Photos')]:
            self.assertEqual(rows[name].folder,phone.ROOT+'/'+end)
            self.assertTrue(rows[name].checked)
        unknown=rows['Screenshot 2026-02-29.png']
        self.assertTrue(pp.needs_date(unknown))
        self.assertFalse(unknown.checked)
        self.assertFalse(rows['notes.pdf'].checked)
        self.assertIn('2 screenshots',phone.summary(rows.values()))

    def test_project_and_sidecar_protection(self):
        self.file('DCIM/work/x.blend')
        self.file('DCIM/work/y.jpg')
        self.file('DCIM/IMG_2.AAE')
        self.file('DCIM/IMG_2.JPG')
        self.file('DCIM/IMG_E2.JPG')
        self.file('DCIM/free.JPG',photo('2026:05:05 11:11:11'))
        row,=self.prepare()
        self.assertEqual(row.src.name,'free.JPG')
        self.file('DCIM/free.AAE')
        with receipts.Receipt(self.base,'COPY') as log,self.assertRaises(ValueError):
            fs.transfer(row,False,log)

    def test_scope_and_tamper(self):
        self.pair()
        self.assertEqual(fs.scan([(self.src,self.root)])[0],[])
        row=self.prepare()[0]
        row.folder=phone.ROOT+'/../../Bad'
        with self.assertRaises(ValueError):
            fs.apply(row)
        self.assertFalse(self.root.exists())
