"""Build a reversible cleanup plan from the local Whole PC database only."""
from contextlib import closing
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
import re

import cleanup
import dependency_guard as protection
import duplicates
import manual_bin
import universal_duplicates as ud
import volumes


MINIMUMS = (10, 1, 100, 0)
DEFAULT_MINIMUM = MINIMUMS[0] << 20


@dataclass(frozen=True)
class Group:
    number: int
    digest: str
    copies: tuple  # keeper first
    size: int
    chosen: bool = False


@dataclass(frozen=True)
class Folder:
    number: int
    paths: tuple
    size: int
    guard: str


@dataclass(frozen=True)
class Plan:
    groups: tuple
    folders: tuple
    skipped: int
    nested: int
    shared_images: int = 0
    dependencies: int = 0
    small: int = 0
    minimum: int = DEFAULT_MINIMUM


def priority(path):
    # Prefer a filed original to an inbox copy, then an unsuffixed name.
    rel = path.relative_to(Path.home())
    return (rel.parts[0].casefold() in ('downloads', 'desktop'),
            bool(re.search(r'(?:\(\d+\)|[ -]copy(?: \(\d+\))?)$', path.stem, re.I)),
            len(rel.parts), str(rel).casefold())


def collapse(folders):
    """Only collapse a group when all its copies sit under one matching parent set."""
    roots = {}
    visible = []
    for group in sorted(folders, key=lambda g: min(len(p.parts) for _,p in g.paths)):
        parents = [next(((roots[uid,a],p.relative_to(a)) for a in p.parents if (uid,a) in roots), None)
                   for uid,p in group.paths]
        if (parents and parents[0] is not None and len(set(parents)) == 1
                and parents[0][0][1] == len(group.paths)):
            continue
        visible.append(group)
        for key in group.paths:
            roots[key] = group.number,len(group.paths)
    return tuple(sorted(visible, key=lambda g: -g.size))


def candidates(db, kind):
    # The compound member index lets SQLite skip guarded file groups entirely.
    query = """SELECT g.rowid AS number,g.digest,g.size,g.copies,g.guard,
               m.uid,m.rel,r.mount FROM groups g
               JOIN members m ON m.kind=g.kind AND m.digest=g.digest
               JOIN roots r ON r.uid=m.uid WHERE g.kind=?"""
    if kind == 'File':
        query += ' AND g.guard IS NULL AND g.drives=1'
    rows = db.execute(query+' ORDER BY g.rowid', (kind,))
    for number, members in groupby(rows, lambda row: row['number']):
        items = list(members)
        if len(items) == items[0]['copies'] and len(items) >= 2:
            yield number, items


def check(item, fs):
    manual_bin.verify(item, fs)
    fs.check_project(item.path.parent)
    reason = protection.automatic_reason(item.path) or protection.live_reason(item.path.parent)
    if reason:
        raise ValueError(f'{reason} · cleanup blocked. Refresh the review.')
    if ud.protection(Path(item.path.relative_to(Path.home())), False) or cleanup.pending(item.path,item.signature):
        raise ValueError('Protected or unfinished file. Refresh the review.')


def prepare(directory, fs, progress, cancel, minimum=DEFAULT_MINIMUM):
    duplicates.checkpoint(cancel)
    if not (directory/ud.RESULT).is_file():
        raise ValueError('Run Duplicates → Whole PC → Start scan first.')
    mounts = volumes.online()
    shared_images = dependencies = small = 0
    markers = {}
    groups, folders, protected = [], [], set()
    with closing(ud.results(directory)) as db:
        total = db.execute("SELECT count(*) FROM groups WHERE kind='File'").fetchone()[0]
        progress('Grouping matching folders…')
        for number, rows in candidates(db, 'Directory'):
            duplicates.checkpoint(cancel)
            paths = tuple((r['uid'], Path(r['mount'])/r['rel']) for r in rows)
            if any(not p.is_absolute() or '..' in p.parts or mounts.get(uid)!=Path(p.anchor)
                   for uid,p in paths):
                continue
            guard = rows[0]['guard'] or ''
            if guard:
                protected.update(paths)
            folders.append(Folder(number, paths, rows[0]['size'], guard))
        checked = set()
        for i,(number,rows) in enumerate(candidates(db, 'File')):
            duplicates.checkpoint(cancel)
            if i%50 == 0:
                progress(f'Checking personal files · {i:,} groups reviewed')
            if duplicates.image_roles([Path(r['mount'])/r['rel'] for r in rows]):
                shared_images += 1
                continue
            if any(protection.automatic_reason(Path(r['mount'])/r['rel']) for r in rows):
                dependencies += 1
                continue
            if rows[0]['size']*(len(rows)-1) < minimum:
                small += 1
                continue
            choices = []
            try:
                for r in rows:
                    duplicates.checkpoint(cancel)
                    path = Path(r['mount'])/r['rel']
                    uid = r['uid']
                    if (path.name.casefold().endswith(cleanup.PARTIAL) or any((uid,a) in protected for a in path.parents) or
                            path.is_relative_to(directory) or ud.protection(Path(r['rel']),False)):
                        raise ValueError('Protected location')
                    item = manual_bin.validate(path,uid,fs)
                    if (item.signature[2]!=r['size']
                            or cleanup.pending(path,item.signature)):
                        raise ValueError('Stale or unfinished file')
                    if path.parent not in checked:
                        if protection.live_reason(path.parent,markers):
                            dependencies += 1
                            raise ValueError('Application or project folder')
                        fs.check_project(path.parent)
                        checked.add(path.parent)
                    choices.append(item)
                if len({c.signature[:2] for c in choices}) != len(rows):
                    raise ValueError('Aliased files')
            except (OSError,ValueError):
                continue
            choices.sort(key=lambda c: priority(c.path))
            groups.append(Group(number,rows[0]['digest'],tuple(choices),rows[0]['size']))
    visible = collapse(folders)
    groups.sort(key=lambda g: -g.size*(len(g.copies)-1))
    return Plan(tuple(groups),visible,total-len(groups),len(folders)-len(visible),shared_images,dependencies,small,minimum)


def execute(directory, groups, fs, progress, review_days=30, minimum=DEFAULT_MINIMUM):
    keepers, seen, retained = {}, set(), {}
    for group in groups:
        if len(group.copies)<2:
            raise ValueError('Missing keeper')
        if duplicates.image_roles([item.path for item in group.copies]):
            raise ValueError('Shared image paths are protected. Keep all catalog variants.')
        if group.size*(len(group.copies)-1)<minimum:
            raise ValueError('Group is below the cleanup minimum.')
        for item in group.copies:
            if item.signature[2]!=group.size or protection.automatic_reason(item.path):
                raise ValueError('Protected asset or changed size. Cleanup stopped.')
            if item.path in seen:
                raise ValueError('Overlapping cleanup groups')
            seen.add(item.path)
        for item in group.copies[1:]:
            keepers[item] = (group.copies[0],group.digest)
            retained[item] = (group.copies[0].path,'Selected by you' if group.chosen else
                              'Automatic choice by folder, copy suffix and path')

    verified = {}
    def guard(item, sha):
        keep, expected = keepers[item]
        if sha != expected or keep.uid!=item.uid or keep.signature[:2]==item.signature[:2]:
            raise ValueError('Duplicate changed. Scan again.')
        check(item,fs)
        check(keep,fs)
        if keep not in verified:
            if fs.digest(keep.path).hex()!=expected:
                raise ValueError('Retained file no longer matches. Scan again.')
            check(keep,fs)
            verified[keep] = ud.signature(keep.path.lstat())
        elif ud.signature(keep.path.lstat())!=verified[keep]:
            raise ValueError('Retained file changed after verification.')
    return manual_bin.move(directory,tuple(keepers),fs,progress,guard=guard,review_days=review_days,keepers=retained)


def review(app, plan):
    """The UI can only approve a subset of the checked file groups."""
    from dataclasses import replace
    import tkinter as tk
    from tkinter import ttk,messagebox
    from duplicates import size_text
    box = tk.Toplevel(app.w)
    box.title('Berserk Studios  /  Automatic duplicate cleanup')
    box.geometry(f'{min(1040,box.winfo_screenwidth()-40)}x{min(700,box.winfo_screenheight()-85)}')
    box.transient(app.w)
    box.grab_set()
    box.bind('<Escape>',lambda _:box.destroy())

    def band(side='top'):
        frame = ttk.Frame(box)
        frame.pack(side=side,fill='x',padx=14,pady=5)
        return frame

    groups = list(plan.groups)
    excluded = set()
    offset = 0
    top = band()
    mode = ttk.Combobox(top,state='readonly',width=25,
                        values=('Automatic cleanup','Matching folders'))
    mode.current(0)
    mode.pack(side='left')
    prev = ttk.Button(top,text='← Previous',command=lambda:page(offset-100))
    prev.pack(side='left',padx=5)
    nxt = ttk.Button(top,text='Next →',command=lambda:page(offset+100))
    nxt.pack(side='left')
    count = ttk.Label(top)
    count.pack(side='left',padx=10)
    floor = f'{plan.minimum >> 20} MiB minimum' if plan.minimum else 'All sizes'
    ttk.Label(band(),text=f'{floor} per group   /   {plan.dependencies:,} dependency exclusions   /   '
              f'{plan.shared_images:,} shared images   /   {plan.small:,} below minimum').pack(anchor='w')
    hint = ttk.Label(band(),wraplength=895)
    hint.pack(anchor='w')
    bottom = band('bottom')
    ttk.Button(bottom,text='Close',command=box.destroy).pack(side='right')
    submit = ttk.Button(bottom,text='Review cleanup…',style='Accent.TButton',command=lambda:approve())
    submit.pack(side='right',padx=6)
    interval = ttk.Combobox(bottom,values=['Review in 7 days','Review in 30 days','Review in 90 days'],width=18,state='readonly')
    interval.current(1)
    interval.pack(side='right',padx=5)
    summary = ttk.Label(bottom)
    summary.pack(side='left')
    actions = band('bottom')
    toggle = ttk.Button(actions,command=lambda:include())
    toggle.pack(side='left')
    choose = ttk.Button(actions,command=lambda:select_copy())
    choose.pack(side='left',padx=6)
    message = ttk.Label(actions)
    message.pack(side='left')
    area = band('bottom')
    paths = tk.Listbox(area,height=5,exportselection=False)
    app.scroll_grid(area,paths)
    frame = ttk.Frame(box)
    frame.pack(fill='both',expand=True,padx=14)
    table = ttk.Treeview(frame,columns=('ID','Decision','Name','Copies','Extra'),show='headings',selectmode='browse')
    for name,width in zip(table['columns'],(75,190,325,75,115)):
        table.heading(name,text=name,anchor='w')
        table.column(name,width=width,stretch=name=='Name')
    app.scroll_grid(frame,table)

    def selected():
        ids = table.selection()
        return int(ids[0]) if ids else None

    def totals():
        sizes = [(len(g.copies)-1,g.size) for i,g in enumerate(groups) if i not in excluded]
        n = sum(c for c,s in sizes)
        volume = size_text(sum(c*s for c,s in sizes))
        summary.configure(text=f'{n:,} files · {volume} to bin · 0 B freed now')
        submit.configure(state='normal' if n and not mode.current() else 'disabled')
        return n,volume

    def detail(*_):
        paths.delete(0,'end')
        i = selected()
        toggle.configure(state='disabled',text='Exclude group')
        choose.configure(state='disabled',text='Keep selected copy')
        message.configure(text='')
        if i is None: return
        if mode.current():
            g = plan.folders[i]
            for uid,p in g.paths:
                role = ud.protection(p,False)
                prefix = 'Backup candidate' if role=='Backup' else 'Managed' if role else 'Review'
                paths.insert('end',f'{prefix}    {p}')
            choose.configure(text='Plan archive copy…')
            same = len({uid for uid,p in g.paths})==1
            message.configure(text='Same volume · consider a separate physical drive.' if same else 'Check existing backups before copying.')
        else:
            for j,c in enumerate(groups[i].copies):
                paths.insert('end',('KEEP   ' if not j else 'LEAVE   ' if i in excluded else 'BIN   ')+str(c.path))
            toggle.configure(state='normal',text='Include group' if i in excluded else 'Exclude group')

    def enable(*_):
        i = selected()
        if i is None or not paths.curselection(): return
        j = paths.curselection()[0]
        allowed = 'Managed' not in plan.folders[i].guard if mode.current() else j!=0 and i not in excluded
        choose.configure(state='normal' if allowed else 'disabled')

    def page(start,focus=None):
        nonlocal offset
        offset = max(0,start)
        folders = mode.current()
        items = plan.folders if folders else groups
        table.delete(*table.get_children())
        for i in range(offset,min(offset+100,len(items))):
            g = items[i]
            if folders:
                decision,name,n = g.guard or 'Review only',g.paths[0][1].name,len(g.paths)
            else:
                decision = 'Excluded' if i in excluded else 'Keep first'
                name,n = g.copies[0].path.name,len(g.copies)
            table.insert('','end',iid=str(i),values=(g.number,decision,name,n,size_text(g.size*(n-1))))
        prev.configure(state='normal' if offset else 'disabled')
        nxt.configure(state='normal' if offset+100<len(items) else 'disabled')
        count.configure(text=f'{len(items):,} groups · Page {offset//100+1}')
        hint.configure(text=(f'{plan.nested:,} nested groups hidden. Folder sizes may overlap. Select a path to plan a verified copy. Folders never enter automatic cleanup.'
                       if folders else f'{plan.skipped:,} groups excluded in total. Check KEEP paths. Approval covers all pages.'
                       if groups else 'No eligible file groups at this minimum. Protected files stay excluded at every size. See Matching folders for archive options.'))
        if items:
            table.selection_set(str(offset if focus is None else focus))
        detail()
        totals()

    def include():
        i = selected()
        if i is None or mode.current(): return
        excluded.symmetric_difference_update({i})
        page(offset,i)

    def select_copy():
        i = selected()
        if i is None or not paths.curselection(): return
        j = paths.curselection()[0]
        if mode.current():
            if 'Managed' in plan.folders[i].guard: return
            uid,path = plan.folders[i].paths[j]
            box.destroy()
            app.drive_folder([path],uid,force_copy=True)
        else:
            copies = groups[i].copies
            groups[i] = replace(groups[i],chosen=True,copies=(copies[j],)+copies[:j]+copies[j+1:])
            page(offset,i)

    def approve():
        n,volume = totals()
        if not n or mode.current(): return
        days = (7,30,90)[interval.current()]
        if not messagebox.askyesno('Approve duplicate cleanup?',
            f'Move {n:,} redundant files ({volume}) across all pages to the Library Sorter bin?\n\n'
            'Each group keeps its first copy. Originals will leave their current paths. External links may break. '
            f'This clears the sort preview. No disk space is freed. Review in {days} days in Recovery. '
            'Nothing expires automatically. Restore with Recovery → Undo selected.',
            parent=box,default='no'): return
        box.destroy()
        app.clean_duplicates(tuple(g for i,g in enumerate(groups) if i not in excluded),days,plan.minimum)

    table.bind('<<TreeviewSelect>>',detail)
    paths.bind('<<ListboxSelect>>',enable)
    mode.bind('<<ComboboxSelected>>',lambda _:page(0))
    page(0)
