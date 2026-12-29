"""Exercise native Tk on a display, and page wiring with headless widget doubles."""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock,patch
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
import desktop
import sorter
import storage
import dashboard
import filing_rules


class Variable:
    def __init__(self,value='',**kw): self.value=value
    def get(self): return self.value
    def set(self,v): self.value=v
    def trace_add(self,*args): pass


class Fake(MagicMock):
    def __init__(self,*args,**kwargs):
        super().__init__()
        self.opts=kwargs
        self.winfo_screenwidth.return_value=1280
        self.winfo_screenheight.return_value=800
        self.winfo_width.return_value=900
        self.winfo_height.return_value=410
        self.winfo_ismapped.return_value=False
        self.grab_current.return_value=None
        self.winfo_children.return_value=[]
        self.get_children.return_value=[]
        self.selection.return_value=()
        self.current.return_value=0
        self.cget.side_effect=lambda k:kwargs.get(k)
        self.get.side_effect=lambda:kwargs.get('values',[''])[0]
    def _get_child_mock(self,**kwargs): return MagicMock(**kwargs)
    def __getitem__(self,k): return self.opts[k]


class Desktop(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.directory=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for module,names in ((tk,'Label Canvas Frame Toplevel Listbox Button Scale PhotoImage Text'),(ttk,'Frame Label Progressbar Style Button Checkbutton Entry Combobox Treeview Scrollbar')):
            for name in names.split(): stack.enter_context(patch.object(module,name,Fake))
        for name in ['StringVar','BooleanVar']:
            stack.enter_context(patch.object(tk,name,Variable))
        stack.enter_context(patch.object(sorter,'logdir',return_value=self.directory))
        stack.enter_context(patch.object(sorter,'defaults',return_value=[]))
        stack.enter_context(patch.object(desktop.archive_browser.Browser,'refresh'))
        self.w=Fake()
        self.app=sorter.App(self.w)

    def test_media_details_and_date_review_preserve_checks(self):
        from media_metadata import Capture
        app=self.app
        one=sorter.Row(Path('clip.mov'),Path('Library'),(1,2,1,0),'00_Inbox','Example',True,
                       media=Capture('2026-12-01 11:12:13','Movie header','DJI','Pocket 3','Estimate'))
        two=sorter.Row(Path('photo.jpg'),Path('Library'),(1,3,2,0),'00_Inbox','Example',
                       media=Capture('2026-12-01 11:12:13-08:00','EXIF original','Canon','R50','Capture'))
        app.rows=[one,two]
        app.media_view.set(True)
        app.mode.set('Date review')
        app.tree.insert.reset_mock()
        app.show()
        self.assertEqual(app.tree.insert.call_count,1)
        self.assertIn('DJI Pocket 3',app.values(one)[4])
        self.assertIn('1 for date review',app.count.get())
        app.mode.set('All')
        app.query.set('Canon')
        app.tree.insert.reset_mock()
        app.show()
        self.assertEqual(app.tree.insert.call_args.kwargs['iid'],'1')
        self.assertTrue(one.checked)
        app.media_view.set(False)
        self.assertEqual(app.values(one)[3],str(one.dst.parent))

    def test_discovery_wizard_select_one_and_save(self):
        import discovery, destinations, volumes, weekly
        app=self.app
        src=self.directory/'Downloads'
        src.mkdir()
        root=self.directory/'Personal'
        for name in ('Photos','Pictures'):
            (root/name).mkdir(parents=True)
        choice=volumes.key(src)
        app.paths=[choice]
        weekly.save(self.directory,app.paths)
        buttons={}
        window=Fake()
        tree=Fake()
        tree.exists.return_value=False
        refresh=MagicMock()
        def button(*args,**kwargs):
            buttons[kwargs['text']]=kwargs['command']
            return Fake(*args,**kwargs)
        def immediate(target,daemon):
            return MagicMock(start=target)
        with patch.object(tk,'Toplevel',return_value=window),patch.object(ttk,'Treeview',return_value=tree), \
                patch.object(ttk,'Button',button),patch.object(discovery.threading,'Thread',immediate), \
                patch.object(discovery.filedialog,'askdirectory',return_value=str(root)):
            discovery.wizard(self.w,app,choice,refresh)
            buttons['Choose search folder…']()
            window.after.call_args.args[1]()
            self.assertEqual(tree.insert.call_count,2)
            self.assertFalse(destinations.read(self.directory))
            toggle=next(c.args[1] for c in tree.bind.call_args_list if c.args[0]=='<space>')
            tree.exists.return_value=True
            for index in ('0','1'):
                tree.focus.return_value=index
                toggle(None)
            self.assertFalse(destinations.read(self.directory))
            buttons['Save selected (0)']()
            saved,=destinations.read(self.directory)
            self.assertEqual(saved.path(src),root/'Pictures')
            refresh.assert_called_once()
            self.w.grab_set.assert_called_once()

    def test_destination_editor(self):
        import destinations, volumes
        app=self.app
        src=self.directory/'Downloads'
        target=self.directory/'Studio'
        src.mkdir()
        target.mkdir()
        app.paths=[volumes.key(src)]
        app.sources.curselection.return_value=(0,)
        buttons={}
        entries=[]
        tables=[]
        def button(*args,**kwargs):
            buttons[kwargs['text']]=kwargs['command']
            return Fake(*args,**kwargs)
        def entry(*args,**kwargs):
            entries.append(kwargs['textvariable'])
            return Fake(*args,**kwargs)
        def tree(*args,**kwargs):
            tables.append(Fake(*args,**kwargs))
            return tables[-1]
        with patch.object(ttk,'Entry',entry),patch.object(ttk,'Button',button), \
                patch.object(ttk,'Treeview',tree),patch.object(sorter.filedialog,'askdirectory',return_value=str(target)):
            destinations.editor(app)
            entries[0].set('Berserk Studios')
            buttons['Choose folder…']()
            link,=destinations.read(self.directory)
            self.assertEqual(link.path(src),target)
            self.assertEqual(link.phrase,'berserk studios')
            tables[0].selection.return_value=('0',)
            buttons['Remove selected match']()
            self.assertFalse(destinations.read(self.directory))
            self.assertTrue(target.is_dir())

    def test_saved_mixed_plan_edit_rerun_and_undo(self):
        import os
        import volumes, weekly, receipts
        app=self.app
        downloads=self.directory/'Downloads'
        camera=self.directory/'Camera'
        downloads.mkdir()
        camera.mkdir()
        moving=downloads/'Resume.pdf'
        copying=camera/'still.jpg'
        moving.write_bytes(b'example resume')
        copying.write_bytes(b'standalone image')
        app.paths=[volumes.key(p) for p in (downloads,camera)]
        weekly.save(self.directory,app.paths)
        app.sources.curselection.return_value=(0,)
        buttons={}
        def button(*args,**kw):
            buttons[kw['text']]=kw['command']
            return Fake(*args,**kw)
        with patch.object(ttk,'Button',button):
            app.configure_operation()
            buttons['Use Move']()
        self.assertEqual(len(weekly.moves(self.directory)),1)
        root=self.directory/'Library'
        scan=sorter.scan
        def local_scan(pairs,*args,**kwargs):
            return scan([(p,root) for p,_ in pairs],*args,**kwargs)
        def synchronous(fn,event='done',**options):
            app.busy=True
            app.events.put((event,fn()))
        with patch.object(app,'work',synchronous),patch.object(sorter,'scan',local_scan), \
                patch.object(sorter,'rename_new',os.rename), \
                patch.object(sorter.messagebox,'askyesno',return_value=False) as confirm:
            app.preview(True)
            app.poll()
            confirm.assert_called_once()
            self.assertEqual(confirm.call_args.kwargs['default'],'no')
            for item in ('MOVE','COPY',str(downloads),str(camera)):
                self.assertIn(item,confirm.call_args.args[1])
            self.assertFalse(root.exists())
            self.assertTrue(moving.exists())
            rows={r.src:r for r in app.rows}
            self.assertEqual(app.values(rows[moving])[1],'Move')
            self.assertEqual(app.values(rows[copying])[1],'Copy')
            rows[moving].checked=False
            app.run(None)
            self.assertNotIn('MOVE',confirm.call_args.args[1])
            self.assertFalse(root.exists())
            rows[moving].checked=True
            confirm.reset_mock()
            confirm.return_value=True
            app.plan_button.opts['command']()
            app.poll()
            confirm.assert_called_once()
            self.assertFalse(moving.exists())
            self.assertTrue(copying.exists())
            self.assertEqual(rows[moving].dst.read_bytes(),b'example resume')
            self.assertEqual(rows[copying].dst.read_bytes(),b'standalone image')
            receipt,=receipts.history(self.directory)
            app.preview(True)
            app.poll()
            self.assertFalse(app.rows)
            confirm.assert_called_once()
            self.assertEqual(receipts.undo(self.directory,receipt['batch'],sorter.restore_entry)[1],0)
            self.assertEqual(moving.read_bytes(),b'example resume')
            self.assertEqual(copying.read_bytes(),b'standalone image')
            self.assertFalse(any(r.dst.exists() for r in rows.values()))

    def test_stale_weekly_operation_stops_before_transfer(self):
        import weekly, volumes, receipts
        src=self.directory/'Resume.pdf'
        src.write_bytes(b'example')
        app=self.app
        uid,rel=volumes.key(self.directory)
        row=sorter.Row(src,self.directory/'Library',sorter.stamp(src),'00_Inbox','Test',
                       checked=True,volume=uid,operation='Move',origin=self.directory)
        app.rows=[row]
        weekly.set_action(self.directory,[(uid,rel)],'Copy')
        with patch.object(app,'work',lambda fn,**options:fn()),patch.object(sorter.messagebox,'askyesno',return_value=True):
            with self.assertRaisesRegex(ValueError,'actions changed'):
                app.run(None)
        self.assertTrue(src.exists())
        self.assertFalse(row.dst.exists())
        self.assertFalse(receipts.history(self.directory))

    def test_organize_approval_and_receipt(self):
        import volumes, pipelines, receipts
        app=self.app
        src=self.directory/'LA COMIC CON'
        src.mkdir()
        clip=src/'clip.mov'
        from test_media_metadata import box,apple
        clip.write_bytes(box(b'moov',apple(dict(creationdate='2026-10-02T23:56:00-0700'))))
        app.paths=[volumes.key(src)]
        pipelines.save(self.directory,app.paths,pipelines.EVENT)
        root=self.directory/'Library'
        scan=sorter.scan
        def local_scan(pairs,*args,**kwargs):
            return scan([(p,root) for p,_ in pairs],*args,**kwargs)
        def synchronous(fn,event='done',**options):
            app.busy=True
            app.events.put((event,fn()))
        with patch.object(app,'work',synchronous),patch.object(sorter,'scan',local_scan), \
                patch.object(sorter.messagebox,'askyesno',return_value=False) as confirm:
            app.preview(True)
            app.poll()
            confirm.assert_called_once()
            self.assertFalse(root.exists())
            row,=app.rows
            self.assertTrue(row.checked)
            self.assertEqual(row.pipeline,'Event')
            self.assertIn('2026-10-02',row.folder)
            app.mode.set('Events')
            app.show()
            self.assertIn('1 shooting day',app.count.get())
            self.assertIsNotNone(row.media)
            buttons={}
            def button(*args,**kw):
                buttons[kw['text']]=kw['command']
                return Fake(*args,**kw)
            with patch.object(ttk,'Button',button):
                sorter.timeline.open_dialog(app)
                buttons['Use names']()
                self.assertEqual(row.dst.name,'LA_COMIC_CON_0001_Camera.mov')
                self.assertFalse(root.exists())
                sorter.timeline.open_dialog(app)
                buttons['Restore original plan']()
                self.assertEqual(row.dst.name,clip.name)
            confirm.return_value=True
            app.preview(True)
            app.poll()
            self.assertEqual(row.dst.read_bytes(),clip.read_bytes())
            self.assertEqual(len(receipts.history(self.directory)),1)
            app.preview(True)
            app.poll()
            self.assertFalse(app.rows)
            self.assertEqual(confirm.call_count,2)

    def test_phone_import_and_linked_selection(self):
        import volumes, pipelines, receipts
        from test_media_metadata import u,box,tiff,apple
        from types import SimpleNamespace
        app=self.app
        src=self.directory/'DCIM'
        src.mkdir()
        payload=u(6)+b'Exif\0\0'+tiff({272:'iPhone',0x9003:'2026:01:02 03:04:05'})
        info=box(b'iinf',u(0)+u(1,2)+box(b'infe',u(2<<24)+u(7,2)+u(0,2)+b'Exif\0'))
        def meta(offset):
            loc=box(b'iloc',u(0)+b'\x44\0'+u(1,2)+u(7,2)+u(0,2)+u(1,2)+u(offset)+u(len(payload)))
            return box(b'meta',u(0)+info+loc)
        (src/'IMG_001.HEIC').write_bytes(meta(len(meta(0))+8)+box(b'mdat',payload))
        (src/'IMG_001.MOV').write_bytes(box(b'moov',apple(dict(creationdate='2026-01-02T03:04:06'))))
        app.paths=[volumes.key(src)]
        pipelines.save(self.directory,app.paths,pipelines.PHONE)
        sorter.weekly.set_action(self.directory,app.paths,'Move')
        root=self.directory/'Library'
        scan=sorter.scan
        def local_scan(pairs,*args,**kwargs):
            return scan([(src,root)],*args,**kwargs)
        def synchronous(fn,event='done',**options):
            app.busy=True
            app.events.put((event,fn()))
        with patch.object(app,'work',synchronous),patch.object(sorter,'scan',local_scan), \
                patch.object(sorter.messagebox,'askyesno',return_value=False):
            app.preview(True)
            app.poll()
            self.assertEqual(len(app.rows),2)
            self.assertTrue(all(r.checked for r in app.rows))
            self.assertTrue(all(r.operation=='Copy' for r in app.rows))
            app.tree.selection.return_value=('0',)
            app.toggle(SimpleNamespace(keysym='space'))
            self.assertFalse(any(r.checked for r in app.rows))
            app.toggle(SimpleNamespace(keysym='space'))
            with patch.object(sorter.messagebox,'showinfo') as message:
                app.run(True)
                message.assert_called_once()
            self.assertFalse(root.exists())
            with patch.object(sorter.messagebox,'askyesno',return_value=True):
                app.run(None)
                app.poll()
            self.assertEqual(len(receipts.history(self.directory)),1)
            for row in app.rows:
                self.assertEqual(row.dst.parent,root/'05_Media/10_Original Imports/Phone/2026/01/Live Photos')
                self.assertEqual(row.dst.read_bytes(),row.src.read_bytes())

    def test_cleanup_installer_requires_individual_check(self):
        import pipelines as pp
        app=self.app
        installer=sorter.Row(Path('setup.msi'),Path('Library'),(1,2,10,0),
                             '08_Resources/10_Software Installers','Installer',pipeline=pp.CLEANUP)
        regular=sorter.Row(Path('list.csv'),Path('Library'),(1,3,10,0),
                           '08_Resources/14_Spreadsheets','Table',pipeline=pp.CLEANUP)
        app.rows=[installer,regular]
        app.mode.set('Cleanup')
        app.tree.get_children.return_value=('0','1')
        app.mark(True)
        self.assertFalse(installer.checked)
        self.assertTrue(regular.checked)
        self.assertIn('Cleanup',app.count.get())
        with patch.object(sorter.messagebox,'showinfo'),patch.object(sorter.selection,'TransferPicker') as picker:
            app.pick_batch()
            self.assertNotIn(installer.src,picker.call_args.args[1].files)
        app.tree.selection.return_value=('0',)
        app.toggle(MagicMock(keysym='space'))
        self.assertTrue(installer.checked)
        with patch.object(sorter.messagebox,'askyesno',return_value=False) as confirm:
            app.run(False)
            self.assertIn('1 installer',confirm.call_args.args[1])

    def test_bulk_checks_skip_undated_event_rows(self):
        import pipelines as pp
        app=self.app
        event=Path('LA COMIC CON')
        clip=event/'unknown.mov'
        undated=sorter.Row(clip,Path('Library'),(1,2,10,0),pp.event_folder(clip,event),'Unknown',event=event)
        known=sorter.Row(Path('a.pdf'),Path('Library'),(1,3,10,0),'00_Inbox','Regular')
        app.rows=[undated,known]
        app.tree.get_children.return_value=('0','1')
        app.mark(True)
        self.assertFalse(undated.checked)
        self.assertTrue(known.checked)
        with patch.object(sorter.messagebox,'showinfo'),patch.object(sorter.selection,'TransferPicker') as picker:
            app.pick_batch()
            self.assertNotIn(clip,picker.call_args.args[1].files)
        app.tree.selection.return_value=('0',)
        app.toggle(MagicMock(keysym='space'))
        self.assertTrue(undated.checked)
        app.mark(False)
        self.assertFalse(undated.checked)

    def test_guided_start_preview_and_approval(self):
        app=self.app
        self.assertFalse(app.reviewing)
        app.preview_button.configure.assert_called_with(state='disabled',text='Preview sort')
        app.paths=[('a',str(i)) for i in range(6)]
        app.show()
        app.sources.configure.assert_called_with(height=6)
        app.preview_button.configure.assert_called_with(state='normal',text='Preview sort')
        app.previewed=True
        app.summary()
        app.prompt.configure.assert_called_with(text='No eligible files in this preview')
        app.rows=[sorter.Row(Path('a.txt'),Path('Library'),(1,2,120,0),'00_Inbox','Demo')]
        app.show()
        self.assertTrue(app.reviewing)
        app.copy_button.configure.assert_called_with(state='disabled')
        app.rows[0].checked=True
        app.summary()
        app.move_button.configure.assert_called_with(state='normal')
        app.rows[0].result='Verified copy'
        app.summary()
        app.move_button.configure.assert_called_with(state='disabled')
        app.listpaths()
        self.assertFalse(app.reviewing)
        self.assertFalse(app.previewed)

    def test_archive_empty_filters_and_page_status(self):
        app=self.app
        app.status.set('Storage overview ready.')
        app.navigate('Archives')
        self.assertEqual(app.status.get(),'')
        view=app.browser
        self.assertFalse(view.expanded)
        view.show(0,(0,[]))
        view.body.pack_forget.assert_called()
        view.toggle_filters()
        self.assertTrue(view.expanded)
        view.ext.get.side_effect=lambda:'mov'
        view.toggle_filters()
        view.more.configure.assert_called_with(text='More filters • active')

    def test_background_duplicates_cancel_while_paused(self):
        import duplicate_view, threading
        app=self.app
        manager=app.operations
        ready=threading.Event()
        done=threading.Event()
        def scan(directory,fs,progress,event,**options):
            progress('300,000 hashed')
            ready.set()
            try:
                while not event.stop.wait(.005):
                    duplicate_view.ud.duplicates.checkpoint(event)
                raise duplicate_view.Cancelled()
            finally:
                done.set()
        with patch.object(duplicate_view.ud,'scan',scan):
            v=duplicate_view.View(app)
            v.start()
            self.addCleanup(v.event.set)
            self.assertTrue(ready.wait(2))
            v.close()
            v.w.grab_release.assert_called_once()
            self.assertIs(manager.hidden,v)
            app.navigate('Duplicates')
            self.assertEqual(app.page,'Duplicates')
            manager.open()
            v.toggle()
            self.assertTrue(v.event.waiting.wait(2))
            manager.tick()
            self.assertEqual(manager.jobs['analysis'].state(),'Paused')
            with patch.object(sorter.messagebox,'showinfo') as warn:
                app.close()
                warn.assert_called_once()
                app.w.destroy.assert_not_called()
            with patch.object(app,'work') as work:
                app.start_transfer(lambda control:None)
                app.start_bin([])
                app.preview(True)
                app.whole_pc=True
                app.index_drives()
                work.assert_not_called()
            manager.jobs['analysis'].cancel()
            self.assertTrue(done.wait(2))
            deadline=time.monotonic()+2
            while v.running and time.monotonic()<deadline:
                v.w.after.call_args.args[1]()
                time.sleep(.005)
            self.assertFalse(v.running)
            self.assertFalse(manager.blocked())
            self.assertEqual(manager.history[0][1],'Cancelled')
            manager.restore()
            self.assertIsNone(manager.hidden)
            v.w.deiconify.assert_called_once()
            v.close()

    def test_operations_resume_and_session_history(self):
        import operations, threading
        manager=self.app.operations
        control=operations.ScanControl()
        control.toggle()
        worker=threading.Thread(target=control.is_set,daemon=True)
        worker.start()
        self.addCleanup(control.set)
        self.assertTrue(control.waiting.wait(2))
        control.toggle()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertFalse(control.is_set())
        for n in range(12):
            manager.start('main',str(n))
            manager.progress('main','Checking folders')
            manager.finish('main','Finished')
        self.assertEqual(len(manager.history),8)
        self.assertEqual(manager.history[0][0],'11')
        manager.open()
        manager.close()
        self.assertIsNone(manager.window)

    def test_hidden_deep_analysis_failure_restores_window(self):
        import deep_view
        manager=self.app.operations
        with patch.object(deep_view.deep,'analyze',side_effect=ValueError('No snapshot')):
            view=deep_view.View(self.app)
            manager.hide_review(view)
            deadline=time.monotonic()+2
            while view.running and time.monotonic()<deadline:
                view.w.after.call_args.args[1]()
                time.sleep(.005)
            self.assertFalse(view.running)
            self.assertEqual(manager.history[0][1],'Failed')
            self.assertEqual(manager.history[0][3],'No snapshot')
            manager.restore()
            view.w.deiconify.assert_called_once()
            view.close()

    def test_duplicate_cleanup_requires_approval(self):
        import duplicate_cleanup as dc
        from types import SimpleNamespace
        copies=tuple(SimpleNamespace(path=Path(p)) for p in ('original.pdf','extra.pdf'))
        plan=dc.Plan((dc.Group(1,'digest',copies,10),),(),0,0)
        buttons={}
        def button(parent,**kwargs):
            buttons[kwargs.get('text')]=kwargs.get('command')
            return Fake()
        with patch.object(ttk,'Button',button),patch.object(self.app,'clean_duplicates') as clean, \
             patch.object(sorter.messagebox,'askyesno',return_value=False) as approve:
            dc.review(self.app,plan)
            buttons['Review cleanup…']()
            clean.assert_not_called()
            self.assertEqual(approve.call_args.kwargs['default'],'no')
            approve.return_value=True
            buttons['Review cleanup…']()
            clean.assert_called_once_with(plan.groups,7,10<<20)

    def test_reclamation_center_routes_review(self):
        import reclamation as rc
        app=self.app
        app.navigate('Reclaim')
        center=app.reclaim
        with patch.object(app,'work') as work:
            center.refresh()
            task,event=work.call_args.args
            self.assertEqual(event,'reclaim')
            app.events.put((event,task()))
            app.poll()
        self.assertEqual(center.rows,[])
        report=rc.Report([rc.Row('Investigate','Quarantine',str(i),i,'info','Review batch','receipt') for i in range(101)])
        center.table.selection.return_value=('0',)
        center.ready(report)
        self.assertEqual(center.current.size,100)
        center.table.selection.return_value=('100',)
        center.page(100)
        self.assertEqual(center.current.size,0)
        with patch.object(app,'load_cleanup') as load:
            center.open()
            load.assert_called_once_with('receipt')
        with patch.object(app,'storage_overview') as scan,patch.object(app,'toggle_inventory') as toggle:
            center.storage()
            toggle.assert_called_once()
            scan.assert_not_called()

    def test_in_app_check_without_history(self):
        import purge_audit
        app=self.app
        app.navigate('Cleanup')
        panel=app.cleanup_panel
        result=purge_audit.Result('Passed','14 checks passed','report')
        with patch.object(app,'work') as work,patch.object(purge_audit,'run',return_value=result) as run:
            panel.run_audit()
            task,event=work.call_args.args
            self.assertEqual(event,'purge-audit')
            app.events.put((event,task()))
            app.poll()
            run.assert_called_once_with(self.directory)
            panel.audit_label.configure.assert_called_with(text='Windows purge check   /   14 checks passed')
            panel.open_audit.configure.assert_called_with(state='normal')
            self.assertFalse(app.busy)

    def test_activity_review_confirm_and_selection(self):
        import cleanup_activity as ca
        entry=ca.Item(22,'original.pdf','bin/file',24,'In bin','','','kept.pdf','Selected by you',True,True)
        report=ca.Report(['batch'],'batch',[entry],10,10,'Snapshot')
        panel=ca.Dashboard(self.app,self.app.pages['Cleanup'],report)
        panel.tree.selection.return_value=('22',)
        panel.select()
        with patch.object(self.app,'load_cleanup') as run,patch.object(sorter.messagebox,'askyesno',return_value=False) as ask:
            panel.restore(False)
            run.assert_not_called()
            self.assertEqual(ask.call_args.kwargs['default'],'no')
            ask.return_value=True
            panel.restore(False)
            run.assert_called_once_with('batch',restore=True,key=22)
            panel.restore(True)
            run.assert_called_with('batch',restore=True,key=None)

    def test_successful_bin_opens_dashboard(self):
        app=self.app
        app.busy=True
        app.events.put(('manual-bin',(True,'Moved to bin')))
        with patch.object(app,'load_cleanup') as load:
            app.poll()
            self.assertEqual(app.page,'Cleanup')
            load.assert_called_once()

    def test_studio_identity(self):
        import berserk_brand as brand
        self.assertEqual(brand.LOGO.read_bytes()[:8],bytes.fromhex('89504e470d0a1a0a'))
        self.w.title.assert_called_with(brand.TITLE)
        self.assertTrue(self.w.iconphoto.call_args.args[0])
        self.app.brand.create_image.assert_called_once_with(37,39,image=self.app.brand.logo)

    def test_navigation_and_preserved_draft(self):
        app=self.app
        app.storage_overview=MagicMock()
        header=app.brand
        for name in desktop.PAGES:
            app.navigate(name)
            self.assertIs(app.brand,header)
            header.destroy.assert_not_called()
            self.assertEqual(app.page,name)
        self.assertIs(app.browser.box,app.pages['Archives'])
        self.assertIs(app.editor.box,app.pages['Rules'])
        app.editor.draft.create('Draft')
        app.navigate('Organize')
        app.navigate('Rules')
        self.assertEqual(app.editor.draft.active,'Draft')
        self.assertTrue(app.editor.dirty())

    def test_inventory_read_only_navigation(self):
        import volumes
        app=self.app
        sample=sorter.Row(Path('clip.mov'),Path('Library'),(1,2,1,0),'00_Inbox','Example',True)
        app.rows=[sample]
        paths=list(app.paths)
        root=self.directory/'drive'
        root.mkdir()
        (root/'Empty').mkdir()
        (root/'File.bin').touch()
        with patch.object(volumes,'online',return_value={'test':root}),patch.object(volumes,'identify',return_value='test'):
            app.toggle_inventory()
            view=app.inventory
            self.assertFalse(view.records)
            self.assertIsNone(view.planner)
            def sync(fn,event,**options):
                app.events.put((event,fn()))
            with patch.object(app,'work',sync):
                app.index_drives()
                app.poll()
            self.assertEqual(len(view.rows),2)
            view.hits=[(15,15,10,1)]
            view.hover(MagicMock(x=15,y=15))
            self.assertEqual(view.path.get(),str(root/'Empty'))
            self.assertEqual(view.nav.index,0)
            view.activate(0)
            self.assertFalse(view.rows)
            view.parent()
            self.assertEqual(len(view.rows),2)
            with patch.object(app,'storage_overview'):
                app.toggle_inventory()
            self.assertEqual(app.paths,paths)
            self.assertEqual(app.rows,[sample])
            self.assertTrue(sample.checked)

    def test_manual_cleanup_dialog_is_opt_in(self):
        import manual_bin
        app=self.app
        folder=self.directory/'Downloads'
        folder.mkdir()
        file=folder/'discard.txt'
        file.write_bytes(b'sample')
        row=dict(kind='File',name=file.name,issue='',size=6,modified=file.stat().st_mtime_ns)
        table=Fake()
        buttons={}
        def button(*args,**kwargs):
            buttons[kwargs['text']]=kwargs
            return Fake()
        with patch.object(ttk,'Treeview',return_value=table),patch.object(ttk,'Button',side_effect=button), \
                patch.object(manual_bin,'prepare',return_value=(manual_bin.Choice(file,'demo',sorter.stamp(file),(1,2)),)) as prep, \
                patch.object(app,'start_bin') as start,patch.object(sorter.messagebox,'askyesno',return_value=False) as ask:
            manual_bin.review(app,folder,'demo',[row])
            self.assertEqual(buttons['Move to bin…']['state'],'disabled')
            prep.assert_not_called()
            table.selection.return_value=('0',)
            buttons['Move to bin…']['command']()
            start.assert_not_called()
            self.assertEqual(ask.call_args.kwargs['default'],'no')
            ask.return_value=True
            buttons['Move to bin…']['command']()
            start.assert_called_once_with(prep.return_value)
            self.assertEqual(file.read_bytes(),b'sample')

    def test_deep_review_navigation_and_export(self):
        import deep_storage as deep,deep_view
        out=deep.Analysis({'a':dict(label='D1 · online',mount='C:/',online=True,measured=1700000000,
                                    files=1,folders=1,size=12,issues=0)})
        out.add(deep.FOLDERS,('a','.','Personal', 'Directory',12,0,1,False),'Folder')
        out.assign_codes()
        with patch.object(deep_view.View,'load'):
            v=deep_view.View(self.app)
        v.ready(out)
        self.assertEqual(v.items[0].name,'Personal')
        v.table.selection.return_value=('0',)
        v.select()
        self.assertEqual(v.detail.get(),'C:/Personal')
        with patch.object(deep,'children',return_value=[]):
            v.open(None)
            self.assertEqual(v.items,[])
            v.up()
        self.assertEqual(len(v.items),1)
        with patch.object(deep_view.review_export,'preview') as preview:
            v.preview()
            self.assertNotIn('Personal',preview.call_args.kwargs['deep_text'])
        v.close()
        self.assertTrue(v.cancel.is_set())

    def test_whole_duplicate_review_is_separate(self):
        import duplicate_view
        app=self.app
        item=sorter.Row(Path('demo.txt'),Path('Library'),(1,2,10,0),'00_Inbox','Test',True)
        app.rows=[item]
        v=duplicate_view.View(app)
        summary=dict(mode='Both',measured=1700000000,indexed_files=123,minimum=0,counts={'hashed':2},
            groups={'Directory':1},extra=0,verified=0,skipped={},offline=0,index_notes=0)
        row=dict(id=1,copies=2,drives=2,files=1,size=33,extra=33,guard='Project',cached=0)
        with patch.object(duplicate_view.ud,'groups',return_value=[row]),patch.object(duplicate_view.ud,'paths',return_value=['a','b']):
            v.show(summary)
            v.table.selection.return_value=('0',)
            v.select()
            self.assertEqual(v.current,row)
            self.assertTrue(item.checked)
            self.assertEqual(app.rows,[item])
            v.close()

    def test_software_review_window(self):
        import app_cleanup
        with patch.object(app_cleanup.Review,'load'):
            window=app_cleanup.Review(self.app)
        window.apps=[app_cleanup.App('demo','Example Trial')]
        window.mode.get.side_effect=lambda:'Suggestions'
        window.render()
        window.table.selection.return_value=('0',)
        window.select()
        window.copy_name()
        window.w.clipboard_append.assert_called_once_with('Example Trial')
        self.assertTrue(window.current.reason)

    def test_storage_embeds(self):
        snap=storage.Snapshot(1000,{}, {}, {}, [], [],None)
        self.app.events.put(('dashboard',snap))
        with patch.object(dashboard,'Dashboard',wraps=dashboard.Dashboard) as render:
            self.app.poll()
            render.assert_called_once_with(self.w,snap,self.app.storage_overview,host=self.app.storage_body)
        self.assertFalse(self.app.busy)
        self.app.storage_body.bind.assert_not_called()

    def test_multi_drive_refresh_retains_volume_identity(self):
        host=self.app.storage_body
        snap=storage.Snapshot(1700000000,{'a':'C:/','b':'D:/'},{'a':Path('C:/'),'b':Path('D:/')},{},[],[],None)
        view=dashboard.Dashboard(self.w,snap,None,host=host)
        self.assertEqual(view.scene.uid,'a')
        view.drive.current.return_value=1
        view.choose_drive('b')
        self.assertEqual(host.selected_volume,'b')
        view.scene.open.opts['command']()
        self.assertEqual(view.previous,'rings')
        view.toggle()
        view.toggle()
        self.assertEqual(view.previous,'rings')
        view.back.opts['command']()
        self.assertEqual(view.previous,'map')
        snap.drives['b']='Z:/'
        snap.mounts['b']=Path('Z:/')
        again=dashboard.Dashboard(self.w,snap,None,host=host)
        again.drive.current.assert_any_call(1)

    def test_dependency_viewer_navigation(self):
        import dependency_map as dm
        p=Path('Studio/ship.obj')
        q=p.with_suffix('.mtl')
        viewer=dm.Viewer(self.w,[dm.Node(p,(dm.Link('ship.mtl','Included','ship.mtl',q),)),dm.Node(q,())])
        viewer.follow.configure.assert_called_with(state='normal')
        viewer.jump()
        viewer.choose.current.assert_any_call(1)
        viewer.canvas.create_line.assert_called()
        viewer.pick(MagicMock(x=viewer.hits[0][0],y=viewer.hits[0][1]))
        viewer.tree.see.assert_called_with('0')

    def test_timeline_scrub_and_return(self):
        host=self.app.storage_body
        series=[storage.Reading('2026-01-0'+str(n),100,10*n,100-10*n,n) for n in (1,3,7)]
        snap=storage.Snapshot(7,{'a':'A'},{},{'a':series},[],[],None)
        view=dashboard.Dashboard(self.w,snap,None,host=host)
        host.open_timeline()
        self.assertEqual(view.timeline.index,2)
        view.timeline.scrub(MagicMock(x=72))
        self.assertEqual(view.timeline.index,0)
        view.toggle()
        view.toggle()
        self.assertEqual(view.previous,'time')
        view.timeline.select(999)
        self.assertEqual(view.timeline.index,2)

    def test_advice_reviews_without_starting_transfer(self):
        host=self.app.storage_body
        host.plan_transfer=MagicMock()
        root=Path('A/Film')
        other=storage.Reading('2026-01-01',4<<30,1<<30,3<<30,1767225600)
        snap=storage.Snapshot(other.measured,{'a':'A','b':'B'},{'a':Path('A'),'b':Path('B')},
                              {'b':[other]},[],[],None,projects=(('a',root,1234,other.measured),))
        view=dashboard.Dashboard(self.w,snap,None,host=host)
        view.advice.tree.selection.return_value=('0',)
        view.display('advice')
        view.toggle()
        view.toggle()
        self.assertEqual(view.previous,'advice')
        host.plan_transfer.assert_not_called()
        view.advice.open()
        host.plan_transfer.assert_called_once_with([root],'a',suggested='b',force_copy=True)
        view.advice.canvas.create_rectangle.assert_called()

    def test_constellation_switch_and_offline(self):
        row=sorter.Row(Path('A/Media/image.jpg'),Path('Library'),(1,2,120,0),'','',True,volume='a')
        snap=storage.Snapshot(1700000000,{'a':'A','b':'B'},{'a':Path('A')},{},[row],[],None)
        view=dashboard.Dashboard(self.w,snap,None,host=self.app.storage_body)
        view.scene.hits=[('a',0,0,90,90)]
        view.scene.click(MagicMock(x=30,y=30))
        self.assertEqual(view.previous,'folders')
        view.graph.activate(0)
        view.toggle()
        view.toggle()
        self.assertEqual(view.graph.nav.current.label,'Media')
        self.assertTrue(row.checked)
        view.drive.current.return_value=1
        view.choose_drive('b')
        self.assertIsNone(view.graph.nav)
        self.assertFalse(view.graph.hits)
        self.assertIsNone(view.scene.root)

    def test_hologram_reports_round_trip(self):
        snap=storage.Snapshot(1700000000,{}, {}, {}, [], [],None)
        view=dashboard.Dashboard(self.w,snap,None,host=self.app.storage_body)
        for i,mode in enumerate(['Capacity history','Leading file type','Archive review']):
            view.explorer.select(i)
            view.explorer.report.opts['command']()
            self.assertTrue(view.reporting)
            view.mode.set.assert_called_with(mode)
            view.toggle()
            self.assertFalse(view.reporting)
            self.assertEqual(view.explorer.active,i)

    def test_block_switch_and_close_during_job(self):
        app=self.app
        app.busy=True
        app.navigate('Recovery')
        self.assertEqual(app.page,'Organize')
        with patch.object(desktop.messagebox,'showinfo'):
            app.close()
        self.w.destroy.assert_not_called()

    def test_transfer_planner_requires_new_preview_after_edits(self):
        from types import SimpleNamespace
        import transfer_plan as tp
        submit=MagicMock()
        dialog=tp.Planner(self.w,sorter,submit)
        disk=SimpleNamespace(free=10*1024**3,total=20*1024**3)
        item=SimpleNamespace(source_uid='a',target_uid='b',source=Path('Studio'),target=Path('Archive/Studio'),
                             dirs={'.':(0,0)},files={'a.wav':(0,0,3,0)},copy_only=False)
        route=tp.Route((item,),disk,disk,3)
        dialog.approve()
        submit.assert_not_called()
        dialog.results.put(route)
        dialog.poll()
        dialog.mode(True)
        with patch.object(tp.messagebox,'askyesno',return_value=False):
            dialog.approve()
        submit.assert_not_called()
        dialog.invalidate()
        dialog.approve()
        submit.assert_not_called()
        dialog.results.put(route)
        dialog.poll()
        dialog.approve()
        submit.assert_called_once_with(route,False)

    def test_transfer_from_current_folder(self):
        row=sorter.Row(Path('A/Media/image.jpg'),Path('Library'),(1,2,120,0),'','',True,volume='a')
        snap=storage.Snapshot(1700000000,{'a':'A'},{'a':Path('A')},{},[row],[],None)
        host=self.app.storage_body
        host.plan_transfer=MagicMock()
        view=dashboard.Dashboard(self.w,snap,None,host=host)
        view.browse(view.scene.root)
        view.graph.plan()
        host.plan_transfer.assert_not_called()
        view.graph.activate(0)
        view.graph.plan()
        host.plan_transfer.assert_called_once_with([Path('A/Media')],'a')
        self.assertTrue(row.checked)

    def test_transfer_controls_embedded(self):
        app=self.app
        app.work=MagicMock()
        app.start_transfer(lambda p:'done')
        self.assertEqual(app.page,'Transfers')
        self.assertIs(app.transfer_window,app.job_area)
        app.work.assert_called_once()
        app.events.put(('done','test complete'))
        app.poll()
        self.assertIsNone(app.transfer_window)

    def test_cancel_resume(self):
        job=dict(kind='drive_move',source='S',target='D',batch='test')
        with patch.object(desktop.messagebox,'askyesno',return_value=False),patch.object(self.app,'start_transfer') as start:
            self.app.resume_job(job)
            start.assert_not_called()

    def test_startup_recovery_no_automatic_resume(self):
        with patch.object(desktop.transfer_recovery,'pending',return_value=[{}]),patch.object(self.app,'activity') as show:
            self.app.check_recovery()
            show.assert_called_once_with('Recovery')
            self.assertFalse(self.app.busy)

    def test_embedded_rule_save(self):
        self.app.navigate('Rules')
        editor=self.app.editor
        editor.draft.create('Test')
        editor.save()
        self.assertEqual(self.app.page,'Organize')
        self.assertEqual(filing_rules.load(self.directory).active,'Test')

    def test_filter_and_checks_survive_navigation(self):
        app=self.app
        app.rows=[sorter.Row(Path('a.txt'),Path('Library'),(1,2,120,0),'00_Inbox','Demo',True)]
        app.query.set('txt')
        app.navigate('Duplicates')
        app.navigate('Organize')
        self.assertTrue(app.rows[0].checked)
        self.assertEqual(app.query.get(),'txt')

    def test_source_and_check_changes_invalidate_duplicate_review(self):
        app=self.app
        app.rows=[sorter.Row(Path('a.txt'),Path('Library'),(1,2,120,0),'00_Inbox','Demo',True)]
        app.review_state=(app.rows,app.review_checks())
        app.rows[0].checked=False
        app.summary()
        self.assertIsNone(app.review_state)
        app.review_state=(app.rows,app.review_checks())
        app.listpaths()
        self.assertIsNone(app.review_state)

    def test_icon_and_metric_coverage(self):
        self.assertEqual(set(desktop.ICONS),set(desktop.PAGES))
        c=MagicMock()
        for page in desktop.PAGES: desktop.draw_tab(c,page,True)
        self.assertEqual(c.create_text.call_count,len(desktop.PAGES))
        self.assertGreaterEqual(c.create_line.call_count,len(desktop.PAGES))
        self.assertTrue(self.app.stats.create_rectangle.called)


def wait_visible(root,widget,errors,timeout=2):
    deadline=time.monotonic()+timeout
    while True:
        root.update()
        if errors: raise errors[0][1]
        if widget.winfo_viewable() and widget.winfo_width()>1 and widget.winfo_height()>1:
            return
        if time.monotonic()>=deadline:
            raise AssertionError(f'{widget} not visible, mapped={widget.winfo_ismapped()}, '
                                 f'geometry={widget.winfo_geometry()}, parent={widget.winfo_parent()}, '
                                 f'parent geometry={widget.master.winfo_geometry() if widget.master else "-"}, '
                                 f'window={root.winfo_geometry()}')
        time.sleep(.01)


class VisibilityTests(unittest.TestCase):
    def test_delayed_mapping(self):
        root=MagicMock()
        widget=MagicMock()
        widget.winfo_viewable.side_effect=[False,True]
        widget.winfo_width.return_value=widget.winfo_height.return_value=40
        wait_visible(root,widget,[])
        self.assertEqual(root.update.call_count,2)

    def test_hidden_widget_fails(self):
        root=MagicMock()
        root.winfo_viewable.return_value=False
        with self.assertRaisesRegex(AssertionError,'not visible'):
            wait_visible(root,root,[],timeout=0)


class NativeSmoke(unittest.TestCase):
    def test_open_and_switch(self):
        try: root=tk.Tk()
        except tk.TclError as ex:
            if 'display' in str(ex).lower(): self.skipTest('No Tk display')
            raise
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder,patch.object(sorter,'logdir',return_value=Path(folder)),patch.object(sorter,'defaults',return_value=[]),patch.object(desktop.archive_browser.Browser,'refresh'):
            app=sorter.App(root)
            errors=[]
            root.report_callback_exception=lambda *args:errors.append(args)
            wait_visible(root,root,errors)
            app.operations.open()
            wait_visible(root,app.operations.window,errors)
            app.operations.close()
            with patch.object(app,'storage_overview'):
                for name in desktop.PAGES:
                    app.navigate(name)
                    if name=='Organize':
                        app.rows=[sorter.Row(Path('demo.txt'),Path('Library'),(1,2,10,0),'00_Inbox','Test')]
                        app.show()
                        wait_visible(root,app.tree,errors)
                        app.rows=[]
                        app.show()
                        wait_visible(root,app.guide,errors)
                    if name=='Archives':
                        app.browser.toggle_filters()
                        app.browser.show(0,(0,[]))
                    if name=='Storage':
                        dashboard.Dashboard(root,storage.Snapshot(0,{}, {}, {}, [], [],None),None,host=app.storage_body)
                        import universal_index, volumes
                        fixture=Path(folder)/'mock-drive'
                        fixture.mkdir()
                        (fixture/'Empty').mkdir()
                        with patch.object(volumes,'online',return_value={'fixture':fixture}),patch.object(volumes,'identify',return_value='fixture'):
                            universal_index.scan(Path(folder),lambda _:None)
                            app.toggle_inventory()
                            wait_visible(root,app.inventory.canvas,errors)
                            app.inventory.activate(0)
                            self.assertEqual(app.inventory.rows,[])
                            app.inventory.parent()
                            app.toggle_inventory()
                    wait_visible(root,app.pages[name],errors)
            # Exercise actual Tk bindings and layout with disposable input.
            # Decline approval and redirect the destination inside the fixture.
            import volumes
            app.navigate('Organize')
            src=Path(folder)/'Downloads'
            src.mkdir()
            sample=src/'Resume.pdf'
            sample.write_bytes(b'disposable desktop fixture')
            app.paths=[volumes.key(src)]
            app.listpaths()
            target=Path(folder)/'Library'
            scan=sorter.scan
            def local_scan(pairs,*args,**kwargs):
                return scan([(src,target)],*args,**kwargs)
            def sync(fn,event='done',**options):
                app.busy=True
                app.events.put((event,fn()))
            with patch.object(app,'work',sync),patch.object(sorter,'scan',local_scan), \
                    patch.object(sorter.messagebox,'askyesno',return_value=False) as confirm:
                app.auto_button.invoke()
                app.poll()
                root.update_idletasks()
                confirm.assert_called_once()
                self.assertEqual(len(app.tree.get_children()),1)
                wait_visible(root,app.plan_button,errors)
                self.assertTrue(app.plan_button.instate(['!disabled']))
                self.assertIn('Copy 1',app.count.get())
                app.plan_button.invoke()
                self.assertEqual(confirm.call_count,2)
                self.assertFalse(target.exists())
                self.assertEqual(sample.read_bytes(),b'disposable desktop fixture')
            self.assertFalse(errors)
