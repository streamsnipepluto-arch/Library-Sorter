"""Local Windows software review. Never execute registry uninstall strings."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from queue import Queue,Empty
from urllib.parse import quote
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk,messagebox

from duplicates import size_text

PACKAGES={
    'microsoft.microsoftsolitairecollection':'Microsoft Solitaire Collection',
    'microsoft.bingnews':'Microsoft News',
    'microsoft.bingweather':'MSN Weather',
    'microsoft.windowsfeedbackhub':'Feedback Hub',
    'microsoft.getstarted':'Tips',
    'microsoft.549981c3f5f10':'Cortana',
    'king.com.candycrushsaga':'Candy Crush Saga',
    'king.com.candycrushsodasaga':'Candy Crush Soda Saga',
    'disney.37853fc22b2ce':'Disney+',
    'clipchamp.clipchamp':'Microsoft Clipchamp',
}
PROMOS={'hp jumpstarts','hp jumpstarts launch','hp jumpstarts bridge',
        'dell digital delivery','acer collection s','asus giftbox','wildtangent games'}
PROTECTED=re.compile(r'driver|firmware|chipset|runtime|framework|redistributable|visual c\+\+|'
    r'webview|\.net|defender|antivirus|anti-virus|security|endpoint|firewall|mcafee|norton|'
    r'vpn|backup|encryption|bitlocker|onedrive|icloud|dropbox|windows update|hotfix|'
    r'codec|plugin|plug-in|audio|graphics|nvidia|realtek|intel\b|\bamd\b|\bsdk\b|'
    r'python|blender|adobe|autodesk|davinci|solidworks|\bobs\b|anti.?cheat',re.I)


@dataclass(frozen=True)
class App:
    key:str
    name:str
    publisher:str=''
    version:str=''
    size:int=0
    family:str=''
    protected:bool=False

    @property
    def reason(self):
        name=self.name.casefold()
        if self.protected or PROTECTED.search(name): return ''
        if self.family:
            return 'Optional packaged app. Keep it if you use it.' if self.key[4:].casefold() in PACKAGES else ''
        if name in PROMOS: return 'Vendor extras. Check whether you need bundled software or licenses.'
        if re.search(r'\b(trial|trialware|free trial|evaluation edition)\b',name):
            return 'Trial label in the app name. Check your license and saved work.'
        return ''


def desktop_app(key,fields):
    name=str(fields.get('DisplayName') or '').strip()
    if not name or fields.get('SystemComponent') or fields.get('ParentKeyName'): return
    size=fields.get('EstimatedSize')
    protected=bool(fields.get('NoRemove') or fields.get('ReleaseType'))
    return App(key,name,str(fields.get('Publisher') or ''),str(fields.get('DisplayVersion') or ''),
               size*1024 if type(size)==int and size>0 else 0,protected=protected)


def registry(reg,notes):
    path=r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    for hive,label in [(reg.HKEY_CURRENT_USER,'User'),(reg.HKEY_LOCAL_MACHINE,'Machine')]:
        for view in (reg.KEY_WOW64_64KEY,reg.KEY_WOW64_32KEY):
            try:
                with reg.OpenKey(hive,path,0,reg.KEY_READ|view) as root:
                    for i in range(reg.QueryInfoKey(root)[0]):
                        try:
                            key=reg.EnumKey(root,i)
                            with reg.OpenKey(root,key,0,reg.KEY_READ|view) as sub:
                                fields={}
                                for field in ('DisplayName','DisplayVersion','Publisher','EstimatedSize',
                                              'SystemComponent','NoRemove','ReleaseType','ParentKeyName'):
                                    try: fields[field]=reg.QueryValueEx(sub,field)[0]
                                    except FileNotFoundError: pass
                                app=desktop_app(f'{label}/{view}/{key}',fields)
                                if app: yield app
                        except OSError: notes.add('Some app records unavailable')
            except FileNotFoundError: pass
            except OSError: notes.add(f'{label} registry partly unavailable')


def packages():
    exe=Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    command="""$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$items=@(Get-AppxPackage -PackageTypeFilter Main | Select-Object Name,PackageFamilyName,PublisherId,Version,NonRemovable,IsFramework)
ConvertTo-Json -InputObject $items -Compress"""
    raw=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',command],
            capture_output=True,timeout=35,check=True,creationflags=subprocess.CREATE_NO_WINDOW).stdout
    for d in json.loads(raw.decode('utf-8-sig')):
        name=d['Name']
        family=d['PackageFamilyName']
        if not name or not family or d.get('IsFramework'): continue
        yield App('pkg/'+name,PACKAGES.get(name.casefold(),name),d.get('PublisherId') or '',
                  str(d.get('Version') or ''),family=family,protected=d.get('NonRemovable') is not False)


def scan():
    import winreg
    notes=set()
    items={}
    for app in registry(winreg,notes):
        items.setdefault((app.name.casefold(),app.publisher.casefold(),app.version),app)
    try:
        for app in packages(): items[app.family]=app
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        notes.add('Packaged apps unavailable')
    return sorted(items.values(),key=lambda a:(-a.size,a.name.casefold())),sorted(notes)


def identity(app):
    return json.dumps([app.family or app.key,app.name,app.publisher])


def store(directory):
    db=sqlite3.connect(directory/'app-review.sqlite3')
    db.execute('CREATE TABLE IF NOT EXISTS kept(id TEXT PRIMARY KEY)')
    db.execute('CREATE TABLE IF NOT EXISTS reviews(at INTEGER,id TEXT,version TEXT,action TEXT)')
    return db


def keep(directory,app,enabled):
    with closing(store(directory)) as db, db:
        db.execute('INSERT OR IGNORE INTO kept VALUES(?)' if enabled else 'DELETE FROM kept WHERE id=?',
                   (identity(app),))


def settings(app,directory):
    uri='ms-settings:appsfeatures'
    if app.family: uri+='-app?'+quote(app.family,safe='')
    os.startfile(uri)
    with closing(store(directory)) as db,db:
        db.execute('INSERT INTO reviews VALUES(?,?,?,?)',(int(time.time()),identity(app),app.version,'Requested Settings'))


def filtered(apps,kept,mode,query):
    for a in apps:
        saved=identity(a) in kept
        if mode=='Suggestions' and (saved or not a.reason): continue
        if mode=='Keep' and not saved: continue
        if query.strip().casefold() in (a.name+' '+a.publisher).casefold(): yield a


class Review:
    def __init__(self,app):
        self.directory=app.fs.logdir()
        self.apps=[]
        self.kept=set()
        w=self.w=tk.Toplevel(app.w)
        w.title('App cleanup')
        w.transient(app.w)
        w.geometry(f'{min(930,w.winfo_screenwidth()-50)}x{min(600,w.winfo_screenheight()-85)}')
        w.grab_set()
        def band():
            b=ttk.Frame(w)
            b.pack(fill='x',padx=14,pady=6)
            return b
        ttk.Label(band(),text='Review optional apps and trials. Windows handles removal. Uninstalls cannot be undone in Recovery.',
                  wraplength=790).pack(anchor='w')
        top=band()
        self.mode=ttk.Combobox(top,values=['Suggestions','All apps','Keep'],state='readonly',width=16)
        self.mode.current(0)
        self.mode.pack(side='left')
        self.mode.bind('<<ComboboxSelected>>',self.render)
        ttk.Label(top,text='Search').pack(side='left',padx=8)
        self.query=tk.StringVar()
        ttk.Entry(top,textvariable=self.query).pack(side='left',fill='x',expand=True)
        import review_export
        self.export=ttk.Button(top,text='Export report…',command=lambda:review_export.preview(self),state='disabled')
        self.export.pack(side='right')
        self.refresh=ttk.Button(top,text='Scan again',command=self.load)
        self.refresh.pack(side='left',padx=8)
        self.summary=ttk.Label(band(),wraplength=790)
        self.summary.pack(anchor='w')
        bottom=ttk.Frame(w)
        bottom.pack(side='bottom',fill='x',padx=14,pady=12)
        self.detail=ttk.Label(bottom,wraplength=780)
        self.detail.pack(anchor='w',pady=6)
        self.save=ttk.Button(bottom,text='Keep',command=self.toggle,state='disabled')
        self.save.pack(side='left')
        self.copy=ttk.Button(bottom,text='Copy name',command=self.copy_name,state='disabled')
        self.copy.pack(side='left',padx=(8,0))
        self.open=ttk.Button(bottom,text='Open Windows Settings…',command=self.open_settings,state='disabled')
        self.open.pack(side='left',padx=8)
        ttk.Button(bottom,text='Close',command=w.destroy).pack(side='right')
        area=ttk.Frame(w)
        area.pack(fill='both',expand=True,padx=14)
        self.table=ttk.Treeview(area,columns=('App','Publisher / ID','Version','Est. size','Review'),show='headings',selectmode='browse')
        for col,width in zip(self.table['columns'],(260,175,120,105,115)):
            self.table.heading(col,text=col,anchor='w')
            self.table.column(col,width=width,stretch=col in ('App','Publisher / ID'))
        app.scroll_grid(area,self.table)
        self.table.bind('<<TreeviewSelect>>',self.select)
        self.query.trace_add('write',self.render)
        self.notes=[]
        self.load()

    def load(self):
        self.export.configure(state='disabled')
        self.refresh.configure(state='disabled')
        self.apps=[]
        self.notes=['Reading installed software…']
        self.render()
        results=Queue()
        def run():
            try:
                apps,notes=scan()
                with closing(store(self.directory)) as db:
                    saved={r[0] for r in db.execute('SELECT id FROM kept')}
                results.put((apps,notes,saved))
            except Exception as ex: results.put(([],[f'Scan failed · {ex}'],set()))
        def poll():
            try: self.apps,self.notes,self.kept=results.get_nowait()
            except Empty:
                self.w.after(100,poll)
                return
            self.export.configure(state='normal')
            self.refresh.configure(state='normal')
            self.render()
        threading.Thread(target=run,daemon=True).start()
        self.w.after(100,poll)

    def render(self,*_):
        self.table.delete(*self.table.get_children())
        self.visible=list(filtered(self.apps,self.kept,self.mode.get(),self.query.get()))
        for i,a in enumerate(self.visible):
            state='Keep' if identity(a) in self.kept else 'Review' if a.reason else 'Unflagged'
            self.table.insert('','end',iid=str(i),values=(a.name,a.publisher,a.version,size_text(a.size) if a.size else '—',state))
        summary=f'{len(self.visible)} shown / {len(self.apps)} found'
        if self.apps and not self.visible: summary+=' · Try All apps or clear Search'
        self.summary.configure(text=' · '.join([summary,*self.notes]))
        self.select()

    def select(self,*_):
        selected=self.table.selection()
        a=self.current=self.visible[int(selected[0])] if selected else None
        saved=a and identity(a) in self.kept
        self.detail.configure(text=(a.name+' · '+(a.reason or 'No cleanup suggestion. Check dependencies before removing.')) if a else 'Select an app to inspect it.')
        self.copy.configure(state='normal' if a else 'disabled')
        self.save.configure(text='Remove from Keep' if saved else 'Keep',state='normal' if a else 'disabled')
        self.open.configure(state='normal' if a and not saved and not a.protected and not PROTECTED.search(a.name) else 'disabled')

    def copy_name(self):
        if self.current:
            self.w.clipboard_clear()
            self.w.clipboard_append(self.current.name)

    def toggle(self):
        a=self.current
        if not a: return
        key=identity(a)
        try: keep(self.directory,a,key not in self.kept)
        except sqlite3.Error as ex: return messagebox.showerror('Cannot save preference',str(ex),parent=self.w)
        self.kept.symmetric_difference_update({key})
        self.render()

    def open_settings(self):
        a=self.current
        if not a or a.protected or PROTECTED.search(a.name) or identity(a) in self.kept: return
        if not messagebox.askokcancel('Review in Windows',f'{a.name}\\n{a.publisher}\\n\\nCheck the name and publisher in Installed apps. '
                'If you choose Uninstall, local data may be lost. Library Sorter cannot undo it. Return here and scan again afterward.',
                parent=self.w,default='cancel'): return
        try: settings(a,self.directory)
        except (OSError,sqlite3.Error) as ex: messagebox.showerror('Settings or local log unavailable',str(ex),parent=self.w)
