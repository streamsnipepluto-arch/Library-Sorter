import csv
from datetime import date
from pathlib import Path
import tempfile
import unittest

import content_calendar as cal


def fixture(folder,count=3):
    folder.mkdir()
    path = folder/'Deliveries.csv'
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        out = csv.writer(f)
        out.writerow(['File','Platforms','Estimated lines','Audio peak','Tracking samples to review','Subtitle files'])
        for i in range(1,count+1):
            for j,target in enumerate(['YouTube Shorts / Instagram Reels','TikTok'],1):
                name = f'{i:02d}-Helmet-{i}-{j:02d}'
                for ext in ['.mp4','.srt']: (folder/(name+ext)).write_bytes(b'fixture')
                out.writerow([name+'.mp4',target,int(i==2),'No',int(i==3),name+'.srt'])
    return path


class Calendar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = fixture(self.root/'Batch')
        self.day = date(2026,12,31)
        self.assertEqual(cal.schedule(self.root,self.path,self.day),3)
        self.posts = cal.week(self.root,self.day)

    def test_rollover_and_duplicates(self):
        self.assertEqual(len(self.posts),3)
        self.assertEqual(self.posts[2]['slot'],'2027-01-01 12:00')
        self.assertEqual(cal.schedule(self.root,self.path,self.day),0)
        cal.schedule(self.root,fixture(self.root/'Next',1),self.day)
        self.assertEqual(cal.week(self.root,self.day)[3]['slot'],'2027-01-01 18:00')

    def test_ready_only_and_changed(self):
        self.assertRaises(ValueError,cal.prepare,self.root,self.day,self.root)
        p = self.posts[1]
        title = '=test '+('á'*90)
        cal.change(self.root,p,p['slot'],title,'Text, more;\nMore','Ready')
        result = cal.prepare(self.root,self.day,self.root)
        with (result/'Publishing.csv').open(encoding='utf-8-sig') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]['Title'],"'"+title)
        ics = (result/'Publishing.ics').read_bytes()
        self.assertEqual(ics.count(b'BEGIN:VEVENT'),1)
        self.assertTrue(all(len(line)<=75 for line in ics.splitlines()))
        (self.path.parent/'02-Helmet-2-01.mp4').unlink()
        self.assertRaises(ValueError,cal.prepare,self.root,self.day,self.root)

    def test_conflict_and_remove(self):
        p,q = self.posts[:2]
        self.assertRaises(ValueError,cal.change,self.root,p,q['slot'],'X','','Ready')
        cal.remove(self.root,p)
        self.assertRaises(ValueError,cal.change,self.root,p,p['slot'],'X','','Draft')
        self.assertTrue((self.path.parent/'01-Helmet-1-01.mp4').exists())

    def test_invalid_receipt(self):
        self.path.write_text('File,Platforms\n../01-test-01.mp4,TikTok\n')
        self.assertRaises(ValueError,cal.schedule,self.root,self.path,self.day)
