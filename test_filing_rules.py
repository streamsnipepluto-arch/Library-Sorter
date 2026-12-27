"""Rule decisions, preset storage, and end-to-end previews with disposable files."""
from dataclasses import replace
from datetime import datetime
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import duplicates
import filing_rules as fr
import selection
import sorter as s
import volumes
import weekly

DEST='05_Media/03_Screenshots'
ALT='08_Resources/01_Books'


def route(name='Capture',dest=DEST,**conditions):
    return fr.Rule(name,'Suggest folder',dest,**conditions)


class Rules(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.src=self.base/'Inbox'
        self.logs=self.base/'reports'
        self.src.mkdir()
        self.logs.mkdir()
        self.path=self.src/'Capture_01.PNG'
        self.path.write_bytes(b'image')
        self.sig=(1,2,1048576,int(datetime(2026,12,26,23,59).timestamp())*10**9)
        block=s.blocked
        mock=patch.object(s,'blocked',lambda n:n.lower()!='appdata' and block(n))
        mock.start()
        self.addCleanup(mock.stop)

    def preview(self,full=False):
        with weekly.Index(self.logs,full) as index:
            rows,notes=s.scan([(self.src,self.base/'Library')],index=index)
        return index,rows,notes

    def preset(self,*rules):
        config=fr.load(self.logs)
        config.create('Studio')
        config.rules.extend(rules)
        config.save(self.logs,s.DIRS)
        return config

    def test_and_conditions_inclusive(self):
        rule=route(pattern='capture_??.*',extensions='.JPG, png',parent='INBOX',
                   minimum='1',maximum='1',after='2026-12-26',before='2026-12-26')
        self.assertTrue(rule.matches(self.path,self.sig))
        for changes in [dict(extensions='pdf'),dict(parent='Other'),dict(pattern='a*'),
                        dict(minimum='0',maximum='.99'),dict(after='2026-12-27',before=''),
                        dict(enabled=False)]:
            self.assertFalse(replace(rule,**changes).matches(self.path,self.sig))

    def test_invalid_conditions(self):
        for conditions in [{},dict(minimum='nan'),dict(minimum='-1'),dict(maximum='inf'),
                           dict(minimum='3',maximum='2'),dict(extensions='*.pdf'),
                           dict(pattern='../*'),dict(after='2026-02-30'),
                           dict(after='2026-05-01',before='2025-05-01')]:
            with self.assertRaises(ValueError): route(**conditions)

    def test_priority_and_overlaps(self):
        first=route(pattern='*')
        second=fr.Rule('Keep out','Exclude',extensions='png')
        args=self.path,self.sig,('','No match')
        folder,why,names=fr.decide(*args,[first,second],s)
        self.assertEqual((folder,names),(DEST,('Capture','Keep out')))
        self.assertIsNone(fr.decide(*args,[second,first],s)[0])
        self.assertEqual(fr.decide(*args,[replace(second,enabled=False),first],s)[2],('Capture',))

    def test_draft_cancel_and_copy(self):
        saved=self.preset(route(pattern='*.png'))
        saved.create('Working',True)
        saved.rules.clear()
        self.assertEqual(len(saved.sets['Studio']),1)
        self.assertEqual(fr.load(self.logs).active,'Studio')

    def test_stale_editor(self):
        stale=fr.load(self.logs)
        self.preset(route(pattern='*'))
        with self.assertRaises(ValueError): stale.save(self.logs,s.DIRS)

    def test_untrusted_destination(self):
        for target in ('../escape','D:/Other','00_Inbox/../../Other'):
            with self.assertRaises(ValueError): self.preset(route(dest=target,pattern='*'))
            self.assertEqual(fr.load(self.logs).active,fr.BUILTIN)

    def test_saved_preset_reset_and_cache(self):
        _,rows,_=self.preview()
        original=rows[0].folder
        config=self.preset(route(pattern='*'))
        index,rows,_=self.preview()
        self.assertEqual(index.cached,1)
        self.assertEqual(rows[0].folder,DEST)
        self.assertFalse(rows[0].checked)
        config.active=fr.BUILTIN
        config.save(self.logs,s.DIRS)
        self.assertEqual(self.preview()[1][0].folder,original)

    def test_exclusion_even_in_full_preview(self):
        self.preset(fr.Rule('Skip captures','Exclude',pattern='*'))
        for full in (False,True):
            _,rows,notes=self.preview(full)
            self.assertEqual(rows,[])
            self.assertIn('Skip captures',notes[0])
        self.assertTrue(self.path.is_file())

    def test_review(self):
        self.preset(fr.Rule('Look first','Review',extensions='png'))
        row=self.preview()[1][0]
        self.assertEqual(row.status,'Review')
        self.assertFalse(row.checked)

    def test_sensitive_empty_and_project(self):
        (self.src/'passport.pdf').write_bytes(b'confidential')
        (self.src/'medical.jpg').write_bytes(b'private')
        (self.src/'empty.txt').touch()
        project=self.src/'edit'
        project.mkdir()
        (project/'scene.blend').touch()
        (project/'texture.jpg').write_bytes(b'asset')
        self.preset(route(pattern='*'))
        rows=self.preview()[1]
        self.assertEqual(len(rows),4)
        self.assertEqual([r.src.name for r in rows if r.status=='Ready'],[self.path.name])

    def test_simulation_matches_draft_without_writes(self):
        config=self.preset(route(pattern='*'))
        draft=[route('Other',ALT,pattern='*'),*config.rules]
        out,notes=fr.simulate(self.logs,[volumes.key(self.src)],draft,s,lambda _:None,threading.Event())
        self.assertEqual(out[0][2],ALT)
        self.assertEqual(out[0][4],('Other','Capture'))
        self.assertFalse(notes)
        self.assertEqual(self.preview()[1][0].folder,DEST)
        self.assertEqual(self.path.read_bytes(),b'image')
        self.assertFalse((self.base/'Library').exists())
        self.assertFalse(list(self.logs.glob('*.jsonl')))

    def test_simulator_honors_scope(self):
        scope=selection.Scope()
        uid,rel=volumes.key(self.src)
        scope.set(uid,Path(rel),False)
        scope.save(self.logs)
        rows,_=fr.simulate(self.logs,[(uid,rel)],[route(pattern='*')],s,lambda _:None,threading.Event())
        self.assertEqual(rows,[])

    def test_disabled_fallback(self):
        self.preset(replace(route(pattern='*'),enabled=False))
        self.assertEqual(self.preview()[1][0].folder,s.suggestion(self.path,self.sig)[0])

    def test_simulation_cancelled(self):
        stop=threading.Event()
        stop.set()
        with self.assertRaises(duplicates.Cancelled):
            fr.simulate(self.logs,[volumes.key(self.src)],[],s,lambda _:None,stop)
