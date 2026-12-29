"""Read-only triage of saved storage evidence. Never sum overlapping sources."""
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import sqlite3
import threading

import cleanup_activity
import deep_storage as deep
import dependency_guard
import duplicate_cleanup as dc
import duplicates
import universal_duplicates as matches
import universal_index
import volumes
from duplicates import size_text


@dataclass(frozen=True)
class Row:
    risk: str
    category: str
    name: str
    size: int
    detail: str
    action: str = ''
    payload: object = None


ORDER = ('Review','Investigate','Protected','Offline')


@dataclass
class Report:
    rows: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    potential: int | None = None
    held: int | None = None
    drives: int = 0
    offline: int = 0

    def ranked(self,risk='All',query='',largest=False):
        term = query.strip().casefold()
        rows = [r for r in self.rows if (risk=='All' or r.risk==risk)
                and term in ' '.join((r.category,r.name,r.detail)).casefold()]
        return sorted(rows,key=lambda r:(0 if largest else ORDER.index(r.risk),-r.size,r.name))


def when(timestamp):
    return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M')


def duplicates_review(out,directory,fs,cancel,progress):
    summary = matches.summary(directory)
    if not summary or summary['mode'] not in ('Both','File'):
        out.notes.append('Run Whole PC duplicates with files included.')
        return
    progress('Checking saved duplicate groups…')
    plan = dc.prepare(directory,fs,progress,cancel)
    rows = []
    # Use only file groups accepted by the existing personal-file planner.
    # It checks current metadata. Final content checks happen in the cleanup workflow.
    for g in plan.groups:
        duplicates.checkpoint(cancel)
        keep,*other = g.copies
        rows.append(Row('Review','Duplicate files',keep.path.name,g.size*len(other),
            f'{len(other)} extra copies · Proposed keeper {keep.path}\n'
            f'First extra {other[0].path}\nOpen the group to compare all paths. Contents are rechecked before moving.',
            'Review group',g))
    potential = sum(r.size for r in rows)
    with closing(matches.results(directory)) as db:
        # Each protected digest enters only one bucket. Folder excess is never added.
        for category,count,size in db.execute("""SELECT CASE
            WHEN guard LIKE '%Backup%' THEN 'Backups'
            WHEN guard LIKE '%Project%' THEN 'Project dependencies'
            ELSE 'Managed files' END AS reason,count(*),sum(extra) FROM groups
            WHERE kind='File' AND guard IS NOT NULL GROUP BY reason"""):
            rows.append(Row('Protected',category,f'{count:,} saved match groups',size,
                'Saved file excess only. Intentional copies and linked assets may be required. Excluded from potential.',
                'Inspect matches'))
    out.potential = potential
    out.rows.extend(rows)
    out.notes.append(f"Matches {when(summary['measured'])} · {plan.skipped:,} groups excluded "
                     f"({plan.shared_images:,} shared images, {plan.dependencies:,} dependencies).")


def inventory(out,directory,fs,cancel,progress):
    if not (directory/universal_index.CACHE).is_file():
        out.notes.append('Open Whole PC and scan drives to see storage rankings.')
        return
    # No installed-software inventory or uninstall commands during triage.
    analysis = deep.analyze(directory,cancel,progress,software=lambda:([],[]))
    seen = set()
    for uid,drive in analysis.drives.items():
        online = drive['online']
        out.drives += int(online)
        out.offline += int(not online)
        for group in (deep.DISKS,deep.GAMES,deep.CACHE,deep.APPS,deep.OLD,deep.FILES):
            for item in analysis.rows(group,uid):
                duplicates.checkpoint(cancel)
                key = uid,item.parent,item.name
                if not item.size or key in seen:
                    continue
                seen.add(key)
                path = Path(drive['mount'])/item.parent/item.name
                role = matches.protection(Path(item.parent)/item.name,item.project)
                reason = (role or dependency_guard.file_reason(path) or
                          ('Manage through the owning app' if group in (deep.GAMES,deep.APPS,deep.DISKS,deep.CACHE) else ''))
                if group==deep.FILES and not reason:
                    # Arbitrary large files are not automatically cleanup opportunities.
                    continue
                category = {'Backup':'Backups','Project':'Project dependencies','Managed':'Managed files'}.get(role,group) if group in (deep.FILES,deep.OLD) else group
                risk = 'Offline' if not online else 'Protected' if reason else 'Investigate'
                detail = (f"Saved {when(drive['measured'])} · {path}\n{item.category} · "
                          f"{reason or deep.HINTS[group]}\n"
                          + ('Reconnect this drive and rescan before acting.' if not online else
                             'Footprint only. Folders can overlap. Preserve backups and project assets.'))
                out.rows.append(Row(risk,category,item.name,item.size,detail,
                                    'Deep analysis' if online else 'Open Whole PC',group))
    out.notes.append(f"Index · oldest snapshot {when(min(d['measured'] for d in analysis.drives.values()))}.")


def quarantine(out,directory,fs,cancel,progress):
    path = directory/'history.sqlite3'
    if not path.is_file():
        out.held = 0
        return
    progress('Checking recorded quarantine locations…')
    amounts = {}
    missing = 0
    mounts = volumes.online()
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory = sqlite3.Row
        seen = set()
        for row in db.execute("""SELECT * FROM entries WHERE kind='bin'
                AND state IN ('done','planned','undoing','purging') ORDER BY id DESC"""):
            duplicates.checkpoint(cancel)
            item = cleanup_activity.inspect(db,row,mounts,fs,{})
            if not item.present:
                missing += 1
                continue
            if item.target in seen:
                continue
            seen.add(item.target)
            key = row['batch']
            size,count = amounts.get(key,(0,0))
            amounts[key] = size+item.size,count+1
    out.held = sum(size for size,_ in amounts.values())
    for batch,(size,count) in amounts.items():
        out.rows.append(Row('Investigate','Quarantine',batch,size,
            f'{count:,} files match recorded bin metadata. This space is still occupied.\n'
            'Review dependencies and keeper paths in Cleanup. Manual and older entries may only be restorable.',
            'Review batch',batch))
    if missing:
        out.notes.append(f'{missing:,} unconfirmed bin entries excluded. Check Cleanup.')


def analyze(directory,fs,progress,cancel):
    out = Report()
    for source,label in ((duplicates_review,'Duplicates'),(quarantine,'Cleanup'),(inventory,'Whole PC')):
        duplicates.checkpoint(cancel)
        try:
            source(out,directory,fs,cancel,progress)
        except (sqlite3.Error,ValueError,OSError,KeyError,TypeError,OverflowError) as ex:
            duplicates.checkpoint(cancel)
            out.notes.append(f'{label} unavailable · {ex}')
    duplicates.checkpoint(cancel)
    return out


class Center:
    def __init__(self,app,host):
        import tkinter as tk
        from tkinter import ttk
        import desktop as ui
        self.app = app
        self.report = Report()
        bar = ui.row(host,2)
        app.action(bar,'Analyze saved scans',self.refresh,True)
        app.action(bar,'Whole PC',self.storage)
        app.action(bar,'Find duplicates',self.matches)
        app.action(bar,'App cleanup…',self.apps)
        app.action(bar,'Cleanup history',lambda:app.navigate('Cleanup'),side='right')
        self.canvas = tk.Canvas(host,height=64,bg=ui.BG,highlightthickness=0)
        self.canvas.pack(fill='x',pady=6)
        self.canvas.bind('<Configure>',lambda event:self.metrics(event.width))
        ui.label(host,'Potential counts personal duplicate groups with at least 10 MiB extra. Other sizes can overlap. Quarantine frees 0 B.',
                 12,wraplength=805).pack(anchor='w')
        self.note = ui.label(host,'Analyze saved scans to rank files and folders. No drives are rescanned or files changed.',12,ui.TEXT,wraplength=800)
        self.note.pack(anchor='w',pady=5)
        bar = ui.row(host,3)
        def combo(values,width):
            box = ttk.Combobox(bar,state='readonly',values=values,width=width)
            box.current(0)
            box.pack(side='left',padx=(0,8))
            box.bind('<<ComboboxSelected>>',self.render)
            return box
        self.risk = combo(('All',*ORDER),14)
        self.order = combo(('Risk, then size','Largest first'),15)
        ui.label(bar,'Find').pack(side='left',padx=4)
        self.query = tk.StringVar(value='')
        ttk.Entry(bar,textvariable=self.query,width=21).pack(side='left')
        self.next = app.action(bar,'Next',lambda:self.page(self.offset+100),side='right')
        self.prev = app.action(bar,'Back',lambda:self.page(self.offset-100),side='right')
        self.next.configure(state='disabled')
        self.prev.configure(state='disabled')
        self.count = ui.label(bar)
        self.count.pack(side='right')
        footer = ttk.Frame(host)
        footer.pack(side='bottom',fill='x',pady=5)
        self.go = app.action(footer,'Review',self.open,True,side='right')
        self.go.configure(state='disabled')
        self.detail = tk.Text(footer,height=4,wrap='word',relief='flat',bg=ui.PANEL,fg=ui.TEXT,
                              font=('Segoe UI',-12),padx=8,pady=5,state='disabled')
        scroll = ttk.Scrollbar(footer,command=self.detail.yview)
        scroll.pack(side='right',fill='y')
        self.detail.configure(yscrollcommand=scroll.set)
        self.detail.pack(fill='x',expand=True)
        area = ttk.Frame(host)
        area.pack(fill='both',expand=True,pady=4)
        cols = ('Priority','Category','File or batch','Logical size')
        self.table = ttk.Treeview(area,columns=cols,show='headings',selectmode='browse',height=5)
        for name,width in zip(cols,(115,205,300,118)):
            anchor = 'e' if name==cols[-1] else 'w'
            self.table.heading(name,text=name,anchor=anchor)
            self.table.column(name,width=width,anchor=anchor,stretch=name==cols[2])
        app.scroll_grid(area,self.table)
        self.table.bind('<<TreeviewSelect>>',self.select)
        self.table.bind('<Return>',lambda _:self.open())
        self.query.trace_add('write',self.render)
        self.rows = []
        self.current = None

    def metrics(self,width):
        import desktop as ui
        r = self.report
        size = lambda n:'—' if n is None else size_text(n)
        ui.metrics(self.canvas,width,[('DUPLICATE POTENTIAL',size(r.potential),ui.TEXT),
            ('IN QUARANTINE',size(r.held),ui.SUB),('INDEXED ONLINE',str(r.drives),ui.TEXT),
            ('OFFLINE',str(r.offline),ui.SUB)])

    def refresh(self):
        app = self.app
        if app.busy or app.operations.blocked(): return
        directory = app.fs.logdir()
        stop = threading.Event()
        app.work(lambda:analyze(directory,app.fs,app.progress,stop),'reclaim',
                 name='Storage reclamation analysis',cancel=stop.set)

    def ready(self,report):
        self.report = report
        self.note.configure(text='  '.join(report.notes))
        self.metrics(self.canvas.winfo_width())
        self.render()

    def render(self,*_):
        self.rows = self.report.ranked(self.risk.get(),self.query.get(),self.order.current()==1)
        self.page(0)

    def page(self,offset):
        self.offset = offset
        self.prev.configure(state='normal' if offset else 'disabled')
        self.next.configure(state='normal' if offset+100<len(self.rows) else 'disabled')
        self.count.configure(text=f'{len(self.rows):,} · Page {offset//100+1}')
        self.table.delete(*self.table.get_children())
        for i,r in enumerate(self.rows[offset:offset+100],offset):
            self.table.insert('','end',iid=str(i),values=(r.risk,r.category,r.name,size_text(r.size)))
        if self.rows: self.table.selection_set(str(offset))
        self.select()

    def select(self,*_):
        keys = self.table.selection()
        self.current = r = self.rows[int(keys[0])] if keys and int(keys[0])<len(self.rows) else None
        self.detail.configure(state='normal')
        self.detail.delete('1.0','end')
        self.detail.insert('end',r.detail if r else 'No matching entries. Check the filters and scan coverage.')
        self.detail.configure(state='disabled')
        self.go.configure(text=r.action if r else 'Review',state='normal' if r and r.action else 'disabled')

    def storage(self):
        self.app.navigate('Storage',inventory=True)

    def matches(self):
        import duplicate_view
        self.app.operations.review(lambda:duplicate_view.View(self.app))

    def apps(self):
        import app_cleanup
        if not self.app.operations.blocked(): app_cleanup.Review(self.app)

    def open(self):
        app = self.app
        if app.busy or app.operations.blocked(): return
        r = self.current
        if not r: return
        if r.action=='Review group':
            dc.review(app,dc.Plan((r.payload,),(),0,0))
        elif r.action=='Review batch':
            app.navigate('Cleanup',batch=r.payload)
        elif r.action=='Open Whole PC':
            self.storage()
        elif r.action=='Inspect matches':
            self.matches()
        elif r.action=='Deep analysis':
            import deep_view
            app.operations.review(lambda:deep_view.View(app,group=r.payload))
