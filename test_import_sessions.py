"""Session grouping is advisory and uses embedded clocks only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest

import duplicates
import import_sessions as sessions
import media_metadata as media
import pipelines
import sorter
from test_media_metadata import apple,box,segment


def sample(name,stamp,model='Canon EOS R50',status='Capture'):
    top=Path('Downloads')
    return sorter.Row(top/name,Path('Library'),(1,2,50,4),'Photos','Test',checked=True,
        volume='drive',origin=top,media=media.Capture(stamp,'EXIF original','',model,status))


class Sessions(unittest.TestCase):
    def test_embedded_models_and_iphone_import(self):
        with TemporaryDirectory() as tmp:
            for name,data,expected in [
                ('photo.jpg',b'\xff\xd8'+segment({271:'Canon',272:'Canon EOS R50',
                    0x9003:'2026:12:27 15:00:00'})+b'\xff\xd9','Canon EOS R50'),
                ('video.mov',box(b'moov',apple(dict(make='Apple',model='iPhone 15 Pro',
                    creationdate='2026-12-28T23:55:00-0800'))),'Apple iPhone 15 Pro')]:
                path=Path(tmp)/name
                path.write_bytes(data)
                row=sample(name,'')
                row.media=media.extract(path,len(data))
                self.assertEqual(sessions.device(row)[0],expected)
                session,=sessions.build([row])
                if name.endswith('.mov'):
                    self.assertIn('iPhone · 2026-12-28 23-55',session.suggested)
                    self.assertIn('-08:00',session.clock)
                self.assertEqual(path.read_bytes(),data)

    def test_mixed_cameras_boundary_and_gap_preserve_rows(self):
        rows=[sample('LA COMIC CON/Card A/a.jpg','2026-12-28 10:00:00'),
              sample('LA COMIC CON/Card B/b.mp4','2026-12-28 11:30:00','DJI Osmo'),
              sample('LA COMIC CON/Card B/c.mp4','2026-12-28 13:00:01')]
        before=[vars(r).copy() for r in rows]
        a,b=sessions.build(rows[::-1])
        self.assertEqual(a.items,tuple(rows[:2]))
        self.assertEqual(a.size,100)
        self.assertEqual(a.suggested,'LA COMIC CON · 2026-12-28 10-00')
        self.assertEqual(len(a.devices),2)
        self.assertEqual(len(sessions.build(rows,30)),3)
        self.assertEqual(len(sessions.build(rows,180)),1)
        self.assertEqual(before,[vars(r) for r in rows])

    def test_separate_offsets_dates_drives_and_events(self):
        rows=[sample('Shoot A/a.jpg','2026-12-28 23:59:59-08:00'),
              sample('Shoot A/b.jpg','2026-12-29 00:00:01-08:00'),
              sample('Shoot A/c.jpg','2026-12-28 23:59:59'),
              sample('Shoot A/d.jpg','2026-12-28 23:59:59-07:00'),
              sample('Shoot B/e.jpg','2026-12-28 23:59:59-08:00'),
              sample('Shoot A/f.jpg','2026-12-28 23:59:59-08:00')]
        rows[-1].volume='other'
        self.assertEqual(len(sessions.build(rows)),6)

    def test_uncertain_dates_and_hints(self):
        rows=[sample(f'IMG_{n}.heic','2026-10-01 15:00:00','',status)
              for n,status in enumerate(('Estimate','Missing','Conflict','Invalid','Unavailable'))]
        rows.append(sample('DJI_0001.MP4','bad',''))
        self.assertEqual(sessions.device(rows[0])[0],'Unknown device')
        self.assertEqual(sessions.device(rows[-1])[1],'Filename only')
        group,=sessions.build(rows+[sample('resume.pdf','')])
        self.assertEqual(group.clock,'Check dates')
        self.assertEqual(len(group.items),6)
        self.assertIsNone(group.start)

    def test_live_pair_never_splits(self):
        photo=sample('IMG_1.heic','2026-12-28 23:59:59','iPhone 16')
        movie=sample('IMG_1.mov','2026-12-29 00:00:01','')
        photo.partner,movie.partner=movie.src,photo.src
        photo.pipeline=movie.pipeline=pipelines.PHONE
        group,=sessions.build([movie,photo])
        self.assertEqual(group.items,(photo,movie))
        self.assertEqual(group.start.day,28)
        movie.hold='Conflict'
        self.assertIsNone(sessions.build([photo,movie])[0].start)
        self.assertIsNone(sessions.build([photo])[0].start)

    def test_cancel(self):
        stop=threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled):
            sessions.build([sample('clip.mov','')],cancel=stop)
