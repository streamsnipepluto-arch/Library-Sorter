"""Local cleanup history. Only the private SQLite journal authorizes restoration."""
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from itertools import groupby
import json
import shutil
import sqlite3

import dependency_guard
import manual_bin
import receipts
import universal_duplicates as ud
import volumes
from duplicates import size_text


def free_bytes(folder):
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def begin(journal, holding, keepers):
    db = journal.db
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS cleanup_runs(batch TEXT PRIMARY KEY, before_bytes INTEGER, after_bytes INTEGER)')
        db.execute('CREATE TABLE IF NOT EXISTS cleanup_kept(batch TEXT, source TEXT, keeper TEXT, reason TEXT, PRIMARY KEY(batch,source))')
        db.execute('INSERT INTO cleanup_runs VALUES(?,?,NULL)',(journal.batch,free_bytes(holding)))
        if keepers:
            db.executemany('INSERT INTO cleanup_kept VALUES(?,?,?,?)',
                ((journal.batch,str(item.path),str(path),why) for item,(path,why) in keepers.items()))


def finish(journal, holding):
    with journal.db:
        journal.db.execute('UPDATE cleanup_runs SET after_bytes=? WHERE batch=?',(free_bytes(holding),journal.batch))


@dataclass(frozen=True)
class Item:
    key: int
    source: str
    target: str
    size: int
    status: str
    caution: str
    detail: str
    keeper: str
    reason: str
    eligible: bool
    present: bool = False
    recorded: bool = False


@dataclass
class Report:
    batches: list
    batch: str
    items: list
    before: int | None
    after: int | None
    comparison: str

    @property
    def held(self):
        return [i for i in self.items if i.present]

    @property
    def review(self):
        return [i for i in self.items if i.status not in ('Restored','Skipped','Purged')
                and (i.caution or i.status!='In bin')]


def inspect(db, row, mounts, fs, kept):
    state = row['state']
    source,target = row['source'],row['target']
    keeper,why = kept.get(source,('','Not recorded' if '-duplicates-' in row['batch'] else 'Manual selection'))
    detail = row['detail'] or ''
    size = 0
    present = False
    status = {'undone':'Restored','skipped':'Skipped','purged':'Purged'}.get(state,'Check receipt')
    eligible = state in ('done','planned','undoing','purging')
    try:
        sig = tuple(json.loads(row['signature']))
        size = int(sig[2])
        if eligible:
            current = volumes.remap(db,row,mounts)
            source,target = current['source'],current['target']
            p = Path(target)
            if p.parent!=Path.home()/manual_bin.BIN or not manual_bin.personal(Path(source).parent):
                raise ValueError('Unexpected bin or original path')
            fs.ensure(p.parent)
            if fs.stamp(p)!=sig:
                raise ValueError('File identity or metadata changed')
            present = True
            status = 'In bin' if state=='done' else 'Interrupted'
            fs.ensure(Path(source).parent)
            try:
                Path(source).lstat()
            except FileNotFoundError:
                pass
            else:
                status,detail = 'Conflict','Original path occupied. Nothing will be overwritten.'
    except FileNotFoundError:
        status,detail = 'Missing','Bin file or original folder missing. Check the receipt.'
    except (OSError,ValueError,TypeError,IndexError) as ex:
        status,detail = 'Unavailable',str(ex)
    return Item(row['id'],source,target,size,status,dependency_guard.automatic_reason(Path(source)),
                detail,keeper,why,eligible,present,state in ('done','undone','purged','purging'))


def comparison(directory, db):
    """Reconcile recorded bin moves with exact snapshot members, capped per digest."""
    if not (directory/ud.RESULT).is_file():
        return 'No saved Whole PC file comparison.'
    try:
        with closing(ud.results(directory)) as matches:
            snapshot = json.loads(matches.execute('SELECT data FROM summary').fetchone()[0])
            if snapshot['mode'] not in ('Both','File'):
                return 'Last scan covered folders only.'
            # Query each digest once even when a group has thousands of copies.
            # A newly occupied original path invalidates the inferred reduction.
            removed = {}
            mounts = volumes.online()
            rows = db.execute("""SELECT DISTINCT sha256,src_vol,src_rel FROM entries e
                JOIN locations ON entry=e.id WHERE kind='bin' AND state IN ('done','purged')
                ORDER BY sha256""")
            for digest,entries in groupby(rows,lambda r:r[0]):
                group = matches.execute("SELECT size,extra FROM groups WHERE kind='File' AND digest=?",
                                        (digest,)).fetchone()
                if not group:
                    continue
                paths = set()
                for _,uid,rel in entries:
                    try:
                        original = volumes.resolve(uid,rel,mounts)
                        if original.is_relative_to(Path.home()):
                            original.lstat()
                    except FileNotFoundError:
                        paths.add((uid,rel))
                    except (OSError,ValueError):
                        continue
                if paths:
                    members = matches.execute("SELECT uid,rel FROM members WHERE kind='File' AND digest=?",(digest,))
                    count = sum((uid,rel) in paths for uid,rel in members)
                    removed[digest] = min(group['extra'],count*group['size'])
            initial = snapshot['extra']
            remaining = max(0,initial-sum(removed.values()))
            return (f'Whole PC file excess · saved {size_text(initial)} → estimated {size_text(remaining)} '
                    f'after recorded bin moves ({size_text(sum(removed.values()))}). Includes protected matches.')
    except (sqlite3.Error,ValueError,TypeError,KeyError):
        return 'Saved comparison unavailable. Refresh Whole PC to update duplicate totals.'


def load(directory, fs, batch=None):
    with closing(receipts.connect(directory)) as db:
        db.execute('BEGIN')
        batches = [r[0] for r in db.execute("""SELECT batch FROM entries WHERE kind='bin'
                   GROUP BY batch ORDER BY max(id) DESC""")]
        if not batches:
            return Report([], '', [], None,None,'')
        if batch not in batches:
            batch = batches[0]
        kept = {}
        before = after = None
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='cleanup_runs'").fetchone():
            usage = db.execute('SELECT before_bytes,after_bytes FROM cleanup_runs WHERE batch=?',(batch,)).fetchone()
            if usage:
                before,after = usage
                kept = {r[0]:(r[1],r[2]) for r in db.execute(
                    'SELECT source,keeper,reason FROM cleanup_kept WHERE batch=?',(batch,))}
        mounts = volumes.online()
        items = [inspect(db,r,mounts,fs,kept) for r in db.execute(
            "SELECT * FROM entries WHERE kind='bin' AND batch=? ORDER BY id",(batch,))]
        return Report(batches,batch,items,before,after,comparison(directory,db))


class Dashboard:
    """Receipt picker and paginated, searchable view of one batch."""
    def __init__(self,app,host,report):
        import tkinter as tk
        from tkinter import ttk
        import desktop as ui
        self.app,self.report = app,report
        ui.clear(host)
        audit = ui.row(host,2)
        app.action(audit,'Run purge check',self.run_audit,side='right')
        self.open_audit = app.action(audit,'View report',self.view_audit,side='right')
        self.audit_label = ui.label(audit,'',12,ui.TEXT)
        self.audit_label.pack(side='left')
        import purge_audit
        self.show_audit(purge_audit.latest(app.fs.logdir()))
        if not report.batches:
            ui.label(host,'No cleanup receipts yet',18,ui.TEXT,bold=True).pack(anchor='w',pady=12)
            ui.label(host,'Scanning alone leaves files in place. Completed bin operations will appear here.').pack(anchor='w')
            app.action(ui.row(host),'Review duplicates',lambda:app.navigate('Duplicates'),True)
            return
        top = ui.row(host,2)
        ui.label(top,'Batch',14,ui.TEXT,bold=True).pack(side='left',padx=(0,10))
        app.action(top,'Refresh',lambda:app.load_cleanup(report.batch),side='right')
        self.batches = ttk.Combobox(top,state='readonly',values=report.batches)
        self.batches.current(report.batches.index(report.batch))
        self.batches.pack(side='left',fill='x',expand=True,padx=(0,10))
        self.batches.bind('<<ComboboxSelected>>',lambda _:app.load_cleanup(self.batches.get()))
        held = report.held
        stats = [('IN BIN',f'{len(held):,}',ui.TEXT),
                 ('BIN SIZE',size_text(sum(i.size for i in held)),ui.SUB),
                 ('RESTORED',str(sum(i.status=='Restored' for i in report.items)),ui.TEXT),
                 ('REVIEW',str(len(report.review)),ui.AMBER),
                 ('PURGED SIZE',size_text(sum(i.size for i in report.items if i.status=='Purged')),ui.SUB)]
        canvas = tk.Canvas(host,height=64,bg=ui.BG,highlightthickness=0)
        canvas.pack(fill='x',pady=6)
        canvas.bind('<Configure>',lambda e:ui.metrics(canvas,e.width,stats))
        free = lambda n:'unknown' if n is None else size_text(n)
        usage = ('Free space was not recorded for this batch.' if report.before is None and report.after is None
                 else f'Drive free at cleanup · {free(report.before)} → {free(report.after)} (all drive activity).')
        ui.label(host,usage+' Purged size is logical. Quarantine frees 0 B.',12,ui.TEXT,wraplength=795).pack(anchor='w')
        ui.label(host,report.comparison,12,wraplength=795).pack(anchor='w',pady=(2,5))
        counts = Counter(i.caution for i in report.review if i.caution)
        moved = [i for i in report.items if i.recorded]
        line = f'Originally moved · {len(moved):,} files / {size_text(sum(i.size for i in moved))}     ' + ('  /  '.join(f'{reason} {n:,}' for reason,n in counts.most_common(4))
                or 'No active dependency flags')
        ui.label(host,line,12,ui.TEXT,wraplength=795).pack(anchor='w')
        bar = ui.row(host,2)
        self.mode = ttk.Combobox(bar,values=['All entries','In bin','Review','Restored','Skipped','Purged'],width=13,state='readonly')
        self.mode.current(0)
        self.mode.pack(side='left')
        self.mode.bind('<<ComboboxSelected>>',lambda _:self.filter())
        ui.label(bar,'Find').pack(side='left',padx=6)
        self.query = tk.StringVar(value='')
        ttk.Entry(bar,textvariable=self.query,width=22).pack(side='left')
        self.count = ui.label(bar)
        self.count.pack(side='left',padx=8)
        self.nxt = app.action(bar,'Next →',lambda:self.page(self.offset+100),side='right')
        self.prev = app.action(bar,'← Previous',lambda:self.page(self.offset-100),side='right')
        footer = ttk.Frame(host)
        footer.pack(side='bottom',fill='x',pady=4)
        self.single = app.action(footer,'Restore selected…',lambda:self.restore(False),True)
        self.batch = app.action(footer,'Undo batch…',lambda:self.restore(True))
        if not any(i.eligible for i in report.items):
            self.batch.configure(state='disabled')
        self.purge = app.action(footer,'Preview purge…',self.preview_purge,side='right')
        ui.label(footer,'Ctrl or Shift to select files for purge.',12).pack(side='left',padx=6)
        box = ttk.Frame(host)
        box.pack(side='bottom',fill='x',pady=4)
        self.details = tk.Text(box,height=4,wrap='word',state='disabled',relief='flat',bg=ui.PANEL,fg=ui.TEXT,
                               font=('Segoe UI',-12),padx=9,pady=5)
        scroll = ttk.Scrollbar(box,command=self.details.yview)
        scroll.pack(side='right',fill='y')
        self.details.configure(yscrollcommand=scroll.set)
        self.details.pack(side='left',fill='x',expand=True)
        area = ttk.Frame(host)
        area.pack(fill='both',expand=True,pady=4)
        columns = ('Status','File','Original folder','Current protection','Size')
        self.tree = ttk.Treeview(area,columns=columns,show='headings',selectmode='extended',height=5)
        for name,width in zip(columns,(103,180,200,152,94)):
            anchor = 'e' if name=='Size' else 'w'
            self.tree.heading(name,text=name,anchor=anchor)
            self.tree.column(name,width=width,stretch=name in ('File','Original folder'),anchor=anchor)
        app.scroll_grid(area,self.tree)
        self.tree.bind('<<TreeviewSelect>>',self.select)
        self.query.trace_add('write',self.filter)
        self.filter()

    def filter(self,*_):
        mode = self.mode.get()
        needle = self.query.get().casefold().strip()
        review = {i.key for i in self.report.review}
        self.rows = [i for i in self.report.items if
                     (mode=='All entries' or (mode=='In bin' and i.present) or mode==i.status or (mode=='Review' and i.key in review))
                     and needle in ' '.join((i.source,i.keeper,i.caution,i.detail)).casefold()]
        self.page(0)

    def page(self,offset):
        self.offset = offset
        self.tree.delete(*self.tree.get_children())
        self.visible = {}
        for i in self.rows[offset:offset+100]:
            self.visible[str(i.key)] = i
            p = Path(i.source)
            self.tree.insert('','end',iid=str(i.key),values=(i.status,p.name,str(p.parent),i.caution or '—',size_text(i.size)))
        self.count.configure(text=f'{len(self.rows):,} entries · Page {offset//100+1}')
        self.prev.configure(state='normal' if offset else 'disabled')
        self.nxt.configure(state='normal' if offset+100<len(self.rows) else 'disabled')
        if self.visible:
            self.tree.selection_set(next(iter(self.visible)))
        self.select()

    def select(self,*_):
        keys = self.tree.selection()
        self.current = i = self.visible.get(keys[0]) if len(keys)==1 else None
        self.purge.configure(state='normal' if keys else 'disabled')
        self.single.configure(state='normal' if i and i.status in ('In bin','Interrupted') else 'disabled')
        self.details.configure(state='normal')
        self.details.delete('1.0','end')
        if i:
            lines = [f'Original   {i.source}',f'Bin path   {i.target}',f'Kept at cleanup   {i.keeper}  ·  {i.reason}' if i.keeper
                     else f'Kept copy   {i.reason}',i.detail]
            self.details.insert('end','\n'.join(lines))
        else:
            self.details.insert('end',f'{len(keys)} selected on this page.' if keys else 'No matching entries.')
        self.details.configure(state='disabled')

    def show_audit(self,result):
        self.audit_label.configure(text='Windows purge check   /   '+result.message)
        self.open_audit.configure(state='normal' if result.report else 'disabled')

    def view_audit(self):
        import purge_audit
        result = purge_audit.latest(self.app.fs.logdir())
        self.show_audit(result)
        purge_audit.display(self.app,result)

    def run_audit(self):
        import purge_audit
        if self.app.busy or self.app.operations.blocked():
            return
        directory = self.app.fs.logdir()
        self.audit_label.configure(text='Testing disposable files in a temporary profile…')
        self.open_audit.configure(state='disabled')
        self.app.work(lambda:purge_audit.run(directory),'purge-audit',name='Windows purge check')

    def preview_purge(self):
        import quarantine
        if self.app.busy or self.app.operations.blocked():
            return
        selected = tuple(self.visible[k] for k in self.tree.selection())
        if not selected: return
        directory = self.app.fs.logdir()
        self.app.work(lambda:quarantine.preview(directory,self.report.batch,selected,self.app.fs,self.app.progress),
                      'purge-preview',name='Verify purge selection')

    def restore(self,whole):
        from tkinter import messagebox
        if self.app.busy or self.app.operations.blocked():
            return
        if whole:
            count = sum(i.eligible for i in self.report.items)
            if not count: return
            subject = f'All {count:,} eligible entries across all pages and filters'
            key = None
        else:
            if not self.current or self.current.status not in ('In bin','Interrupted'): return
            subject,key = self.current.source,self.current.key
        if messagebox.askyesno('Restore from quarantine?',f'{self.report.batch}\n\n{subject}\n\n'
                'Restore to original paths? Close affected applications first. Changed files and conflicts are skipped. '
                'This clears your sort preview.',default='no',parent=self.app.w):
            self.app.load_cleanup(self.report.batch,restore=True,key=key)
