from pathlib import Path
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import duplicates
import media_metadata
from test_media_metadata import apple, box, segment
import filing_rules
import pipelines as pp
import receipts
import sorter as fs
import volumes
import weekly


def photo(stamp,offset=None):
    fields={0x9003:stamp}
    if offset:
        fields[0x9011]=offset
    return b'\xff\xd8'+segment(fields)+b'\xff\xd9'


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.src=self.base/'LA COMIC CON'
        self.src.mkdir()
        self.root=self.base/'Library'
        self.uid,self.rel=volumes.key(self.src)
        self.paths=[(self.uid,self.rel)]

    def file(self,name,data=b'abc'):
        p=self.src/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        return p

    def prepare(self,rules=(),cancel=None):
        with weekly.Index(self.base) as index:
            rows,notes=fs.scan([(self.src,self.root)],index=index,rules=rules)
            media_metadata.enrich(rows,index.db,fs,lambda _:None)
        config=pp.sources(self.paths,index.mounts,pp.load(self.base))
        pp.prepare(rows,config,self.base,index.mounts,fs,notes,cancel=cancel)
        self.notes=notes
        self.filed=index.filed
        return rows

    def test_card_finish_variants_need_review(self):
        data=photo('2026:10:02 15:00:01')
        self.file('Normal/Card.jpg',data)
        self.file('Reverse Holofoil/Card.jpg',data)
        pp.save(self.base,self.paths,pp.EVENT)
        rows=self.prepare()
        self.assertEqual(len(rows),2)
        for row in rows:
            self.assertFalse(row.checked)
            self.assertEqual(row.status,'Review')
            self.assertIn('Shared image',row.reason)

    def test_real_event_copy_rerun_and_undo(self):
        video=box(b'moov',apple(dict(creationdate='2026-10-02T23:59:00-0700')))
        original=self.file('R50/take.mp4',video)
        pp.save(self.base,self.paths,pp.EVENT)
        row,=self.prepare()
        self.assertTrue(row.checked)
        self.assertEqual(row.dst,self.root/pp.EVENT_ROOT/'LA COMIC CON/2026-10-02/Video/R50/take.mp4')
        self.assertFalse(self.root.exists())
        with receipts.Receipt(self.base,'COPY') as log:
            self.assertEqual(fs.transfer(row,False,log),'Verified copy')
        self.assertEqual(row.dst.read_bytes(),original.read_bytes())
        self.assertEqual(self.prepare(),[])
        self.assertEqual(self.filed,1)
        self.file('phone/renamed.mp4',video)
        other,=self.prepare()
        self.assertEqual(other.status,'Duplicate')
        self.assertFalse(other.checked)
        with patch.object(fs,'rename_new',os.rename):
            self.assertEqual(receipts.undo(self.base,log.batch,fs.restore_entry)[1],0)
        self.assertFalse(row.dst.exists())
        self.assertEqual(original.read_bytes(),video)
        self.assertEqual(sum(r.checked for r in self.prepare()),1)

    def test_overlap_most_specific_wins(self):
        file=self.file('sub/test.mov')
        nested=volumes.key(file.parent)
        pp.save(self.base,self.paths,pp.EVENT)
        pp.save(self.base,[nested],pp.REVIEW)
        self.paths.insert(0,nested)
        row,=self.prepare()
        self.assertEqual(row.status,'Review')
        self.assertFalse(row.checked)
        self.assertEqual(pp.sources([nested],{self.uid:Path('Other')},pp.load(self.base)),
                         {(self.uid,Path('Other')/nested[1]):pp.REVIEW})

    def test_protected_project_and_live_pair(self):
        for name in ('model/scene.blend','model/x.jpg','phone/img.jpg','phone/img.mov','clip/x.mp4'):
            self.file(name)
        row,=self.prepare()
        self.assertEqual(row.src.name,'x.mp4')
        self.assertEqual(len(self.notes),2)

    def test_rule_precedence_and_nonmedia(self):
        pp.save(self.base,self.paths,pp.EVENT)
        for i,name in enumerate(['x.mp4','y.jpg','z.wav','Resume.pdf']):
            self.file(name,bytes([i]))
        rules=[filing_rules.Rule('Manual','Review',extensions='jpg'),
               filing_rules.Rule('Leave','Exclude',extensions='wav'),
               filing_rules.Rule('Send','Suggest folder','00_Inbox',extensions='mp4')]
        rows={r.src.name:r for r in self.prepare(rules)}
        self.assertEqual(rows['x.mp4'].folder,'00_Inbox')
        self.assertTrue(rows['x.mp4'].checked)
        self.assertFalse(rows['y.jpg'].checked)
        self.assertFalse(rows['Resume.pdf'].checked)
        self.assertNotIn('z.wav',rows)

    def test_weekly_checks_only_unambiguous_files(self):
        for i,name in enumerate(['Resume.pdf','travel.mov','unknown.txt','passport.jpg','blank.jpg']):
            self.file(name,b'' if i==4 else bytes([i]))
        rows=self.prepare()
        self.assertEqual({r.src.name for r in rows if r.checked},{'Resume.pdf','travel.mov'})
        self.assertFalse(self.root.exists())

    def test_hash_failures_held(self):
        self.file('one.mov')
        self.file('two.mov')
        with patch.object(fs,'digest',side_effect=OSError('read failure')):
            self.assertEqual([r.status for r in self.prepare()],['Unchecked','Unchecked'])

    def test_same_name_different_bytes(self):
        self.file('R50/IMG.jpg',photo('2026:10:02 15:00:01'))
        self.file('DJI/IMG.jpg',photo('2026:10:02 15:00:02'))
        rows=self.prepare()
        self.assertTrue(all(r.status=='Conflict' and not r.checked for r in rows))
        pp.save(self.base,self.paths,pp.EVENT)
        self.assertEqual(sum(r.checked for r in self.prepare()),2)

    def test_existing_target_and_changed_input(self):
        src=self.file('test.mov')
        row,=self.prepare()
        row.dst.parent.mkdir(parents=True)
        row.dst.write_bytes(b'xxx')
        self.assertEqual(self.prepare()[0].status,'Conflict')
        row.dst.write_bytes(b'abc')
        self.assertEqual(self.prepare()[0].status,'Duplicate')
        row.dst.unlink()
        src.write_bytes(b'changed')
        with receipts.Receipt(self.base,'COPY') as log,self.assertRaises(ValueError):
            fs.transfer(row,False,log)
        self.assertFalse(row.dst.exists())

    def test_event_destination_tampering(self):
        self.file('x.mov')
        pp.save(self.base,self.paths,pp.EVENT)
        row,=self.prepare()
        row.folder+='/../Other'
        with self.assertRaises(ValueError):
            fs.apply(row)
        self.assertFalse(self.root.exists())

    def test_inbox_nested_cameras_events_and_local_midnight(self):
        pp.save(self.base,self.paths,pp.INBOX)
        self.file('LA COMIC CON/R50/Card 1/a.jpg',photo('2026:10:02 23:59:59','-07:00'))
        self.file('LA COMIC CON/iPhone/b.mov',box(b'moov',apple(dict(creationdate='2026-10-03T00:00:00-0700'))))
        self.file('Studio session/DJI/c.jpg',photo('2026:10:02 14:02:10'))
        rows=self.prepare()
        targets={r.dst.relative_to(self.root/pp.EVENT_ROOT).as_posix() for r in rows}
        self.assertEqual(targets,{'LA COMIC CON/2026-10-02/Photos/R50/Card 1/a.jpg',
                                  'LA COMIC CON/2026-10-03/Video/iPhone/b.mov',
                                  'Studio session/2026-10-02/Photos/DJI/c.jpg'})
        self.assertTrue(all(r.checked and pp.valid_event(r) for r in rows))
        self.assertIn('2 events · 3 shooting days',pp.summary(rows,0,0,[]))
        self.assertFalse(self.root.exists())

    def test_inbox_ambiguous_folder_and_loose_file(self):
        pp.save(self.base,self.paths,pp.INBOX)
        for name in ('DJI Pocket 3/clip.mov','R50/day 1/pic.jpg','loose.jpg','2026-01-01/image.jpg'):
            self.file(name,photo('2026:10:02 12:00:00'))
        rows=self.prepare()
        self.assertEqual(len(rows),4)
        self.assertTrue(all(r.status=='Review' and not r.checked for r in rows))

    def test_inbox_explicit_source_and_user_rule_win(self):
        pp.save(self.base,self.paths,pp.INBOX)
        p=self.file('LA COMIC CON/R50/pic.jpg',photo('2026:10:02 13:00:00'))
        self.file('LA COMIC CON/iPhone/test.mov',b'example')
        nested=volumes.key(p.parent)
        self.paths.append(nested)
        pp.save(self.base,[nested],pp.REVIEW)
        rows=self.prepare([filing_rules.Rule('Inbox','Suggest folder','00_Inbox',extensions='mov')])
        self.assertEqual({r.src.name:r.folder for r in rows},{'pic.jpg':'','test.mov':'00_Inbox'})

    def test_weak_dates_are_never_automatically_checked(self):
        pp.save(self.base,self.paths,pp.EVENT)
        self.file('unknown.jpg',b'\xff\xd8\xff\xd9')
        self.file('bad.jpg',photo('2026:02:30 09:00:00'))
        self.file('header.mov',box(b'moov',box(b'mvhd',bytes(4)+(3800000000).to_bytes(4,'big'))))
        self.file('conflict.jpg',photo('2026:10:01 23:00:00')[:-2]+segment(
            {0x9003:'2026:10:02 12:00:00'})+b'\xff\xd9')
        rows=self.prepare()
        self.assertEqual({r.media.status for r in rows},{'Missing','Invalid','Estimate','Conflict'})
        self.assertTrue(all(not r.checked and '/Undated/' in r.folder for r in rows))
        self.assertIn('4 undated',pp.event_summary(rows))

    def test_changed_date_fails_destination_validation(self):
        pp.save(self.base,self.paths,pp.EVENT)
        self.file('pic.jpg',photo('2026:12:31 23:59:59'))
        row,=self.prepare()
        row.folder=row.folder.replace('2026-12-31','2027-01-01')
        self.assertFalse(pp.valid_event(row))
        with self.assertRaises(ValueError):
            fs.apply(row)
        self.assertFalse(self.root.exists())

    def test_cancel(self):
        self.file('x.mov')
        cancel=threading.Event()
        cancel.set()
        with self.assertRaises(duplicates.Cancelled):
            self.prepare(cancel=cancel)
        self.assertFalse(self.root.exists())
