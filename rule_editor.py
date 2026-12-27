"""Draft preset editing and read-only simulation."""
from dataclasses import replace
import queue
import threading
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog

import duplicates
import filing_rules as rules


def window(parent,title):
    box=tk.Toplevel(parent)
    box.title(title)
    box.transient(parent.winfo_toplevel())
    box.grab_set()
    def close(*_):
        box.destroy()
        if isinstance(parent,tk.Toplevel): parent.grab_set()
    box.protocol('WM_DELETE_WINDOW',close)
    box.bind('<Escape>',close)
    return box,close


def band(box):
    f=ttk.Frame(box)
    f.pack(fill='x',padx=14,pady=6)
    return f


def button(f,title,command,right=False):
    ttk.Button(f,text=title,command=command).pack(side='right' if right else 'left',padx=3)


def grid(box,columns,height):
    area=ttk.Frame(box)
    area.pack(fill='both',expand=True,padx=14,pady=6)
    tree=ttk.Treeview(area,columns=[n for n,_ in columns],show='headings',selectmode='browse',height=height)
    for name,width in columns:
        tree.heading(name,text=name,anchor='w')
        tree.column(name,width=width,anchor='w',minwidth=width)
    for axis in ('x','y'):
        bar=ttk.Scrollbar(area,orient='horizontal' if axis=='x' else 'vertical',command=getattr(tree,axis+'view'))
        tree.configure(**{axis+'scrollcommand':bar.set})
        bar.grid(row=int(axis=='x'),column=int(axis=='y'),sticky='ew' if axis=='x' else 'ns')
    area.columnconfigure(0,weight=1)
    area.rowconfigure(0,weight=1)
    tree.grid(row=0,column=0,sticky='nsew')
    tree.area=area
    return tree


class Editor:
    def __init__(self,parent,directory,paths,fs,changed,host=None,reset=None):
        self.directory,self.paths,self.fs,self.changed=directory,list(paths),fs,changed
        self.draft=rules.load(directory)
        self.embedded=host is not None
        self.initial=(self.draft.active,repr(self.draft.sets))
        if self.embedded:
            self.box,self.close=host,reset
        else:
            self.box,self.close=window(parent,'Organization rules')
            self.box.geometry(f'{min(990,parent.winfo_screenwidth()-60)}x{min(560,parent.winfo_screenheight()-90)}')
        f=band(self.box)
        ttk.Label(f,text='Preset  ').pack(side='left')
        self.preset=ttk.Combobox(f,state='readonly',width=26)
        self.preset.pack(side='left')
        self.preset.bind('<<ComboboxSelected>>',self.switch)
        button(f,'New preset',lambda:self.create(False))
        button(f,'Duplicate',lambda:self.create(True))
        button(f,'Remove preset',self.remove)
        ttk.Label(band(self.box),text='First enabled match wins. Built-in suggestions handle other files. No rule checks files for transfer.').pack(side='left')
        self.tree=grid(self.box,[('Order',55),('On',45),('Rule',160),('Conditions',265),('Action',125),('Library folder',245)],6 if self.embedded else 9)
        self.tree.bind('<Double-1>',lambda _:self.edit())
        self.empty=ttk.Label(self.box,wraplength=710)
        self.controls=f=band(self.box)
        button(f,'Add rule',lambda:self.edit(True))
        button(f,'Edit',self.edit)
        for action in ['Up','Down','Toggle','Remove rule']:
            button(f,action,lambda a=action:self.modify(a))
        f=band(self.box)
        button(f,'Simulate on sources…',self.simulate)
        button(f,'Save & activate',self.save,True)
        button(f,'Cancel',self.close,True)
        ttk.Label(band(self.box),text='Saving applies the selected preset to the next preview and clears current transfer checks.').pack(side='left')
        self.draw()

    def dirty(self):
        return self.initial!=(self.draft.active,repr(self.draft.sets))

    def switch(self,_):
        self.draft.active=self.preset.get()
        self.draw()

    def draw(self,select=0):
        self.preset.configure(values=list(self.draft.sets))
        self.preset.set(self.draft.active)
        if self.draft.rules:
            self.empty.pack_forget()
            self.tree.area.pack(before=self.controls,fill='both',expand=True,padx=14,pady=6)
        else:
            self.tree.area.pack_forget()
            self.empty.configure(text='Built-in suggestions are active in this preset. Choose Add rule to name a custom preset and create your first rule.'
                                 if self.draft.active==rules.BUILTIN else
                                 'This preset has no custom rules. Add a rule, then simulate it on your sources before saving.')
            self.empty.pack(before=self.controls,anchor='w',padx=14,pady=15)
        self.tree.delete(*self.tree.get_children())
        for i,r in enumerate(self.draft.rules):
            conditions=' · '.join(t for t in [r.pattern,r.extensions,r.parent,
                f'{r.minimum or "0"}–{r.maximum or "∞"} MiB' if r.minimum or r.maximum else '',
                f'{r.after or "…"} to {r.before or "…"}' if r.after or r.before else ''] if t)
            self.tree.insert('','end',iid=str(i),values=(i+1,'Yes' if r.enabled else 'No',r.name,conditions,r.action,r.destination))
        if self.draft.rules:
            item=str(min(select,len(self.draft.rules)-1))
            self.tree.selection_set(item)
            self.tree.see(item)

    def create(self,copy):
        name=simpledialog.askstring('Preset','Name this local preset',parent=self.box.winfo_toplevel())
        if not self.embedded: self.box.grab_set()
        if name is None: return False
        try: self.draft.create(name,copy)
        except ValueError as ex:
            messagebox.showwarning('Preset',str(ex),parent=self.box)
            return False
        self.draw()
        return True

    def remove(self):
        if self.draft.active==rules.BUILTIN: return
        if messagebox.askyesno('Remove preset?',self.draft.active+' and its rules will be removed when you save.',parent=self.box,default='no'):
            del self.draft.sets[self.draft.active]
            self.draft.active=rules.BUILTIN
            self.draw()

    def modify(self,action):
        if not self.tree.selection(): return
        i=int(self.tree.selection()[0])
        items=self.draft.rules
        if action=='Toggle': items[i]=replace(items[i],enabled=not items[i].enabled)
        elif action=='Remove rule': items.pop(i)
        else:
            j=i+(1 if action=='Down' else -1)
            if not 0<=j<len(items): return
            items[i],items[j]=items[j],items[i]
            i=j
        self.draw(i)

    def edit(self,new=False):
        if not new and not self.tree.selection(): return
        if self.draft.active==rules.BUILTIN and not self.create(False): return
        items=self.draft.rules
        i=len(items) if new else int(self.tree.selection()[0])
        box,close=window(self.box,'Add rule' if new else 'Edit rule')
        ttk.Label(band(box),text='Every filled condition must match. Leave other fields blank.').pack(side='left')
        fields={}
        form=band(box)
        for n,(k,label) in enumerate([('name','Rule name'),('pattern','Filename pattern  ·  *invoice*.pdf'),
                ('extensions','Extensions  ·  jpg, cr3'),('parent','Parent path contains'),
                ('minimum','Minimum size in MiB'),('maximum','Maximum size in MiB'),
                ('after','Modified from  ·  YYYY-MM-DD'),('before','Through  ·  YYYY-MM-DD'),
                ('action','Action'),('destination','Library folder')]):
            ttk.Label(form,text=label).grid(row=n,column=0,sticky='w',pady=4,padx=4)
            choices={'action':rules.ACTIONS,'destination':self.fs.DIRS}.get(k)
            field=ttk.Combobox(form,values=choices,width=56,state='readonly') if choices else ttk.Entry(form,width=58)
            field.grid(row=n,column=1,sticky='ew',pady=3)
            fields[k]=field
            if not new:
                if choices: field.set(getattr(items[i],k))
                else: field.insert(0,getattr(items[i],k))
        if new: fields['action'].current(0)
        def action(*_):
            fields['destination'].configure(state='readonly' if fields['action'].get()==rules.ACTIONS[0] else 'disabled')
        fields['action'].bind('<<ComboboxSelected>>',action)
        action()
        fields['name'].focus_set()
        def accept():
            values={k:w.get().strip() for k,w in fields.items()}
            if values['action']!=rules.ACTIONS[0]: values['destination']=''
            try:
                r=rules.Rule(**values,enabled=True if new else items[i].enabled)
                if any(j!=i and rules.norm(old.name)==rules.norm(r.name) for j,old in enumerate(items)):
                    raise ValueError('Use a unique rule name in this preset.')
            except (ValueError,OverflowError,OSError) as ex:
                return messagebox.showwarning('Check conditions',str(ex),parent=box)
            if new: items.append(r)
            else: items[i]=r
            close()
            self.draw(i)
        f=band(box)
        button(f,'Use in draft',accept,True)
        button(f,'Cancel',close,True)

    def save(self):
        try: self.draft.save(self.directory,self.fs.DIRS)
        except (ValueError,OSError) as ex:
            return messagebox.showwarning('Could not save',str(ex),parent=self.box)
        if not self.embedded: self.close()
        self.changed(self.draft.active)

    def simulate(self):
        if not self.paths: return messagebox.showinfo('Sources','Add a source folder first.',parent=self.box)
        box,close=window(self.box,'Simulation  /  '+self.draft.active)
        box.geometry(f'{min(1050,box.winfo_screenwidth()-50)}x{min(610,box.winfo_screenheight()-80)}')
        message=tk.StringVar(value='Scanning eligible files without applying changes…')
        ttk.Label(band(box),textvariable=message,wraplength=850).pack(side='left')
        nav=band(box)
        mode=ttk.Combobox(nav,values=['All','Changed','Overlaps','Excluded','Review','Scan notes'],state='readonly',width=15)
        mode.current(0)
        mode.pack(side='left')
        page=tk.StringVar()
        events=queue.Queue()
        stop=threading.Event()
        draft=list(self.draft.rules)
        rows=[]
        notes=[]
        current=0
        tree=grid(box,[('File',190),('Built-in',220),('Proposed',230),('Reason',190),('Matching rules',210)],10)
        detail=tk.StringVar(value='Full eligible scan, including filed originals. No database suggestions or transfer checks are changed.')
        ttk.Label(band(box),textvariable=detail,wraplength=850).pack(side='left')
        def show(start=0):
            nonlocal current
            selected=mode.get()
            if selected=='Scan notes': data=[(n,'','','','') for n in notes]
            else:
                data=[(str(p),old or 'Review','Excluded' if dest is None else dest or 'Review',why,', '.join(names))
                      for p,old,dest,why,names in rows if selected=='All' or
                      (selected=='Changed' and old!=dest) or (selected=='Overlaps' and len(names)>1)
                      or (selected=='Excluded' and dest is None) or (selected=='Review' and dest=='')]
            if start<0 or (start and start>=len(data)): return
            current=start
            tree.delete(*tree.get_children())
            for line in data[start:start+200]: tree.insert('','end',values=line)
            page.set(f'{start//200+1} / {max(1,(len(data)+199)//200)}  ·  {len(data):,} entries')
        def select(*_):
            if tree.selection(): detail.set('  ·  '.join(str(v) for v in tree.item(tree.selection()[0],'values') if v))
        tree.bind('<<TreeviewSelect>>',select)
        mode.bind('<<ComboboxSelected>>',lambda _:show())
        button(nav,'Previous',lambda:show(current-200))
        button(nav,'Next',lambda:show(current+200))
        ttk.Label(nav,textvariable=page).pack(side='left')
        def cancel(*_):
            stop.set()
            close()
        button(nav,'Close',cancel,True)
        box.protocol('WM_DELETE_WINDOW',cancel)
        box.bind('<Escape>',cancel)
        def worker():
            try: events.put(rules.simulate(self.directory,self.paths,draft,self.fs,lambda _:None,stop))
            except duplicates.Cancelled: pass
            except Exception as ex: events.put(str(ex))
        def poll():
            if events.empty(): return box.after(100,poll)
            result=events.get()
            if isinstance(result,str): return message.set(result)
            rows.extend(result[0])
            notes.extend(result[1])
            message.set(f'{len(rows):,} eligible · {sum(a!=b for _,a,b,_,_ in rows):,} changed · '
                        f'{sum(len(n)>1 for *_,n in rows):,} overlaps · {len(notes):,} scan notes')
            show()
        threading.Thread(target=worker).start()
        box.after(100,poll)
