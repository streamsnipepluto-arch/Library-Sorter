"""04.41 · Disposable production workflow, fault injection and load tests."""
from contextlib import ExitStack
from fractions import Fraction
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np
import archive_index
import camera_import as camera
import duplicates
import edit_proxies as proxies
from footage_worker import Reader
import multicam
import nle_export
import production_archive as archive
import production_backups as backups
import production_dashboard as dashboard
import production_projects as projects
import production_recovery as recovery
import production_templates
import receipts
import sorter as fs
from test_audio_review import make_clip
import test_production_archive as fixtures
import volumes


def quiet(msg):
    pass


class ProductionWorkflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        if os.name!='nt':
            rename = patch.object(fs,'rename_new',side_effect=os.rename)
            rename.start()
            self.addCleanup(rename.stop)

    def test_eight_camera_limit(self):
        signal = np.random.default_rng(810).integers(-8000,8000,144000+7*4800)
        items = []
        for i in range(8):
            path = self.root/f'Cam{i}.mov'
            make_clip(path,signal=signal[4800*i:4800*i+144000])
            items.append(proxies.location(path))
        sync = multicam.analyze(items,quiet)
        self.assertEqual(sync['groups'],[[[i,100*i] for i in range(8)]])
        self.assertTrue(all(0<len(w)<=800 for w in sync['waves']))
        with self.assertRaises(ValueError): multicam.analyze(items+items[:1],quiet)

    def test_card_to_recovered_edit(self):
        folders = [self.root/name for name in ('R50','Pocket','Studio','Reports','ProxiesRoot','Vault','Restores','Edits')]
        for path in folders: path.mkdir()
        card_a,card_b,studio,db,cache,vault,restore,edits = folders
        # Two independently encoded recordings. Camera B starts 250 ms later.
        signal = np.random.default_rng(441).integers(-7000,7000,156000)
        make_clip(card_a/'A.mov',signal=signal[:144000])
        make_clip(card_b/'B.mov',signal=signal[12000:])
        (card_a/'A.xmp').write_text('<metadata/>')
        originals = {p:fs.digest(p) for card in (card_a,card_b) for p in card.iterdir()}
        sources = tuple(camera.Source(card,volumes.key(card)[0],card.name) for card in (card_a,card_b))
        request = camera.Request(sources,(studio,),'Comic Con',production_templates.DEFAULT)
        plan = camera.prepare(db,request,quiet)
        self.assertEqual(len(plan.copies),3)
        camera.execute(db,plan,quiet)
        again = camera.prepare(db,request,quiet)
        self.assertEqual((len(again.copies),len(again.matches)),(0,3))
        self.assertIn('CAMERA',receipts.history(db)[0]['batch'])
        for f in plan.copies:
            self.assertEqual(fs.digest(f.dst),originals[f.src])
        paths = [f.dst for f in plan.copies if f.src.suffix=='.mov']
        items = list(map(proxies.location,paths))
        sync = multicam.analyze(items,quiet)
        self.assertEqual(sync['groups'],[[[0,0],[1,250]]])
        with ExitStack() as stack:
            readers = [Reader(item,stack) for item in items]
            descriptions = [r.description() for r in readers]
            durations = [round(r.duration*1000) for r in readers]
        links = []
        for item in items:
            status,link = proxies.generate(item,cache,960,directory=db)
            self.assertEqual(status,'Created')
            self.assertEqual(proxies.generate(item,cache,960,directory=db),('Reused',link))
            links.append(link)
        state = dict(version=1,items=items,labels=['R50','Pocket'],proxies=links,
                     favorites=[[[250,850]],[]],durations=durations,group=0,track=1,pos=450,**sync)
        rev = projects.save(db,'Comic Con',state)
        recovery.scan(db,rev)
        self.assertEqual(dashboard.snapshot(db)[0].unavailable,0)
        for ext in ('.fcpxml','.xml'):
            target = edits/('cut'+ext)
            nle_export.write(target,state,descriptions,'Comic Con',Fraction(24))
            tree = ET.parse(target)
            self.assertEqual(len(tree.findall('.//marker')),1)
            if ext=='.fcpxml':
                self.assertEqual(len(tree.findall('.//media-rep')),4)
            with self.assertRaises(FileExistsError):
                nle_export.write(target,state,descriptions,'Other',Fraction(24))
        args = db,rev,(studio/'Comic Con',edits),vault
        package = backups.create(*args,archive.plan(*args),quiet,None)
        meta = archive.verify(package)
        self.assertEqual(len(meta['files']),5)
        self.assertEqual(len(backups.copies(db,rev)),1)
        # Force playback, relinking and export to rely on different paths.
        studio.rename(self.root/'Disconnected')
        cache.rename(self.root/'OfflineCache')
        self.assertEqual(dashboard.snapshot(db)[0].missing,2)
        # Simulate a second mounted disk only for replication. All payload I/O is real.
        external = self.root/'External'
        external.mkdir()
        original_key = volumes.key
        mounts = dict(volumes.online(),external=external)
        def key(path):
            if path.is_relative_to(external): return 'external',str(path.relative_to(external))
            return original_key(path)
        entry, = backups.copies(db,rev)
        with patch.object(volumes,'online',return_value=mounts),patch.object(volumes,'key',side_effect=key), \
                patch.object(backups,'disks',return_value={entry.uid:0,'external':1}):
            args = db,entry,external
            replica = backups.replicate(*args,backups.preview(*args),quiet,None)
            self.assertEqual(backups.coverage(backups.audit(db,rev,quiet,None,True)),{entry.digest:2})
        vault.rename(self.root/'OfflineVault')
        self.assertEqual(archive.verify(replica),meta)
        dest,new = archive.restore(db,replica,restore,meta)
        saved = projects.load(db,new)
        self.assertFalse(projects.unavailable(saved))
        self.assertNotIn('proxies',saved)
        self.assertEqual(saved['favorites'],state['favorites'])
        self.assertEqual(multicam.analyze(saved['items'],quiet)['groups'],sync['groups'])
        self.assertEqual(len(list(dest.rglob('*.xmp'))),1)
        nle_export.write(edits/'restored.fcpxml',saved,descriptions,'Restored',Fraction(24))
        reps = ET.parse(edits/'restored.fcpxml').findall('.//media-rep')
        self.assertEqual(len(reps),2)
        for rep in reps:
            self.assertTrue(rep.get('src').startswith(dest.as_uri()+'/'))
        archive_index.index_folder(db,dest/'Media',fs)
        result = recovery.scan(db,rev)
        self.assertEqual([len(t.matches) for t in result[1]],[1,1])
        recovered = recovery.recover(db,rev,result,{i:t.matches[0] for i,t in enumerate(result[1])})
        self.assertEqual(projects.load(db,recovered)['items'],saved['items'])
        self.assertEqual(projects.load(db,rev),state)
        self.assertEqual({p:fs.digest(p) for p in originals},originals)
        self.assertEqual(archive.verify(replica),meta)


class Stress(unittest.TestCase):
    def setUp(self):
        f = fixtures.Archive()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f = f

    def test_early_copy_tampered_during_later_write(self):
        f = self.f
        def damage(msg):
            if msg.startswith('Copying · 2 /'):
                path = next(f.out.rglob('A.mov'))
                before = path.stat()
                path.write_bytes(b'modified')
                os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
        with self.assertRaisesRegex(ValueError,'Checksum mismatch'):
            backups.create(*f.args,f.plan,damage,None)
        self.assertFalse(list(f.out.glob('Production-*')))
        self.assertFalse(backups.copies(f.root,f.rev))
        self.assertEqual((f.root/'A.mov').read_bytes(),b'original')

    def test_changed_original_with_preserved_stamp(self):
        f = self.f
        recovery.scan(f.root,f.rev)
        path = f.root/'A.mov'
        st = path.stat()
        path.write_bytes(b'modified')
        os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns))
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            f.package()
        self.assertFalse(list(f.out.glob('Production-*')))

    def test_full_disk_and_cancel_final_read(self):
        f = self.f
        with patch.object(shutil,'disk_usage') as usage:
            usage.return_value.free = 1
            with self.assertRaisesRegex(ValueError,'1 GiB'): f.package()
        self.assertFalse(list(f.out.iterdir()))
        stop = threading.Event()
        with self.assertRaises(duplicates.Cancelled):
            archive.create(*f.args,f.plan,lambda m:stop.set() if m.startswith('Verifying') else None,stop)
        self.assertFalse(list(f.out.glob('Production-*')))
        archive.verify(f.package())

    def test_256_assets_and_32_mib(self):
        f = self.f
        for i in range(256):
            folder = f.folder/f'Scene {i%16}'
            folder.mkdir(exist_ok=True)
            (folder/f'plate {i}.bin').write_bytes(bytes([i])*4096)
        with (f.folder/'long.bin').open('wb') as stream:
            for n in range(32): stream.write(bytes([n])*1024**2)
        plan = archive.plan(*f.args)
        package = archive.create(*f.args,plan)
        meta = archive.verify(package)
        self.assertEqual(len(meta['files']),260)
        self.assertEqual(sum(v[0] for v in meta['files'].values()),sum(sig[2] for path,sig in plan[1].values()))

    def test_500_revisions_share_two_originals(self):
        f = self.f
        data = projects.load(f.root,f.rev)
        for i in range(499): projects.save(f.root,f'Session {i}',data)
        with patch.object(archive_index,'locate',wraps=archive_index.locate) as locate:
            rows = dashboard.snapshot(f.root)
            self.assertEqual(locate.call_count,2)
        self.assertEqual(len(rows),500)
        self.assertTrue(all(not row.blocked for row in rows))
        self.assertEqual(sum(row.matches('Session 4','Backup gaps') for row in rows),110)
