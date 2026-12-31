"""Copy source selection and offline editorial behavior."""
import json
from pathlib import Path
import tempfile
import unittest

import content_calendar
import post_copy as copy


class PostCopy(unittest.TestCase):
    def test_local_subtitles_and_stale_skip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'01-helmet-01.srt'
            path.write_text('1\n00:00:00,000 --> 00:00:01,000\nClay &amp;\nsilicone.\n',encoding='utf-8')
            vtt = path.with_suffix('.vtt')
            vtt.write_text('WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nClay &amp; silicone.\n',encoding='utf-8')
            files = {p.name:content_calendar.signature(p) for p in (path,vtt)}
            post = dict(batch=folder,assets=json.dumps([dict(files=files)]*2))
            self.assertEqual(copy.subtitles(post),('Clay & silicone.',path.name))
            path.write_text('changed')
            self.assertEqual(copy.subtitles(post),('Clay & silicone.',vtt.name))
            vtt.unlink()
            self.assertEqual(copy.subtitles(post),('',''))

    def test_distinct_and_relevant(self):
        lines = 'One mistake can ruin the mold. Seal the clay first. Why silicone?'
        drafts = copy.suggestions('Our helmet build',lines)
        self.assertEqual(len({d.title for d in drafts}),3)
        self.assertEqual(drafts[0].title,'One mistake can ruin the mold.')
        self.assertEqual(drafts[2].title,'Why silicone?')
        self.assertIn('#MoldMaking',drafts[0].tags)
        self.assertNotIn('#Photography',drafts[0].tags)
        self.assertIn('Seal the clay first.',drafts[0].description)

    def test_brief_and_existing_links(self):
        self.assertRaises(ValueError,copy.suggestions,'  ','')
        versions = copy.suggestions('Photography at sunset','')
        self.assertEqual(len(versions),3)
        self.assertTrue(all(v.title and v.description for v in versions))
        text = copy.combine('Studio update','#BerserkStudios photography #Photography',
                            'https://example.org/project\n#berserkstudios')
        self.assertEqual(text.casefold().count('#berserkstudios'),1)
        self.assertEqual(text.casefold().count('#photography'),1)
        self.assertIn('https://example.org/project',text)
        self.assertRaises(ValueError,copy.combine,'Text','a-b')

    def test_unsupported_paths(self):
        post = dict(batch='.',assets=json.dumps([dict(files={'../file.srt':[2,3]})]))
        self.assertEqual(copy.subtitles(post),('',''))
