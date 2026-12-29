"""Use disposable personal folders with an actual Whole PC snapshot and review."""
from contextlib import closing
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import duplicate_cleanup as dc
import duplicates
import manual_bin
import receipts
import sorter
import universal_duplicates as ud
import universal_index
import volumes


class DuplicateCleanup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.logs=self.home/'logs'
        self.logs.mkdir()
        self.uid,self.rel=volumes.key(self.home)
        def rename(a,b):
            if b.exists(): raise FileExistsError()
            a.rename(b)
        for ctx in (patch.object(Path,'home',return_value=self.home),
                    patch.object(sorter,'rename_new',side_effect=rename),
                    patch.object(volumes,'online',return_value={self.uid:Path(self.home.anchor)})):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.keep=self.make('Documents/original.pdf')
        self.other=self.make('Downloads/original (1).pdf')

    def make(self,name,data=b'same'):
        p=self.home/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        os.utime(p,(1600000000,1600000000))
        return p

    def scan(self):
        with patch.object(volumes,'online',return_value={self.uid:self.home}),patch.object(volumes,'identify',return_value=self.uid):
            universal_index.scan(self.logs,lambda _:None,project=sorter.project_reason)
        with closing(universal_index.connect(self.logs)) as db, db:
            for key,parent in db.execute('SELECT rowid,parent FROM items').fetchall():
                db.execute('UPDATE items SET parent=? WHERE rowid=?',(str(Path(self.rel)/parent),key))
        ud.scan(self.logs,sorter)
        return self.prepare()

    def prepare(self):
        return dc.prepare(self.logs,sorter,lambda _:None,threading.Event(),minimum=0)

    def run_plan(self,plan):
        return dc.execute(self.logs,plan.groups,sorter,lambda _:None,minimum=0)

    def test_default_uses_total_extra_and_rechecks_at_execution(self):
        small=self.scan()
        plan=dc.prepare(self.logs,sorter,lambda _:None,threading.Event())
        self.assertEqual((plan.minimum,plan.small,len(plan.groups)),(10<<20,1,0))
        with self.assertRaisesRegex(ValueError,'minimum'):
            dc.execute(self.logs,small.groups,sorter,lambda _:None)
        data=b'x'*(5<<20)
        for path in ('Downloads/first.zip','Documents/second.zip','Desktop/third.zip'):
            self.make(path,data)
        self.scan()
        plan=dc.prepare(self.logs,sorter,lambda _:None,threading.Event())
        self.assertEqual(len(plan.groups),1)
        self.assertEqual(len(plan.groups[0].copies),3)

    def test_managed_member_protects_entire_group_at_all_sizes(self):
        self.make('Music/Image-Line/FL Studio/Presets/kit.wav')
        plan=self.scan()
        self.assertFalse(plan.groups)
        self.assertEqual(plan.dependencies,1)
        self.assertEqual(ud.groups(self.logs,'File')[0]['guard'],'Audio library')

    def test_late_marker_in_ancestor_prevents_cleanup(self):
        self.make('Documents/Client/media/a.pdf',b'web')
        self.make('Downloads/b.pdf',b'web')
        plan=self.scan()
        self.assertEqual(len(plan.groups),2)
        self.make('Documents/Client/pyproject.toml',b'project')
        self.assertEqual(self.prepare().dependencies,1)
        with self.assertRaises(ValueError): self.run_plan(plan)
        self.assertFalse((self.home/manual_bin.BIN).exists())

    def test_application_paths_and_loose_personal_files(self):
        from dependency_guard import automatic_reason
        for rel in ['Music/Samples/hit.wav','Documents/Saved Games/title/slot',
                    'Documents/Example/kvstore/kv_gameMode','Downloads/config.ini',
                    'Music/Envelope.env','Downloads/patch.flgsynth','Documents/Presets/test.moe',
                    'Documents/site/assets/button.png','Videos/Client/design/header.png',
                    'Downloads/repo/node_modules/app/draft.pdf','Downloads/library.dll',
                    'Documents/Work/design.blend','Videos/Theme/template.liquid']:
            self.assertTrue(automatic_reason(self.home/rel),rel)
        for rel in ['Downloads/installer.msi','Desktop/clip.mp4','Documents/Class/report.pdf']:
            self.assertFalse(automatic_reason(self.home/rel),rel)

    def test_legacy_protected_receipt_is_flagged_and_restorable(self):
        p=self.make('Documents/Image-Line/Presets/sound.fst')
        sig=sorter.stamp(p)
        target=self.home/manual_bin.BIN/'legacy'
        target.parent.mkdir()
        with receipts.Receipt(self.logs,'manual-bin-duplicates') as journal:
            key=journal.plan('bin',target,p,sig,sorter.digest(p).hex())
            p.rename(target)
            journal.finish(key,sig)
        import cleanup_activity as ca
        report=ca.load(self.logs,sorter)
        self.assertIsNone(report.before)
        self.assertIsNone(report.after)
        self.assertEqual(report.review[0].reason,'Not recorded')
        self.assertEqual(receipts.protected_bins(self.logs)[journal.batch],1)
        self.assertEqual(receipts.undo(self.logs,journal.batch,sorter.restore_entry),(1,0))
        self.assertEqual(p.read_bytes(),b'same')
        self.assertFalse(receipts.protected_bins(self.logs))

    def test_catalog_matches_stay_visible_but_out_of_cleanup(self):
        normal=self.make('Pictures/Pokémon/Normal/Card.png',b'card')
        reverse=self.make('Pictures/Pokémon/Reverse Holofoil/Card.png',b'card')
        plan=self.scan()
        self.assertEqual(plan.shared_images,1)
        self.assertEqual(len(plan.groups),1)
        self.assertTrue(any(g['guard']=='Shared image' for g in ud.groups(self.logs,'File')))
        choices=tuple(manual_bin.validate(p,self.uid,sorter) for p in (normal,reverse))
        forced=dc.Group(123,sorter.digest(normal).hex(),choices,4)
        with self.assertRaisesRegex(ValueError,'Shared image'):
            dc.execute(self.logs,[forced],sorter,lambda _:None)
        self.run_plan(plan)
        self.assertTrue(normal.exists() and reverse.exists())

    def test_image_copy_policy(self):
        def protected(*names):
            return duplicates.image_roles([Path(n) for n in names])
        self.assertTrue(protected('1-normal.png','1-reverseHolofoil.png'))
        self.assertTrue(protected('Pokemon/1.jpg','Pokemon/1 (1).jpg'))
        self.assertTrue(protected('Images/A/1.webp','Images/B/1.webp'))
        self.assertTrue(protected('1.jpg','1 (1).jpg','unrelated.png'))
        self.assertFalse(protected('shot.jpg','shot (1).jpg','shot - Copy.jpg'))
        self.assertFalse(protected('work.pdf','notes.pdf'))

    def test_dashboard_reconciles_saved_scan_without_changing_it(self):
        import cleanup_activity as ca
        plan=self.scan()
        snapshot=ud.summary(self.logs)
        batch=self.run_plan(plan)
        report=ca.load(self.logs,sorter)
        self.assertEqual(report.held[0].keeper,str(self.keep))
        self.assertIn('Automatic',report.held[0].reason)
        self.assertIn('estimated 0 B',report.comparison)
        receipts.undo_bin(self.logs,batch,sorter.restore_entry)
        self.assertIn('estimated 4 B',ca.load(self.logs,sorter).comparison)
        self.assertEqual(ud.summary(self.logs),snapshot)

    def test_bulk_undo_and_stale_review(self):
        third=self.make('Desktop/third.pdf')
        plan=self.scan()
        self.assertEqual(len(plan.groups),1)
        self.assertEqual(plan.groups[0].copies[0].path,self.keep)
        batch=self.run_plan(plan)
        self.assertIn('-manual-bin-duplicates-review-',batch)
        self.assertTrue(self.keep.exists())
        self.assertFalse(self.other.exists() or third.exists())
        self.assertFalse(self.prepare().groups)
        self.assertEqual(receipts.undo(self.logs,batch,sorter.restore_entry),(2,0))
        self.assertEqual(self.other.read_bytes(),third.read_bytes())

    def test_same_size_changed_keeper_blocks_all(self):
        plan=self.scan()
        self.make('Documents/original.pdf',b'fake')
        with self.assertRaises(ValueError): self.run_plan(plan)
        self.assertTrue(self.other.exists())

    def test_project_after_review(self):
        plan=self.scan()
        self.make('Downloads/scene.blend')
        with self.assertRaises(ValueError): self.run_plan(plan)
        self.assertTrue(self.other.exists())

    def test_cached_review_rehashes_and_blocks_stale_file(self):
        self.scan()
        saved=ud.scan(self.logs,sorter)
        self.assertEqual(saved['counts']['cached'],2)
        self.make('Downloads/original (1).pdf',b'fake')
        plan=self.prepare()
        with self.assertRaises(ValueError): self.run_plan(plan)
        self.assertTrue(self.keep.exists())
        self.assertTrue(self.other.exists())

    def test_same_names_in_different_subtrees_do_not_collapse(self):
        outer=dc.Folder(1,(('A',Path('work')),('A',Path('backup'))),20,'Backup')
        inner=dc.Folder(2,(('A',Path('work/a')),('A',Path('backup/b'))),10,'')
        self.assertEqual(dc.collapse([inner,outer]),(outer,inner))

    def test_missing_keeper(self):
        plan=self.scan()
        self.keep.unlink()
        with self.assertRaises(OSError): self.run_plan(plan)
        self.assertTrue(self.other.exists())

    def test_nested_backup_review(self):
        for root in ('Documents/Film','Videos/Backups/Film'):
            self.make(root+'/Scene/take.mov',b'camera')
            self.make(root+'/film.blend',b'project')
        plan=self.scan()
        self.assertGreaterEqual(plan.nested,1)
        self.assertEqual(sum(g.paths[0][1].name=='Film' for g in plan.folders),1)
        self.assertFalse(any(g.paths[0][1].name=='Scene' for g in plan.folders))
        self.assertEqual([g.copies[0].path for g in plan.groups],[self.keep])

    def test_cancel_and_no_saved_index(self):
        with self.assertRaises(ValueError): self.prepare()
        self.scan()
        cancel=threading.Event()
        cancel.set()
        with self.assertRaises(duplicates.Cancelled): dc.prepare(self.logs,sorter,lambda _:None,cancel)
        self.assertFalse((self.home/manual_bin.BIN).exists())

    def test_interrupted_batch_undo(self):
        self.make('Desktop/another.pdf')
        plan=self.scan()
        original=sorter.rename_new.side_effect
        calls=[]
        def interrupt(a,b):
            if calls: raise OSError('interrupted')
            original(a,b)
            calls.append(a)
        with patch.object(sorter,'rename_new',side_effect=interrupt):
            with self.assertRaises(OSError): self.run_plan(plan)
        self.assertEqual(len(calls),1)
        batch=receipts.history(self.logs)[0]['batch']
        self.assertEqual(receipts.undo(self.logs,batch,sorter.restore_entry),(1,0))
        self.assertTrue(calls[0].exists())

    def test_offline_and_protected(self):
        self.make('Desktop/Backup/copy.pdf')
        self.assertFalse(self.scan().groups)
        with patch.object(volumes,'online',return_value={}):
            self.assertFalse(self.prepare().groups)


    def due_batch(self):
        import cleanup_activity, quarantine
        from datetime import date, timedelta
        batch=self.run_plan(self.scan())
        report=cleanup_activity.load(self.logs,sorter,batch)
        self.assertFalse(quarantine.preview(self.logs,batch,report.items,sorter,lambda _:None).ready)
        class Later(date):
            @classmethod
            def today(cls):
                return date.today()+timedelta(days=31)
        ctx=patch.object(quarantine,'date',Later)
        ctx.start()
        self.addCleanup(ctx.stop)
        plan=quarantine.preview(self.logs,batch,report.items[:1],sorter,lambda _:None)
        self.assertEqual(len(plan.ready),1,plan.blocked)
        return plan

    def test_purge_selected_only(self):
        import cleanup_activity,quarantine
        from contextlib import contextmanager, nullcontext
        self.make('Desktop/also.pdf')
        plan=self.due_batch()
        @contextmanager
        def disposable(path,signature,digest,delete=False):
            self.assertTrue(path.is_relative_to(self.home))
            self.assertEqual(sorter.digest(path).hex(),digest)
            if delete: self.assertEqual(path.parent,self.home/manual_bin.BIN)
            yield path.unlink if delete else None
        with self.assertRaises(ValueError):
            quarantine.execute(self.logs,plan,'PURGE 2',sorter,lambda _:None)
        with nullcontext() if os.name=='nt' else patch.object(quarantine,'locked',disposable):
            result=quarantine.execute(self.logs,plan,plan.phrase,sorter,lambda _:None)
            self.assertIn('1/1',result)
            self.assertIn('0/1',quarantine.execute(self.logs,plan,plan.phrase,sorter,lambda _:None))
        report=cleanup_activity.load(self.logs,sorter,plan.batch)
        self.assertEqual([i.status for i in report.items],['Purged','In bin'])
        self.assertIn('drive free',report.items[0].detail)
        self.assertEqual(receipts.undo_bin(self.logs,plan.batch,sorter.restore_entry),(1,0))
        self.assertEqual(self.keep.read_bytes(),b'same')
        self.assertFalse(plan.ready[0].target.exists())

    def test_purge_missing_keeper_and_conflicts(self):
        import quarantine
        plan=self.due_batch()
        c=plan.ready[0]
        def blocked():
            with patch.object(quarantine,'locked',side_effect=AssertionError):
                self.assertIn('0/1',quarantine.execute(self.logs,plan,plan.phrase,sorter,lambda _:None))
            self.assertTrue(c.target.exists())
        c.source.write_bytes(b'new')
        blocked()
        c.source.unlink()
        with patch.object(volumes,'online',return_value={}): blocked()
        marker=self.make('Documents/package.json')
        blocked()
        marker.unlink()
        c.keeper.unlink()
        blocked()

    def test_purge_stale_digest_and_legacy(self):
        import quarantine,cleanup_activity
        plan=self.due_batch()
        c=plan.ready[0]
        report=cleanup_activity.load(self.logs,sorter,plan.batch)
        def reason():
            return quarantine.preview(self.logs,plan.batch,report.items,sorter,lambda _:None).blocked[0][1]
        c.target.write_bytes(b'evil')
        os.utime(c.target,ns=(c.signature[3],c.signature[3]))
        self.assertIn('Contents',reason())
        with closing(receipts.connect(self.logs)) as db,db:
            db.execute('DELETE FROM cleanup_kept')
        self.assertIn('keeper',reason())
        self.assertTrue(c.target.exists())

    def test_purge_interrupted_recoverable(self):
        import quarantine
        from contextlib import contextmanager
        plan=self.due_batch()
        @contextmanager
        def interrupted(*args):
            def stop(): raise OSError('busy')
            yield stop
        with patch.object(quarantine,'locked',interrupted):
            self.assertIn('0/1',quarantine.execute(self.logs,plan,plan.phrase,sorter,lambda _:None))
        self.assertEqual(receipts.history(self.logs)[0]['uncertain'],1)
        self.assertEqual(receipts.undo_bin(self.logs,plan.batch,sorter.restore_entry),(1,0))
        self.assertEqual(self.other.read_bytes(),b'same')

    def test_reclamation_estimate_and_current_bin(self):
        import reclamation as rc
        data=b'a'*(5<<20)
        for path in ('Downloads/one.zip','Documents/two.zip','Desktop/three.zip'):
            self.make(path,data)
        self.scan()
        def read():
            return rc.analyze(self.logs,sorter,lambda _:None,threading.Event())
        report=read()
        self.assertEqual(report.potential,10<<20,report.notes)
        row,=report.ranked('Review')
        self.assertEqual(row.size,report.potential)
        self.assertFalse((self.home/manual_bin.BIN).exists())
        batch=self.run_plan(dc.Plan((row.payload,),(),0,0))
        report=read()
        self.assertEqual(report.potential,0)
        self.assertEqual(report.held,10<<20)
        self.assertEqual(report.ranked(query=batch)[0].payload,batch)
        receipts.undo_bin(self.logs,batch,sorter.restore_entry)
        self.assertEqual(read().held,0)
