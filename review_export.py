"""Small local text report. Only fixed storage categories may leave SQLite."""
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import PureWindowsPath
import json
from berserk_brand import TITLE
import os
import re
import sqlite3
import tempfile
import tkinter as tk
from tkinter import ttk,messagebox

import universal_index

ROOTS=('Users','Program Files','Program Files (x86)','ProgramData','Windows','Windows.old',
       'Library','$Recycle.Bin','Recovery','System Volume Information','WindowsApps','XboxGames')
PROFILE=('Desktop','Documents','Downloads','Music','Pictures','Videos','AppData','OneDrive',
         '.LibrarySorter-Bin')
WARNINGS={'Some app records unavailable','User registry partly unavailable',
          'Machine registry partly unavailable','Packaged apps unavailable'}


def clean(value):
    value=' '.join(str(value).split())
    if re.search(r'[A-Za-z]:[\\/]|\\\\|/Users/|/home/|\S+@\S+|\bS-1-5-\d+',value,re.I):
        return '[redacted]'
    user=os.environ.get('USERNAME','')
    if user: value=re.sub(r'(?<!\w)'+re.escape(user)+r'(?!\w)','[user]',value,flags=re.I)
    return value[:200]


def storage(directory):
    cache=directory/universal_index.CACHE
    if not cache.is_file(): return 'No Whole PC scan saved.'
    output=[]
    try:
        with closing(sqlite3.connect(cache.resolve().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
            db.row_factory=sqlite3.Row
            db.execute('BEGIN')
            for drive in db.execute('SELECT * FROM drives ORDER BY mount,uid'):
                uid=drive['uid']
                def children(parent):
                    return db.execute('SELECT name,kind,size FROM items WHERE uid=? AND parent=?',
                                      (uid,str(parent)))
                areas=Counter()
                personal=Counter()
                for item in children('.'):
                    name=item['name']
                    label=next((x for x in ROOTS if x.casefold()==name.casefold()),'Other root entries')
                    if item['kind']!='Directory': label='Other root entries'
                    areas[label]+=item['size']
                    if label!='Users': continue
                    for profile in children(name):
                        if profile['kind']!='Directory': continue
                        folder=PureWindowsPath(name)/profile['name']
                        for sub in children(folder):
                            if sub['kind']!='Directory': continue
                            key=next((x for x in PROFILE if x.casefold()==sub['name'].casefold()),None)
                            if key: personal[key]+=sub['size']
                            if key=='AppData':
                                for local in children(folder/sub['name']):
                                    if local['name'].casefold()!='local' or local['kind']!='Directory': continue
                                    for entry in children(folder/sub['name']/local['name']):
                                        if entry['name'].casefold()=='temp' and entry['kind']=='Directory':
                                            personal['Local Temp (within AppData)']+=entry['size']
                mount=drive['mount']
                output.append(dict(drive=mount[:2] if re.fullmatch(r'[A-Za-z]:[\\/]?',mount) else 'Local drive',
                    saved=datetime.fromtimestamp(drive['measured']).isoformat(timespec='seconds'),
                    files=drive['files'],folders=drive['folders'],logical_bytes=drive['size'],
                    scan_notes=drive['issues'],root_bytes=dict(areas.most_common()),
                    within_Users_bytes_all_profiles=dict(personal.most_common())))
    except (sqlite3.Error,OSError,ValueError,TypeError,OverflowError):
        return 'Saved storage index unavailable. App scan only.'
    return output or 'No Whole PC scan saved.'


def report(view,visible_only=False,include_storage=True):
    import app_cleanup as ac
    apps=view.visible if visible_only else view.apps
    details=[]
    for app in apps:
        details.append(dict(name=clean(app.name),publisher=clean(app.publisher),version=clean(app.version),
            estimated_bytes=app.size or None,source='Package' if app.family else 'Desktop',
            keep=ac.identity(app) in view.kept,protected=bool(app.protected or ac.PROTECTED.search(app.name)),
            review_reason=app.reason or None))
    data=dict(report=TITLE+' · Cleanup review',exported=datetime.now().isoformat(timespec='seconds'),
        app_scope='Filtered rows' if visible_only else 'All scanned apps',app_count=len(details),
        scan_warnings=[n if n in WARNINGS else 'App scan incomplete' for n in view.notes],
        interpretation='Suggestions need review. Usage is unknown. Null sizes are unknown. App estimates overlap storage totals. Saved drive data may be stale. Nested sizes overlap parents. No sizes guarantee reclaimable space.',
        apps=details)
    if include_storage: data['saved_storage']=storage(view.directory)
    return json.dumps(data,ensure_ascii=False,indent=2)


def save(directory,text,deep=False,duplicate=False):
    exports=directory/'Share'
    exports.mkdir(exist_ok=True)
    prefix=('Duplicate-review-' if duplicate else 'Deep-storage-' if deep else 'Cleanup-review-')+datetime.now().strftime('%Y%m%d-%H%M%S-')
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=exports,prefix=prefix,
                                     suffix='.txt',delete=False) as out:
        out.write(text)
        return out.name


def preview(view,deep_text=None,duplicate_text=None):
    w=tk.Toplevel(view.w)
    duplicate=duplicate_text is not None
    if duplicate: deep_text=duplicate_text
    deep=deep_text is not None
    w.title('Export duplicate review' if duplicate else 'Export deep storage report' if deep else 'Export cleanup report')
    w.transient(view.w)
    w.geometry(f'{min(840,w.winfo_screenwidth()-50)}x{min(620,w.winfo_screenheight()-90)}')
    w.grab_set()
    def close():
        w.destroy()
        view.w.grab_set()
    w.protocol('WM_DELETE_WINDOW',close)
    intro=('All ranked views for the selected drive scope. IDs replace names and paths. The separate duplicate summary covers all scanned sources. ' if deep else
           'Review and edit before sharing. Installed software can reveal personal information. ')
    if duplicate: intro='Top 100 file and folder groups per type. Names, paths, drive identities and hashes are omitted. '
    ttk.Label(w,text=intro+
              'Only the text below will be saved. Nothing is uploaded.',wraplength=690).pack(anchor='w',padx=14,pady=10)
    options=ttk.Frame(w)
    options.pack(fill='x',padx=14)
    filtered=tk.BooleanVar(value=False)
    include=tk.BooleanVar(value=True)
    bottom=ttk.Frame(w)
    bottom.pack(side='bottom',fill='x',padx=14,pady=10)
    area=ttk.Frame(w)
    area.pack(fill='both',expand=True,padx=14,pady=6)
    scroll=ttk.Scrollbar(area)
    scroll.pack(side='right',fill='y')
    text=tk.Text(area,wrap='word',yscrollcommand=scroll.set,font=('Consolas',-13))
    text.pack(fill='both',expand=True)
    scroll.configure(command=text.yview)
    def fill():
        text.delete('1.0','end')
        text.insert('1.0',deep_text if deep else report(view,filtered.get(),include.get()))
        text.yview_moveto(0)
    for title,var in [('Only apps currently shown',filtered),('Include saved drive summaries',include)]:
        ttk.Checkbutton(options,text=title,variable=var,command=fill).pack(side='left',padx=(0,8))
    ttk.Label(options,text='Changing options resets edits.').pack(side='left')
    if deep: options.pack_forget()
    def write():
        try: path=save(view.directory,text.get('1.0','end-1c'),deep,duplicate)
        except OSError as ex: return messagebox.showerror('Could not save',str(ex),parent=w)
        close()
        if messagebox.askyesno('Saved locally',f'{path}\\n\\nOpen the Share folder? Attach only the report you reviewed.',parent=view.w):
            try: os.startfile(view.directory/'Share')
            except OSError as ex: messagebox.showerror('Cannot open folder',str(ex),parent=view.w)
    ttk.Button(bottom,text='Save report…',command=write).pack(side='right')
    ttk.Button(bottom,text='Cancel',command=close).pack(side='right',padx=8)
    fill()
