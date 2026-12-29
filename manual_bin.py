"""Explicit Windows same-volume removal. No permanent delete or copy fallback."""
from dataclasses import dataclass
from pathlib import Path
import uuid

import dependency_guard
import receipts
import transfer_recovery
import volumes

PERSONAL={'downloads','desktop','documents','pictures','music','videos'}
BIN='.LibrarySorter-Bin'


@dataclass(frozen=True)
class Choice:
    path:Path
    uid:str
    signature:tuple
    parent_id:tuple


def personal(folder):
    try: parts=folder.relative_to(Path.home()).parts
    except ValueError: return False
    return bool(parts and parts[0].casefold() in PERSONAL and '..' not in parts)


def validate(path,uid,fs):
    if not personal(path.parent) or path.is_relative_to(fs.HERE):
        raise ValueError('Choose a file in your local Desktop, Documents, Downloads, Pictures, Music or Videos.')
    if any(fs.blocked(n) or n.startswith('~') or ':' in n or n.endswith((' ','.'))
           for n in path.relative_to(Path.home()).parts):
        raise ValueError(f'Protected path · {path}')
    if volumes.online().get(uid)!=Path(path.anchor) or volumes.key(path)[0]!=uid:
        raise ValueError('Drive offline or replaced. Scan again.')
    parent_id=fs.folder_id(path.parent)
    sig=fs.stamp(path)
    if not sig[1] or not parent_id[1]:
        raise ValueError('Stable file identity unavailable.')
    reason=dependency_guard.file_reason(path)
    if reason: raise ValueError(f'{reason} · cannot remove an application or project resource.')
    return Choice(path,uid,sig,parent_id)


def prepare(folder,uid,rows,fs):
    if not rows: raise ValueError('Select at least one file.')
    choices=[]
    for row in rows:
        name=row['name']
        if (row['kind']!='File' or row['issue'] or Path(name).name!=name or
                not name or name in ('.','..') or ':' in name):
            raise ValueError('Only individual regular files can be removed.')
        item=validate(folder/name,uid,fs)
        if item.signature[2:]!=(row['size'],row['modified']):
            raise ValueError(f'{name} changed since indexing. Scan again.')
        choices.append(item)
    if len(set(choices))!=len(choices): raise ValueError('Repeated file selection.')
    fs.check_project(folder)
    return tuple(choices)


def verify(item,fs):
    if validate(item.path,item.uid,fs)!=item:
        raise ValueError(f'{item.path} changed since review. Scan again.')


def move(directory,choices,fs,progress,*,guard=None,review_days=30,keepers=None):
    if not choices: raise ValueError('Empty selection')
    folder=choices[0].path.parent
    holding=Path.home()/BIN
    with transfer_recovery.exclusive(directory):
        hashes=[]
        for i,item in enumerate(choices,1):
            progress(f'Checking file {i} of {len(choices)} · {item.path.name}')
            if guard is None and item.path.parent!=folder: raise ValueError('Review one folder at a time.')
            verify(item,fs)
            hashes.append(fs.digest(item.path).hex())
            if guard: guard(item,hashes[-1])
            verify(item,fs)
        fs.check_project(folder)
        for item in choices: verify(item,fs)
        fs.ensure(holding,True)
        identity=fs.folder_id(holding)
        if volumes.key(holding)[0]!=choices[0].uid: raise ValueError('Bin must be on the same volume.')
        kind='manual-bin'
        if guard:
            from datetime import date,timedelta
            if review_days not in (7,30,90): raise ValueError('Invalid review interval.')
            kind+='-duplicates-review-'+(date.today()+timedelta(days=review_days)).isoformat()
        import cleanup_activity
        with receipts.Receipt(directory,kind) as journal:
            cleanup_activity.begin(journal,holding,keepers)
            for i,(item,sha) in enumerate(zip(choices,hashes),1):
                progress(f'Moving file {i} of {len(choices)} to bin · {item.path.name}')
                target=holding/uuid.uuid4().hex
                key=journal.plan('bin',target,item.path,item.signature,sha)
                try:
                    fs.check_project(item.path.parent)
                    if guard: guard(item,sha)
                    if fs.folder_id(holding)!=identity: raise ValueError('Bin folder changed.')
                    verify(item,fs)
                    fs.rename_new(item.path,target)
                except (ValueError,OSError) as ex:
                    journal.finish(key,item.signature,state='skipped',detail=str(ex))
                    raise
                if fs.stamp(target)!=item.signature or fs.digest(target).hex()!=sha or fs.stamp(target)!=item.signature:
                    raise ValueError('Bin verification failed. Inspect the receipt in Recovery.')
                journal.finish(key,item.signature,detail='In Library Sorter bin')
            cleanup_activity.finish(journal,holding)
            return journal.batch


def review(app,folder,uid,rows):
    import tkinter as tk
    from tkinter import ttk,messagebox
    from duplicates import size_text
    if app.busy: return
    box=tk.Toplevel(app.w)
    box.title('Manual cleanup')
    box.transient(app.w)
    box.geometry('760x480')
    box.grab_set()
    ttk.Label(box,text=str(folder),wraplength=700).pack(anchor='w',padx=14,pady=8)
    ttk.Label(box,text='Select files on this page with Ctrl or Shift. Folders stay in place.').pack(anchor='w',padx=14)
    bottom=ttk.Frame(box)
    bottom.pack(side='bottom',fill='x',padx=14,pady=12)
    ttk.Label(box,text='The bin keeps the original bytes on this drive. Restore through Recovery → Undo selected.',
              wraplength=700).pack(side='bottom',anchor='w',padx=14)
    frame=ttk.Frame(box)
    frame.pack(fill='both',expand=True,padx=14,pady=10)
    table=ttk.Treeview(frame,columns=('file','size'),show='headings',selectmode='extended')
    table.heading('file',text='File name',anchor='w')
    table.heading('size',text='Size',anchor='e')
    table.column('file',width=530)
    table.column('size',width=120,stretch=False,anchor='e')
    app.scroll_grid(frame,table)
    for i,r in enumerate(rows):
        table.insert('','end',iid=str(i),values=(r['name'],size_text(r['size'])))
    summary=ttk.Label(bottom,text='No files selected')
    summary.pack(side='left')
    def selected(): return [rows[int(i)] for i in table.selection()]
    def update(*_):
        items=selected()
        summary.configure(text=f"{len(items)} selected · {size_text(sum(r['size'] for r in items))}")
        submit.configure(state='normal' if items else 'disabled')
    def confirm():
        try: choices=prepare(folder,uid,selected(),app.fs)
        except (ValueError,OSError) as ex:
            return messagebox.showwarning('Cannot remove selection',str(ex),parent=box)
        total=size_text(sum(item.signature[2] for item in choices))
        if not messagebox.askyesno('Move to Library Sorter bin?',
                f'{len(choices)} selected files · {total}\n{folder}\n\nThe files will leave this folder. '
                'This clears the current sort preview and does not free disk space. Restore via Recovery.',
                default='no',parent=box): return
        box.destroy()
        app.start_bin(choices)
    submit=ttk.Button(bottom,text='Move to bin…',state='disabled',command=confirm)
    submit.pack(side='right')
    ttk.Button(bottom,text='Cancel',command=box.destroy).pack(side='right',padx=8)
    table.bind('<<TreeviewSelect>>',update)
    box.bind('<Escape>',lambda _:box.destroy())


def in_bin(directory,uid,folder,rows):
    """Mark saved entries whose original path was moved by a cleanup receipt."""
    from contextlib import closing
    import json
    if not (directory/'history.sqlite3').exists(): return set()
    names=set()
    with closing(receipts.connect(directory)) as db:
        for item in rows:
            if item['kind']!='File': continue
            rel=str(Path(folder)/item['name'])
            saved=db.execute("""SELECT signature FROM locations JOIN entries ON entry=entries.id
                WHERE src_vol=? AND src_rel=? AND kind='bin' AND state='done'""",(uid,rel))
            if any(json.loads(r[0])[2:]==[item['size'],item['modified']] for r in saved):
                names.add(item['name'])
    return names
