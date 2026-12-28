from contextlib import closing
import os
import unittest
from unittest.mock import patch

import destinations as dest
import filing_rules
import pipelines as pp
import receipts
import sorter as fs
import test_pipelines as fixtures
import timeline
import volumes
from test_pipelines import photo


class Destinations(unittest.TestCase):
    file=fixtures.PipelineTests.file
    prepare=fixtures.PipelineTests.prepare

    def setUp(self):
        fixtures.PipelineTests.setUp(self)
        self.out=self.base/'Existing'
        self.out.mkdir()

    def save(self,kind,phrase='',target=None):
        dest.save(self.base,self.paths[0],kind,phrase,target or self.out,fs)

    def test_phrases_classify_unrecognized_course_and_business(self):
        self.save(dest.PHRASE,'CS 140')
        self.save(dest.PHRASE,'Berserk Studios')
        self.save(dest.PHRASE,'Web development')
        for name in ['CS140_HW01.pdf','Berserk-Studios quote.pdf','web_development-plan.md',
                     'CS1400.pdf','Berserk Studios passport.pdf','web development CS140.pdf']:
            self.file(name,name.encode())
        rows={r.src.name:r for r in self.prepare()}
        for name in ('CS140_HW01.pdf','Berserk-Studios quote.pdf','web_development-plan.md'):
            self.assertTrue(rows[name].checked,rows[name].reason)
            self.assertEqual(rows[name].dst,self.out/name)
        for name in ('CS1400.pdf','Berserk Studios passport.pdf','web development CS140.pdf'):
            self.assertFalse(rows[name].checked)
        self.assertFalse(list(self.out.iterdir()))

    def test_existing_folder_copy_rerun_and_undo(self):
        self.save('Photos')
        src=self.file('IMG_1.jpg')
        row,=self.prepare()
        self.assertEqual(row.dst,self.out/src.name)
        with receipts.Receipt(self.base,'COPY') as journal:
            self.assertEqual(fs.transfer(row,False,journal),'Verified copy')
        self.assertEqual(self.prepare(),[])
        with patch.object(fs,'rename_new',os.rename):
            self.assertEqual(receipts.undo(self.base,journal.batch,fs.restore_entry)[1],0)
        self.assertTrue(self.out.is_dir())
        self.assertFalse(row.dst.exists())
        self.assertTrue(src.exists())

    def test_priority_nested_sources_and_manual_rules(self):
        self.save('Videos')
        alt=self.base/'Client'
        alt.mkdir()
        self.save(dest.PHRASE,'Berserk',alt)
        src=self.file('Berserk.mov')
        nested=self.file('nested/Other.mov',b'different')
        self.paths.append(volumes.key(nested.parent))
        rows={r.src:r for r in self.prepare()}
        self.assertEqual(rows[src].dst,alt/src.name)
        self.assertIsNone(rows[nested].link)
        rows=self.prepare([filing_rules.Rule('Manual','Suggest folder','00_Inbox',extensions='mov')])
        self.assertTrue(all(not r.link and r.folder=='00_Inbox' for r in rows))

    def test_destination_inside_source_skipped_and_move_restored(self):
        child=self.src/'My video archive'
        child.mkdir()
        self.save('Videos',target=child)
        (child/'existing.mp4').write_bytes(b'already here')
        src=self.file('clip.mov')
        row,=self.prepare()
        with patch.object(fs,'rename_new',os.rename):
            with receipts.Receipt(self.base,'MOVE') as journal:
                self.assertEqual(fs.transfer(row,True,journal),'Moved')
            self.assertFalse(src.exists())
            self.assertEqual(self.prepare(),[])
            self.assertEqual(receipts.undo(self.base,journal.batch,fs.restore_entry)[1],0)
        self.assertEqual(src.read_bytes(),b'abc')
        self.assertEqual((child/'existing.mp4').read_bytes(),b'already here')

    def test_replaced_or_removed_target_fails_closed(self):
        self.save('Photos')
        src=self.file('frame.jpg')
        row,=self.prepare()
        self.out.rename(self.base/'old')
        missing,=self.prepare()
        self.assertEqual(missing.status,'Unchecked')
        self.out.mkdir()
        with receipts.Receipt(self.base,'COPY') as journal,self.assertRaises(ValueError):
            fs.transfer(row,False,journal)
        self.assertTrue(src.exists())
        self.assertFalse(row.dst.exists())
        self.assertFalse(self.root.exists())

    def test_removed_mapping_invalidates_preview(self):
        self.save('Audio')
        self.file('test.wav')
        row,=self.prepare()
        dest.remove(self.base,row.link)
        with receipts.Receipt(self.base,'MOVE') as journal,self.assertRaises(ValueError):
            fs.transfer(row,True,journal)
        self.assertTrue(row.src.exists())
        self.assertIsNone(self.prepare()[0].link)

    def test_protected_and_foreign_destinations(self):
        for target in (self.src,self.base):
            with self.assertRaises(ValueError):
                self.save('Audio',target=target)
        with patch.object(volumes,'key',return_value=('another volume','Existing')),self.assertRaises(ValueError):
            self.save('Audio')
        (self.out/'scene.blend').touch()
        with self.assertRaises(ValueError):
            self.save('Audio')
        self.assertFalse(dest.read(self.base))

    def test_collision(self):
        self.save('Photos')
        src=self.file('IMG_1.jpg')
        (self.out/src.name).write_bytes(b'other bytes')
        row,=self.prepare()
        self.assertEqual(row.status,'Conflict')
        self.assertFalse(row.checked)

    def test_phone_month(self):
        pp.save(self.base,self.paths,pp.PHONE)
        self.save(dest.PHONES)
        self.file('IMG.jpg',photo('2026:09:02 23:59:00'))
        row,=self.prepare()
        self.assertEqual(row.dst,self.out/'2026/09/Photos/IMG.jpg')

    def test_event_preserves_timeline_naming(self):
        pp.save(self.base,self.paths,pp.EVENT)
        self.save(dest.EVENTS)
        self.file('R50/IMG.jpg',photo('2026:09:02 23:59:59'))
        row,=self.prepare()
        plan=timeline.preview([row],{timeline.camera(row):timeline.Clock('R50',2)},'LA',1,timeline.FORMATS[0])
        with closing(receipts.connect(self.base)) as db:
            timeline.stage(plan,[row],fs,db)
        self.assertEqual(row.dst,self.out/'LA COMIC CON/2026-09-03/Photos/R50/LA_0001_R50.jpg')
        with receipts.Receipt(self.base,'COPY') as journal:
            self.assertEqual(fs.transfer(row,False,journal),'Verified copy')
