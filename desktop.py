"""Native single-window desktop for Library Sorter."""
from pathlib import Path
import os
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox

import berserk_brand
import operations
import live_transfer
import archive_browser
import duplicates
import receipts
import rule_editor
import transfer_recovery
import volumes

BG='#101010'
RAIL='#060606'
PANEL='#1b1b1b'
LINE='#393939'
TEXT='#f5f5f5'
SUB='#bbbbbb'
MINT='#ffffff'
BLUE='#d0d0d0'
AMBER='#a5a5a5'
ACTIVE='#292929'
PAGES={
    'Organize':'Choose sources. Organize my files prepares a verified copy plan for your approval.',
    'Storage':'Click a drive. Scroll to zoom, drag the background to pan or drag a node to arrange it.',
    'Duplicates':'Compare content across drives and adjust the current transfer.',
    'Archives':'Search local records, including drives that are offline.',
    'Transfers':'Copy a project or transfer an entire folder across drives.',
    'Recovery':'Resume interrupted jobs and undo recorded operations.',
    'Rules':'Set priorities, test suggestions and manage local presets.',
    'Cleanup':'Review quarantine and restore files. Totals cover the selected batch unless marked Whole PC.',
    'Reclaim':'Rank saved storage opportunities by risk and size. Open a review before changing anything.',
}
ICONS={
    'Reclaim':[(3,17,17,17),(4,13,9,8,12,11,18,4),(12,4,18,4,18,10)],
    'Cleanup':[(2,5,18,5,18,18,2,18,2,5),(5,2,15,2),(6,11,9,14,14,9)],
    'Organize':[(1,5,8,5,10,8,19,8,19,18,1,18,1,5),(4,12,15,12)],
    'Storage':[(2,17,18,17),(4,13,4,8),(10,13,10,3),(16,13,16,6)],
    'Duplicates':[(7,7,18,7,18,18,7,18,7,7),(4,13,2,13,2,2,13,2,13,4)],
    'Archives':[(2,2,18,2,18,7,2,7,2,2),(4,8,4,18,16,18,16,8),(8,11,12,11)],
    'Transfers':[(2,6,17,6,13,2),(18,14,3,14,7,18)],
    'Recovery':[(2,3,2,9,8,9),(2,9,6,4,12,3,17,6,18,12,14,17,8,18,4,15),(10,7,10,11,13,13)],
    'Rules':[(2,5,9,5),(14,5,18,5),(2,15,5,15),(10,15,18,15),(9,3,14,3,14,7,9,7,9,3),(5,13,10,13,10,17,5,17,5,13)]
}


def theme(w):
    w.configure(bg=BG)
    for prop,color in [('background',BG),('foreground',TEXT),('selectBackground','#484848'),
                       ('selectForeground',TEXT),('insertBackground',TEXT),('highlightBackground',LINE),
                       ('highlightColor',MINT),('activeBackground',LINE),('activeForeground',TEXT)]:
        w.option_add('*'+prop,color)
    w.option_add('*Font',('Segoe UI',-13))
    w.option_add('*Listbox.background',PANEL)
    w.option_add('*Listbox.borderWidth',0)
    style=ttk.Style(w)
    style.theme_use('clam')
    style.configure('.',font=('Segoe UI',-13),background=BG,foreground=TEXT,
                    fieldbackground=PANEL,bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,
                    selectbackground='#494949',selectforeground=TEXT,insertcolor=TEXT,arrowcolor=SUB)
    style.configure('TButton',width=0,background=PANEL,padding=(11,7),borderwidth=1,focuscolor=MINT)
    style.map('TButton',background=[('disabled',BG),('pressed','#424242'),('active','#303030')],
              foreground=[('disabled','#909090'),('active',TEXT)])
    style.configure('Accent.TButton',background=MINT,foreground=RAIL,font=('Segoe UI',-13,'bold'),
                    bordercolor=MINT,lightcolor=MINT,darkcolor=MINT,focuscolor=RAIL)
    style.map('Accent.TButton',background=[('disabled',LINE),('pressed','#bcbcbc'),('active','#e1e1e1')],
              foreground=[('disabled',SUB),('active',RAIL)])
    style.configure('TEntry',padding=6)
    style.configure('TCombobox',padding=5,background=PANEL)
    style.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',TEXT)],
              background=[('active',LINE),('readonly',PANEL)],selectbackground=[('readonly',PANEL)])
    style.map('TCheckbutton',background=[('active',BG)],indicatorbackground=[('selected',MINT),('!selected',PANEL)])
    for direction in ['Horizontal','Vertical']:
        style.configure(direction+'.TScrollbar',background=LINE,troughcolor=BG,arrowcolor=SUB)
    style.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=31)
    style.map('Treeview',background=[('selected','#434343')],foreground=[('selected','white')])
    style.configure('Treeview.Heading',font=('Segoe UI',-12,'bold'),background='#242424',foreground=SUB,padding=7)
    style.map('Treeview.Heading',background=[('active',LINE)])
    style.configure('Horizontal.TProgressbar',background=MINT,troughcolor=LINE,borderwidth=0)


def draw_tab(c,page,active,hover=False):
    bg=ACTIVE if active else PANEL if hover else RAIL
    fg=MINT if active else TEXT if hover else SUB
    c.delete('all')
    c.configure(bg=bg)
    if active: c.create_rectangle(0,6,3,34,fill=MINT,outline='')
    for points in ICONS[page]:
        c.create_line(*(n+(16 if i%2==0 else 10) for i,n in enumerate(points)),fill=fg,width=2,joinstyle='round')
    c.create_text(49,20,text=page,anchor='w',fill=fg,font=('Segoe UI',-14,'bold' if active else 'normal'))


def label(parent,text='',size=13,fg=SUB,bg=BG,bold=False,**opts):
    return tk.Label(parent,text=text,font=('Segoe UI',-size,'bold' if bold else 'normal'),
                    fg=fg,bg=bg,anchor='w',justify='left',**opts)


def row(parent,pad=5):
    bar=ttk.Frame(parent)
    bar.pack(fill='x',pady=pad)
    return bar


def clear(frame):
    for child in frame.winfo_children(): child.destroy()


def metrics(canvas,width,items):
    canvas.delete('all')
    for i,(title,value,color) in enumerate(items):
        l=i*(width+10)//len(items)
        r=(i+1)*(width+10)//len(items)-10
        canvas.create_rectangle(l,0,r,64,outline='',fill=PANEL)
        canvas.create_rectangle(l+14,17,l+20,23,outline='',fill=color)
        canvas.create_text(l+28,20,text=title,fill=SUB,anchor='w',font=('Segoe UI',-12,'bold'))
        canvas.create_text(l+14,45,text=value,fill=TEXT,anchor='w',font=('Segoe UI',-21,'bold'))


class Workspace:
    def build(self,w,fs):
        self.fs=fs
        self.w=w
        self.page=None
        self.browser=self.editor=self.transfer_window=None
        self.status=tk.StringVar(value='Ready. Choose your sources, then preview the suggested destinations.')
        w.geometry(f'{min(1370,w.winfo_screenwidth()-30)}x{min(880,w.winfo_screenheight()-66)}')
        w.minsize(1050,655)
        theme(w)
        rail=tk.Frame(w,width=179,bg=RAIL)
        rail.pack(side='left',fill='y')
        rail.pack_propagate(False)
        self.brand=berserk_brand.install(w,rail,RAIL,TEXT,MINT)
        self.tabs={}
        for i,name in enumerate(PAGES):
            if i in (0,4):
                label(rail,'WORKSPACE' if not i else 'MANAGEMENT',11,SUB,RAIL,True).pack(anchor='w',padx=19,pady=(16,8))
            c=tk.Canvas(rail,height=36,bg=RAIL,highlightthickness=0,cursor='hand2',takefocus=True)
            c.pack(fill='x',padx=7,pady=2)
            self.tabs[name]=c
            for event in ('<Button-1>','<Return>','<space>'):
                c.bind(event,lambda _,p=name:self.navigate(p))
            for event in ('<Enter>','<FocusIn>','<Leave>','<FocusOut>'):
                c.bind(event,lambda _,p=name,h=event in ('<Enter>','<FocusIn>'):draw_tab(self.tabs[p],p,p==self.page,h))
            w.bind(f'<Control-Key-{i+1}>',lambda _,p=name:self.navigate(p))
        label(rail,'LOCAL ONLY    /    '+berserk_brand.VERSION,11,MINT,RAIL,True).pack(side='bottom',anchor='w',padx=17,pady=18)
        self.action(rail,'Open reports',lambda:os.startfile(fs.logdir()),side='bottom',margin=0)
        outer=tk.Frame(w,bg=BG)
        outer.pack(side='left',fill='both',expand=True,padx=20,pady=(12,8))
        def fit(event):
            # Give wide monitors a centered workspace without squeezing small windows.
            outer.pack_configure(padx=max(20,(event.width-179-1280)//2))
        w.bind('<Configure>',lambda event:fit(event) if event.widget is w else None,add='+')
        self.heading=tk.StringVar()
        self.subtitle=tk.StringVar()
        head=row(outer,2)
        label(head,size=26,fg=TEXT,bold=True,textvariable=self.heading).pack(side='left')
        self.operations=operations.Manager(self,head)
        self.indicator=ttk.Progressbar(head,mode='indeterminate',length=115)
        label(outer,textvariable=self.subtitle).pack(anchor='w',pady=(0,11))
        label(outer,textvariable=self.status,size=12,fg=MINT,wraplength=810).pack(side='bottom',fill='x',pady=(7,0))
        self.pages={name:ttk.Frame(outer) for name in PAGES}
        self.organizer(self.pages['Organize'])
        self.storage_page()
        self.duplicate_page()
        self.navigate('Organize')
        w.protocol('WM_DELETE_WINDOW',self.close)
        w.after(120,self.poll)
        w.after(300,self.check_recovery)

    def action(self,parent,title,fn,primary=False,side='left',margin=6):
        b=ttk.Button(parent,text=title,style='Accent.TButton' if primary else 'TButton',
                     command=lambda:None if self.busy else fn())
        b.pack(side=side,padx=(0,margin))
        return b

    def navigate(self,page,*,batch=None,inventory=False):
        if self.busy or self.w.grab_current() is not None: return
        if self.browser and self.browser.busy:
            self.status.set('Finish or cancel the archive operation before switching pages.')
            return
        if self.page:
            self.pages[self.page].pack_forget()
            if self.page!=page:
                self.status.set('')
        self.page=page
        self.heading.set(page)
        self.subtitle.set(PAGES[page])
        self.pages[page].pack(fill='both',expand=True)
        for name,c in self.tabs.items(): draw_tab(c,name,name==page)
        if page=='Archives':
            if self.browser is None:
                self.browser=archive_browser.Browser(self.w,self.fs.logdir(),self.fs,host=self.pages[page],operations=self.operations)
            else: self.browser.refresh()
        if page=='Rules':
            if self.editor is None: self.open_editor()
            else: self.editor.paths=list(self.paths)
        if page in ('Transfers','Recovery'): self.activity(page)
        if page=='Cleanup':
            if batch is None: self.load_cleanup()
            else: self.load_cleanup(batch)
        if page=='Reclaim':
            import reclamation
            if not hasattr(self,'reclaim'):
                self.reclaim=reclamation.Center(self,self.pages[page])
            elif self.reclaim.report.notes:
                self.status.set('Showing previous results. Analyze saved scans again after changes.')
        if page=='Storage':
            if inventory and not self.whole_pc: self.toggle_inventory()
            elif self.whole_pc: self.inventory.reload()
            elif not self.storage_body.winfo_children(): self.storage_overview()

    def check_recovery(self):
        if self.page=='Organize' and not self.busy and transfer_recovery.pending(self.fs.logdir()):
            self.navigate('Recovery')
            self.status.set('Interrupted transfers found. Review the receipt before resuming.')

    def open_editor(self):
        host=self.pages['Rules']
        clear(host)
        self.editor=rule_editor.Editor(self.w,self.fs.logdir(),self.paths,self.fs,self.saved_rules,
                                     host=host,reset=self.open_editor)

    def saved_rules(self,name):
        self.rows=[]
        self.mode.set('All')
        self.query.set('')
        self.previewed=False
        self.show()
        self.open_editor()
        self.navigate('Organize')
        self.status.set(f'Active preset · {name}. Preview again to apply the new suggestions.')

    def organizer(self,host):
        self.stats=tk.Canvas(host,height=64,bg=BG,highlightthickness=0)
        self.previewed=False
        self.reviewing=None
        self.source_bar=f=ttk.Frame(host)
        f.pack(fill='x',pady=5)
        self.source_title=label(f,'Source folders',16,TEXT,bold=True)
        self.source_title.pack(side='left',padx=(0,14))
        self.stats.bind('<Configure>',lambda _:self.update_stats())
        self.action(f,'Add folder…',self.add)
        self.remove_button=self.action(f,'Remove from list',self.remove)
        self.remove_button.configure(state='disabled')
        self.pipeline_button=self.action(f,'Set pipeline…',self.configure_pipeline)
        self.operation_button=self.action(f,'Copy or move…',self.configure_operation)
        self.scope_button=self.action(f,'Choose subfolders…',self.pick_scope)
        f=row(host,2)
        self.sources=tk.Listbox(f,height=3,selectmode='extended',exportselection=False,
                                font=('Segoe UI',-13),highlightthickness=1,relief='flat')
        self.sources.pack(side='left',expand=True,fill='both')
        def selected(*_):
            for button in (self.pipeline_button,self.operation_button,self.remove_button):
                button.configure(state='normal' if self.sources.curselection() else 'disabled')
        self.sources.bind('<<ListboxSelect>>',selected)
        sb=ttk.Scrollbar(f,command=self.sources.yview)
        sb.pack(side='left',fill='y')
        self.sources.config(yscrollcommand=sb.set)
        self.listpaths()
        f=row(host,7)
        self.auto_button=self.action(f,'Organize my files',lambda:self.preview(True),True)
        self.preview_button=self.action(f,'Preview sort',self.preview)
        self.action(f,'My folders…',lambda:self.fs.destinations.editor(self))
        self.action(f,'Create Library folders…',self.make,side='right',margin=0)
        self.full=tk.BooleanVar(value=False)
        ttk.Checkbutton(f,text='Include filed copies in preview',variable=self.full).pack(side='left',padx=4)
        self.guide=guide=ttk.Frame(host)
        self.prompt=label(guide,size=18,fg=TEXT,bold=True)
        self.prompt.pack(anchor='w',pady=(14,3))
        self.guidance=label(guide,wraplength=760)
        self.guidance.pack(anchor='w',pady=(0,16))
        cards=row(guide,3)
        for i,(page,title,caption) in enumerate([
                ('Storage','Explore storage','See drive space and selected files.'),
                ('Duplicates','Find duplicates','Compare files without deleting them.'),
                ('Transfers','Transfer a folder','Plan a copy or move to another drive.')]):
            card=tk.Frame(cards,bg=PANEL,padx=14,pady=12)
            card.grid(row=0,column=i,sticky='nsew',padx=(0,8 if i<2 else 0))
            cards.columnconfigure(i,weight=1,uniform='tasks')
            label(card,caption,13,SUB,PANEL,wraplength=215,height=2).pack(anchor='w',pady=(0,5))
            self.action(card,title+'  →',lambda p=page:self.navigate(p))
        self.results=host=ttk.Frame(host)
        f=row(host,2)
        label(f,'Review suggestions',15,TEXT,bold=True).pack(side='left')
        self.media_view=tk.BooleanVar(value=False)
        ttk.Checkbutton(f,text='Media details',variable=self.media_view,command=self.show).pack(side='left',padx=12)
        self.plan_button=self.action(f,'Review plan…',lambda:self.run(None),True)
        self.action(f,'Timeline…',lambda:self.fs.timeline.open_dialog(self))
        self.query=tk.StringVar()
        self.mode=tk.StringVar(value='All')
        self.filter=ttk.Entry(f,textvariable=self.query,width=22)
        self.filter.pack(side='right')
        label(f,'Search').pack(side='right',padx=6)
        ttk.Combobox(f,textvariable=self.mode,values=['All','Ready','Review','Attention','Duplicate','Events','Cleanup','Phone','My folders','Date review','Checked','Copy','Move','Results'],
                     state='readonly',width=12).pack(side='right',padx=6)
        self.detailtext=tk.StringVar()
        self.count=tk.StringVar()
        footer=ttk.Frame(host)
        footer.pack(side='bottom',fill='x')
        label(footer,textvariable=self.detailtext,size=12,wraplength=810).pack(fill='x',pady=5)
        label(footer,textvariable=self.count,fg=TEXT,bold=True).pack(fill='x',pady=4)
        actions=row(footer)
        self.copy_button=self.action(actions,'Copy & verify',lambda:self.run(False),True)
        self.move_button=self.action(actions,'Move checked…',lambda:self.run(True))
        self.action(actions,'Choose files by folder…',self.pick_batch)
        self.action(actions,'Assign selected…',self.assign)
        self.action(actions,'Clear checks',lambda:self.mark(False),side='right',margin=0)
        self.action(actions,'Check visible',lambda:self.mark(True),side='right')
        f=ttk.Frame(host)
        f.pack(fill='both',expand=True)
        tree=self.tree=ttk.Treeview(f,columns=('check','state','file','folder','reason'),show='headings',height=4)
        for col,title,width in zip(tree['columns'],('Use','Status','Filename','Destination folder','Reason'),(51,112,178,236,217)):
            tree.heading(col,text=title,anchor='w')
            tree.column(col,width=width,minwidth=45,stretch=col in ('file','folder'))
        tree.tag_configure('Review',foreground=AMBER)
        tree.tag_configure('checked',background=ACTIVE,foreground=MINT)
        self.scroll_grid(f,tree)
        self.placeholder=label(tree,'',14,SUB,PANEL)
        tree.bind('<ButtonRelease-1>',self.toggle)
        tree.bind('<space>',self.toggle)
        tree.bind('<<TreeviewSelect>>',self.detail)
        self.mode.trace_add('write',self.show)
        self.query.trace_add('write',self.show)
        self.show()

    def organize_state(self,checked):
        active=bool(self.rows)
        count=len(self.paths)
        self.auto_button.configure(state='normal' if count else 'disabled')
        self.scope_button.configure(state='normal' if count else 'disabled')
        self.source_title.configure(text=f'Source folders   /   {count}')
        self.preview_button.configure(state='normal' if count else 'disabled',
                                      text='Refresh preview' if active else 'Preview sort')
        self.sources.configure(height=2 if active else min(8,max(3,count)))
        planned=any(r.operation for r in self.rows)
        self.plan_button.configure(state='normal' if planned and checked else 'disabled')
        self.copy_button.configure(style='TButton' if planned else 'Accent.TButton')
        for button in (self.copy_button,self.move_button):
            button.configure(state='normal' if checked else 'disabled')
        if active!=self.reviewing:
            self.reviewing=active
            if active:
                self.guide.pack_forget()
                self.stats.pack(before=self.source_bar,fill='x',pady=(0,6))
                self.results.pack(fill='both',expand=True)
            else:
                self.results.pack_forget()
                self.stats.pack_forget()
                self.guide.pack(fill='x')
        if not active:
            if not count:
                title='Add a folder to get started'
                hint='For a first test, choose a folder with a few disposable files. Removing a folder from this list leaves its files alone.'
            elif self.previewed:
                title='No eligible files in this preview'
                hint='Check skipped folders and offline drives, or include filed copies and preview again. Open reports for scan details.'
            else:
                title='Ready to organize'
                hint='Organize my files checks matches and asks before copying. Select a source and choose Set pipeline for Cleanup, Phone or event imports. Preview sort is manual.'
            self.prompt.configure(text=title)
            self.guidance.configure(text=hint)

    def scroll_grid(self,frame,tree):
        for axis in ('x','y'):
            bar=ttk.Scrollbar(frame,orient='horizontal' if axis=='x' else 'vertical',command=getattr(tree,axis+'view'))
            tree.configure(**{axis+'scrollcommand':bar.set})
            bar.grid(row=int(axis=='x'),column=int(axis=='y'),sticky='ew' if axis=='x' else 'ns')
        frame.columnconfigure(0,weight=1)
        frame.rowconfigure(0,weight=1)
        tree.grid(row=0,column=0,sticky='nsew')

    def update_stats(self):
        metrics(self.stats,self.stats.winfo_width(),[
            ('SOURCES',str(len(self.paths)),BLUE),('READY',f'{sum(r.status=="Ready" for r in self.rows):,}',MINT),
            ('REVIEW',f'{sum(r.status=="Review" for r in self.rows):,}',AMBER),
            ('CHECKED SIZE',duplicates.size_text(sum(r.sig[2] for r in self.rows if r.checked)),BLUE)])

    def toggle_inventory(self):
        if self.busy: return
        self.whole_pc=not self.whole_pc
        self.restore_storage_button()
        if self.whole_pc:
            from inventory_view import Inventory
            self.storage_body.pack_forget()
            self.time_button.pack_forget()
            self.scope_switch.configure(text='← Source map')
            self.scope_hint.configure(text='Open a personal folder to review files for cleanup.')
            self.inventory_host.pack(fill='both',expand=True)
            if self.inventory is None:
                self.inventory=Inventory(self.inventory_host,self.fs.logdir(),self)
            else: self.inventory.reload()
        else:
            self.inventory_host.pack_forget()
            self.scope_switch.configure(text='Whole PC')
            self.time_button.pack(side='left',before=self.scope_hint,padx=(0,6))
            self.scope_hint.configure(text='Source map · Eligible files only')
            self.storage_body.pack(fill='both',expand=True)
            if not self.storage_body.winfo_children(): self.storage_overview()

    def restore_storage_button(self):
        self.dashboard_button.configure(text='Scan all drives' if self.whole_pc else 'Refresh storage',
            command=lambda:None if self.busy else self.index_drives() if self.whole_pc else self.storage_overview())

    def storage_page(self):
        host=self.pages['Storage']
        f=row(host,1)
        self.whole_pc=False
        self.inventory=None
        self.inventory_host=ttk.Frame(host)
        self.scope_switch=self.action(f,'Whole PC',self.toggle_inventory)
        self.dashboard_button=self.action(f,'Refresh storage',self.storage_overview,True)
        def timeline():
            if self.storage_body.winfo_children():
                self.storage_body.open_timeline()
        import app_cleanup,deep_view
        self.action(f,'Deep analysis…',lambda:self.operations.review(lambda:deep_view.View(self)))
        self.action(f,'App cleanup…',lambda:None if self.operations.blocked() else app_cleanup.Review(self))
        self.time_button=self.action(f,'Time Machine',timeline)
        self.scope_hint=label(f,'Source map · Eligible files only',12)
        self.scope_hint.pack(side='left',padx=5)
        self.storage_body=ttk.Frame(host)
        self.storage_body.layout_directory=self.fs.logdir()
        self.storage_body.plan_transfer=self.drive_folder
        self.storage_body.review_duplicates=lambda:self.navigate('Duplicates')
        self.storage_body.pack(fill='both',expand=True)

    def duplicate_page(self):
        host=self.pages['Duplicates']
        f=row(host)
        import duplicate_view
        self.action(f,'Whole PC…',lambda:self.operations.review(lambda:duplicate_view.View(self)))
        self.duplicate_button=self.action(f,'Find duplicates…',self.find_duplicates,True)
        self.action(f,'Clean duplicates…',self.clean_duplicates)
        import duplicate_cleanup as dc
        label(f,'Min. extra per group').pack(side='left',padx=6)
        self.cleanup_min=ttk.Combobox(f,state='readonly',width=10,
            values=[f'{n} MiB' if n else 'All sizes' for n in dc.MINIMUMS])
        self.cleanup_min.current(0)
        self.cleanup_min.pack(side='left')
        self.dupe_body=ttk.Frame(host)
        self.dupe_body.pack(fill='both',expand=True)
        self.dupe_empty('Choose Find duplicates to compare your selected sources.')

    def review_checks(self):
        return {i for i,r in enumerate(self.rows) if r.checked and r.status=='Ready'}

    def dupe_empty(self,message):
        self.review_state=None
        clear(self.dupe_body)
        card=tk.Frame(self.dupe_body,bg=PANEL,padx=22,pady=18)
        card.pack(fill='x',pady=12)
        label(card,message,16,TEXT,PANEL,True,wraplength=740).pack(anchor='w')
        label(card,'Files stay in place. You can uncheck extra copies before transferring.',14,SUB,PANEL).pack(anchor='w',pady=8)
        self.action(card,'Review source folders',lambda:self.navigate('Organize'))

    def duplicate_review(self,result):
        groups,summary=result
        def updated():
            self.query.set('')
            self.mode.set('Checked' if any(r.checked for r in self.rows) else 'All')
            self.dupe_empty('Checks updated. Run another comparison when your sources change.')
            self.navigate('Organize')
        clear(self.dupe_body)
        if groups:
            self.review_state=(self.rows,self.review_checks())
            duplicates.Review(self.w,groups,self.rows,summary,updated,host=self.dupe_body,
                              cancel=lambda:self.dupe_empty('Review cancelled. Checks unchanged.'))
        else: self.dupe_empty(summary)

    def activity(self,page):
        host=self.pages[page]
        clear(host)
        directory=self.fs.logdir()
        history=receipts.history(directory)
        jobs=transfer_recovery.pending(directory)
        if page=='Transfers':
            f=row(host,0)
            for i,(title,info,action,fn) in enumerate([
                ('Transfer planner','Preview whole folders and compare space on both drives.','Plan transfer…',self.drive_folder),
                ('Copy project','Keep linked assets together and retain the source.','Choose project…',self.project)]):
                card=tk.Frame(f,bg=PANEL,padx=16,pady=14)
                card.grid(row=0,column=i,padx=(0,6) if i==0 else (6,0),sticky='nsew')
                f.columnconfigure(i,weight=1,uniform='card')
                label(card,title,17,TEXT,PANEL,True).pack(fill='x')
                label(card,info,13,SUB,PANEL,wraplength=335,height=2).pack(fill='x',pady=6)
                self.action(card,action,fn,i==0)
                if i==1: self.action(card,'Dependency map…',self.dependencies)
            self.job_area=ttk.Frame(host)
            self.job_area.pack(fill='x',pady=7)
            label(self.job_area,'No active transfer. Review finished jobs below or open Recovery to undo.',12).pack(anchor='w')
        else:
            f=row(host)
            label(f,f'Interrupted transfers   /   {len(jobs)}',16,TEXT,bold=True).pack(side='left')
            self.action(f,'Refresh drives',lambda:self.activity(page),side='right',margin=0)
            self.action(f,'Cleanup activity',lambda:self.navigate('Cleanup'),side='right')
            if jobs:
                picker=ttk.Combobox(host,state='readonly',values=[
                    f"{job['phase']}    ·    {Path(job['source']).name}    ·    {job['batch']}" for job in jobs])
                picker.current(0)
                picker.pack(fill='x')
                text=tk.StringVar()
                def describe(*_):
                    job=jobs[picker.current()]
                    mounts=volumes.online()
                    offline=[v[-8:] for v in (job['src_vol'],job['dst_vol']) if v not in mounts]
                    state='Reconnect '+', '.join(offline) if offline else 'Both volumes detected'
                    text.set(f"{state}   /   {job['source']}  →  {job['target']}\n{job['detail'] or ''}")
                picker.bind('<<ComboboxSelected>>',describe)
                describe()
                f=row(host)
                self.action(f,'Resume selected…',lambda:self.resume_job(jobs[picker.current()]),True)
                label(f,textvariable=text,size=12,wraplength=600).pack(side='left',padx=6)
            else:
                label(host,'No interrupted transfers. Completed receipts remain available for rollback.',
                      13,MINT,PANEL,padx=14,pady=16).pack(fill='x',pady=6)
        if not history:
            label(host,'No receipts yet',17,TEXT,bold=True).pack(anchor='w',pady=(18,4))
            label(host,'After a file operation, you can review its receipt here and check what can be undone.').pack(anchor='w')
            return
        if page=='Recovery':
            from datetime import date
            flagged=receipts.protected_bins(directory)
            if flagged:
                label(host,f'{sum(flagged.values()):,} bin entries may be dependencies. Review marked receipts before undoing a batch.',
                      13,TEXT,wraplength=775).pack(anchor='w')
            due=sum(1 for r in history if r['ready'] and '-duplicates-review-' in r['batch'] and
                    r['batch'].split('-duplicates-review-')[-1][:10]<=date.today().isoformat())
            if due:
                label(host,f'{due} duplicate cleanup batches due for review. Open Cleanup to restore or review for purge.',13,TEXT).pack(anchor='w')
        f=row(host,9)
        label(f,'Operation history',16,TEXT,bold=True).pack(side='left')
        self.action(f,'View receipt',lambda:self.receipt_action(tree,False),side='right',margin=0)
        if page=='Recovery':
            self.action(f,'Undo selected…',lambda:self.receipt_action(tree,True),side='right')
        else: self.action(f,'Go to recovery',lambda:self.navigate('Recovery'),side='right')
        area=ttk.Frame(host)
        area.pack(fill='both',expand=True)
        tree=ttk.Treeview(area,columns=('batch','done','undone','uncertain'),show='headings',selectmode='browse',height=5)
        for col,title,width in zip(tree['columns'],('Receipt · newest first','Recorded','Undone','Uncertain'),(400,106,106,106)):
            tree.heading(col,text=title,anchor='w')
            tree.column(col,width=width,stretch=col=='batch')
        self.scroll_grid(area,tree)
        for r in history:
            prefix='[Review] ' if page=='Recovery' and r['batch'] in flagged else ''
            tree.insert('','end',iid=r['batch'],values=(prefix+r['batch'],r['ready'],r['restored'],r['uncertain']))
        label(host,'Counts include folders. Inspect uncertain entries before acting.' if history else
              'No receipts yet. Verified operations will appear here.',12).pack(anchor='w',pady=7)

    def receipt_action(self,tree,undo):
        if not tree.selection(): return messagebox.showinfo('History','Select a receipt first.')
        batch=tree.selection()[0]
        directory=self.fs.logdir()
        if not undo:
            db=receipts.connect(directory)
            try: receipts.export(db,directory,batch)
            finally: db.close()
            subprocess.Popen(['notepad.exe',str(directory/(batch+'.jsonl'))])
            return
        if '-manual-bin-' in batch:
            if not messagebox.askyesno('Restore from Library Sorter bin?',batch+'\nRestore files to their original folders? Changed files, missing folders and occupied paths are skipped.',default='no'): return
        elif not messagebox.askyesno('Undo receipt?',batch+'\nRestore moves and relocate verified copies to .LibrarySorter-Recovery. Keep both drives connected. Changed files and occupied paths are skipped. Retained copies still use space.',default='no'): return
        if self.operations.blocked(): return
        self.rows=[]
        def task():
            done,skip=receipts.undo(directory,batch,self.fs.restore_entry)
            return f'{done} undone, {skip} skipped. See the receipt for recovery paths.'
        self.work(task,name="Undo receipt")

    def resume_job(self,job):
        if self.operations.blocked(): return
        move=job['kind']=='drive_move'
        if move and not messagebox.askyesno('Resume verified move?',
                f"{job['batch']}\n{job['source']}\n→ {job['target']}\nResume and remove remaining originals after verification? Check your backup first.",default='no'): return
        self.rows=[]
        self.start_transfer(lambda progress:transfer_recovery.resume(
            self.fs.logdir(),job['batch'],self.fs,progress,confirm_move=move))

    def start_transfer(self,operation):
        if self.operations.blocked() or self.busy: return
        self.navigate('Transfers')
        box=self.transfer_window=self.job_area
        for child in self.pages['Transfers'].winfo_children():
            if child is not box:
                child.pack_forget()
        clear(box)
        label(box,'Verified transfer',18,TEXT,bold=True).pack(anchor='w',pady=8)
        meter=live_transfer.Meter()
        control=transfer_recovery.Controls(self.progress,meter)
        live_transfer.Panel(box,meter)
        bar=ttk.Frame(box)
        bar.pack(fill='x')
        self.status.set('Checking transfer…')
        def toggle():
            if control.go.is_set():
                control.pause()
                pause.configure(text='Resume')
                self.status.set('Pausing at the next safe boundary…')
            else:
                control.resume()
                pause.configure(text='Pause')
                self.status.set('Transfer in progress.')
            self.operations.render()
        def stop():
            control.cancel()
            if 'main' in self.operations.jobs:
                self.operations.jobs['main'].stopping=True
                self.operations.render()
            pause.configure(state='disabled')
            cancel.configure(state='disabled')
            self.status.set('Stopping at the next safe boundary…')
        pause=ttk.Button(bar,text='Pause',command=toggle)
        pause.pack(side='left',padx=(0,6))
        cancel=ttk.Button(bar,text='Stop and save',command=stop)
        cancel.pack(side='left')
        label(bar,'Keep both drives connected through final verification and cleanup.',12).pack(side='left',padx=10)
        self.work(lambda:operation(control),name='Verified transfer',cancel=stop,pause=toggle,control=control)
        self.status.set('Transfer in progress. Pause and stop take effect at safe boundaries.')
