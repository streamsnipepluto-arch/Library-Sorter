"""Volume-relative scan preferences and temporary transfer selections."""
from contextlib import closing
from pathlib import Path
import tkinter as tk
from tkinter import ttk

import receipts
import volumes


class Scope:
    def __init__(self, rules=()):
        self.rules = {(uid,Path(rel)):bool(value) for uid,rel,value in rules}

    def included(self, uid, path):
        for p in (path,*path.parents):
            if (uid,p) in self.rules:
                return self.rules[uid,p]
        return True

    def state(self, uid, path):
        if any(v==uid and child!=path and child.is_relative_to(path)
               for v,child in self.rules):
            return 'partial'
        return 'on' if self.included(uid,path) else 'off'

    def set(self, uid, path, checked):
        # A branch toggle overrides all its children, including unopened ones.
        self.rules = {(v,p):flag for (v,p),flag in self.rules.items()
                      if v!=uid or not p.is_relative_to(path)}
        if self.included(uid,path)!=checked:
            self.rules[uid,path] = checked

    @classmethod
    def load(cls,directory):
        with closing(receipts.connect(directory)) as db:
            return cls(db.execute('SELECT uid,rel,enabled FROM scan_rules'))

    def save(self,directory):
        with closing(receipts.connect(directory)) as db, db:
            db.execute('DELETE FROM scan_rules')
            db.executemany('INSERT INTO scan_rules VALUES(?,?,?)',
                           [(uid,str(path),int(flag)) for (uid,path),flag in self.rules.items()])


class Batch:
    def __init__(self, rows):
        self.files = {r.src:r for r in rows if r.status=='Ready'}
        self.chosen = {p for p,r in self.files.items() if r.checked}
        self.groups = {}
        for path in self.files:
            for folder in path.parents:
                self.groups.setdefault(folder,set()).add(path)

    def members(self,path):
        peer=getattr(self.files.get(path),'partner',None)
        if peer in self.files: return {path,peer}
        return self.groups.get(path,{path})

    def state(self,path):
        members=self.members(path)
        if self.chosen.isdisjoint(members): return 'off'
        return 'on' if members<=self.chosen else 'partial'

    def toggle(self,path):
        if self.state(path)=='on': self.chosen.difference_update(self.members(path))
        else: self.chosen.update(self.members(path))

    def apply(self):
        for path,row in self.files.items(): row.checked=path in self.chosen


class Picker:
    def __init__(self,parent,title,intro,apply_label,apply):
        box=self.box=tk.Toplevel(parent)
        box.title(title)
        box.transient(parent)
        box.geometry(f'{min(850,parent.winfo_screenwidth()-60)}x{min(590,parent.winfo_screenheight()-80)}')
        ttk.Label(box,text=intro,wraplength=740,justify='left').pack(anchor='w',padx=16,pady=12)
        frame=ttk.Frame(box)
        frame.pack(fill='both',expand=True,padx=16)
        tree=self.tree=ttk.Treeview(frame,columns=('use','info'),selectmode='browse')
        tree.heading('#0',text='Folder / file',anchor='w')
        tree.column('#0',width=380,minwidth=190)
        tree.column('use',width=80,stretch=False,anchor='center')
        tree.heading('use',text='Include')
        tree.column('info',width=295,minwidth=140)
        tree.heading('info',text='Details',anchor='w')
        for axis in ('x','y'):
            bar=ttk.Scrollbar(frame,orient='horizontal' if axis=='x' else 'vertical',
                              command=getattr(tree,axis+'view'))
            tree.configure(**{axis+'scrollcommand':bar.set})
            bar.grid(row=int(axis=='x'),column=int(axis=='y'),sticky='ew' if axis=='x' else 'ns')
        tree.grid(row=0,column=0,sticky='nsew')
        frame.columnconfigure(0,weight=1)
        frame.rowconfigure(0,weight=1)
        tree.tag_configure('partial',foreground='#ffbf79')
        tree.tag_configure('off',foreground='#a0b1c7')
        self.keys={}
        tree.bind('<Button-1>',self.click)
        tree.bind('<space>',self.space)
        bar=ttk.Frame(box)
        bar.pack(fill='x',padx=16,pady=12)
        self.note=tk.StringVar()
        ttk.Button(bar,text=apply_label,command=apply).pack(side='right')
        ttk.Button(bar,text='Cancel',command=box.destroy).pack(side='right',padx=8)
        ttk.Label(bar,textvariable=self.note,wraplength=490).pack(side='left')
        box.bind('<Escape>',lambda _:box.destroy())
        tree.focus_set()
        box.grab_set()

    def click(self,event):
        if self.tree.identify_column(event.x)=='#1':
            item=self.tree.identify_row(event.y)
            if item in self.keys:
                self.tree.focus(item)
                self.tree.selection_set(item)
                self.toggle(self.keys[item])
                return 'break'

    def space(self,event):
        item=self.tree.focus()
        if item in self.keys: self.toggle(self.keys[item])
        return 'break'

    def draw(self,item,state,detail):
        mark={'on':'[x]','partial':'[-]','off':'[ ]'}[state]
        self.tree.item(item,values=(mark,detail),tags=(state,))


class FolderPicker(Picker):
    def __init__(self,parent,paths,directory,children,changed):
        self.scope=Scope.load(directory)
        self.directory=directory
        self.changed=changed
        self.children=children
        self.mounts=volumes.online()
        self.unopened=set()
        super().__init__(parent,'Weekly scan folders',
            'Expand a folder with the arrow. Click Include or press Space. A dash means some subfolders differ. New folders inherit their parent. Saving clears the current preview.',
            'Save folders',self.accept)
        for uid,rel in paths:
            root=self.mounts.get(uid)
            label=str(root/rel) if root else f'Offline [{uid[-8:]}]   {rel}'
            self.add('',uid,Path(rel),label)
        self.tree.bind('<<TreeviewOpen>>',self.expand)
        self.refresh()

    def add(self,parent,uid,rel,label):
        item=self.tree.insert(parent,'end',text=label)
        self.keys[item]=(uid,rel)
        if uid in self.mounts:
            self.tree.insert(item,'end',text='Loading…')
            self.unopened.add(item)

    def expand(self,event):
        item=self.tree.focus()
        if item not in self.unopened: return
        self.unopened.remove(item)
        self.tree.delete(*self.tree.get_children(item))
        uid,rel=self.keys[item]
        try:
            path=volumes.resolve(uid,rel,self.mounts)
            if volumes.key(path)[0]!=uid: raise ValueError('Drive changed. Reopen folder selection.')
            for p in self.children(path):
                self.add(item,uid,rel/p.name,p.name)
        except (OSError,ValueError) as ex:
            self.tree.insert(item,'end',text=str(ex),tags=('off',))
        self.refresh()

    def toggle(self,key):
        self.scope.set(*key,self.scope.state(*key)!='on')
        self.refresh()

    def refresh(self):
        for item,key in self.keys.items():
            state=self.scope.state(*key)
            detail={'on':'Include subtree','off':'Skip subtree','partial':'Mixed'}[state]
            if state=='partial':
                detail+=' · direct files '+('included' if self.scope.included(*key) else 'excluded')
            self.draw(item,state,detail)
        self.note.set('Selections apply across overlapping sources on the same volume.')

    def accept(self):
        self.scope.save(self.directory)
        self.box.destroy()
        self.changed()


class TransferPicker(Picker):
    def __init__(self,parent,batch,changed):
        self.batch=batch
        self.changed=changed
        super().__init__(parent,'Choose files for this transfer',
            'All Ready files appear here, regardless of filters. Click Include or press Space to check a branch or file. Review items need a destination first. Applying checks does not transfer files.',
            'Apply checks',self.accept)
        nodes={}
        for path in batch.files:
            parent_id=''
            for folder in reversed(path.parents):
                if folder not in nodes:
                    parent_id=self.tree.insert(parent_id,'end',text=folder.name or folder.anchor,
                                               open=len(batch.groups[folder])==len(batch.files))
                    nodes[folder]=parent_id
                    self.keys[parent_id]=folder
                else: parent_id=nodes[folder]
            item=self.tree.insert(parent_id,'end',text=path.name)
            self.keys[item]=path
        self.refresh()

    def toggle(self,path):
        self.batch.toggle(path)
        self.refresh()

    def refresh(self):
        b=self.batch
        for item,path in self.keys.items():
            detail=str(b.files[path].dst.parent) if path in b.files else f'{len(b.groups[path]):,} ready files'
            self.draw(item,b.state(path),detail)
        size=sum(b.files[p].sig[2] for p in b.chosen)
        self.note.set(f'{len(b.chosen):,} of {len(b.files):,} checked   /   {size/1048576:,.2f} MiB')

    def accept(self):
        self.batch.apply()
        self.box.destroy()
        self.changed()
