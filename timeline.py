"""Opt-in event naming. Only the approved transfer reserves sequence numbers."""
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import re
import tkinter as tk
from tkinter import ttk, messagebox

import pipelines as pp
import receipts
import volumes

FORMATS=('Event_0001_Camera','Event_0001','Event_0001_Date_Time_Camera')


def group(row):
    return row.volume,row.event.name.casefold()


def eligible(row):
    return (row.event and row.checked and row.status=='Ready' and
            pp.shooting_day(row.media)!='Undated' and pp.valid_event(row))


def camera(row):
    parts=row.src.parent.relative_to(row.event).parts
    return (parts[0] if parts else '',row.media.camera)


def counter(row):
    uid,event=group(row)
    return f'timeline/{uid}/{event}'


def next_number(db,row):
    saved=db.execute('SELECT value FROM settings WHERE name=?',(counter(row),)).fetchone()
    return int(saved[0])+1 if saved else 1


def reserve(db,row):
    # Serialize concurrent approvals. Never recycle numbers after a crash or undo.
    with db:
        db.execute('BEGIN IMMEDIATE')
        if row.naming.number<next_number(db,row):
            raise ValueError('Sequence already used. Refresh the timeline.')
        db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',
                   (counter(row),str(row.naming.number)))


@dataclass(frozen=True)
class Clock:
    label: str
    seconds: int=0
    offset: str=''

    def corrected(self,media):
        if pp.shooting_day(media)=='Undated' or abs(self.seconds)>86400:
            raise ValueError('Use a reliable date and a correction within ±86400 seconds.')
        dt=datetime.fromisoformat(media.date)+timedelta(seconds=self.seconds)
        if self.offset:
            if not re.fullmatch(r'[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00)',self.offset):
                raise ValueError('Enter a UTC offset like -07:00 or leave it blank.')
            if dt.tzinfo is None:
                dt=dt.replace(tzinfo=datetime.fromisoformat('2000-01-01T00:00'+self.offset).tzinfo)
        return dt


@dataclass(frozen=True)
class Name:
    prefix: str
    number: int
    style: str
    clock: Clock

    def filename(self,row):
        dt=self.clock.corrected(row.media)
        if (self.style not in FORMATS or not 1<=self.number<=99999999 or
                any(not re.fullmatch(r'[\w-][\w -]{0,47}',v) or v.endswith(' ')
                    for v in (self.prefix,self.clock.label))):
            raise ValueError('Use 1–48 letters, digits, spaces, _ or - for names and a start from 1 to 99999999.')
        stem=f'{self.prefix}_{self.number:04d}'
        if self.style==FORMATS[2]:
            stem+=dt.strftime('_%Y%m%d_%H%M%S')
        if self.style!=FORMATS[1]:
            stem+='_'+self.clock.label
        return stem+row.src.suffix

    def capture(self,media):
        return replace(media,date=self.clock.corrected(media).isoformat(' '))


def preview(rows,clocks,prefix,start,style):
    if not rows or any(not eligible(r) or group(r)!=group(rows[0]) for r in rows):
        raise ValueError('Choose checked, dated files from one event on one drive.')
    times=[(clocks[camera(r)].corrected(r.media),r) for r in rows]
    if len({t.tzinfo is None for t,r in times})>1:
        raise ValueError('Set the UTC offset for every camera missing a zone before combining these files.')
    def order(pair):
        t,r=pair
        instant=t.astimezone(timezone.utc) if t.tzinfo else t
        return instant,str(r.src).casefold(),str(r.src)
    plan=[]
    for n,(dt,r) in enumerate(sorted(times,key=order),start):
        naming=Name(prefix,n,style,clocks[camera(r)])
        naming.filename(r)
        folder=pp.event_folder(r.src,r.event,naming.capture(r.media))
        plan.append((r,replace(r,naming=naming,folder=folder,
                               reason=f'{r.event.name} · {dt.isoformat(" ")} · #{n:04d}')))
    return plan


def stage(plan,all_rows,fs,db):
    # Validate the complete proposal before updating even one visible row.
    staged={id(old) for old,new in plan}
    targets={str(r.dst).casefold() for r in all_rows if id(r) not in staged and r.folder}
    minimum=next_number(db,plan[0][0])
    for old,new in plan:
        if not eligible(old) or not pp.valid_event(new) or new.naming.number<minimum:
            raise ValueError('Selection or sequence changed. Refresh the timeline.')
        minimum=new.naming.number+1
        if (volumes.key(new.src)[0]!=new.volume or volumes.key(new.dst)[0]!=new.volume
                or fs.existing_signature(new.src)!=new.sig):
            raise ValueError(f'Source changed. Scan again. {new.src}')
        target=str(new.dst).casefold()
        if target in targets:
            raise ValueError(f'Another file targets {new.dst}')
        targets.add(target)
        # Refuse occupied names, including identical copies, without hashing on the UI thread.
        path=new.link.path(new.src) if new.link else new.root
        if new.link:
            fs.destinations.validate(new.link,new,fs,db)
        try:
            for part in ('',*new.dst.parent.relative_to(path).parts):
                path=path/part
                fs.ensure(path)
            new.dst.lstat()
        except FileNotFoundError:
            continue
        raise ValueError(f'Name already in use. Change the start or prefix. {new.dst}')
    for old,new in plan:
        old.naming,old.folder,old.reason=new.naming,new.folder,new.reason


def open_dialog(app):
    groups={}
    for row in app.rows:
        if eligible(row):
            groups.setdefault(group(row),[]).append(row)
    if not groups:
        messagebox.showinfo('Timeline','Choose Event or Event inbox, then Organize my files. Choose No at the copy prompt and check dated event files.')
        return
    events=list(groups.values())
    box=tk.Toplevel(app.w)
    box.title('Event timeline')
    box.transient(app.w)
    box.geometry('940x580')
    body=ttk.Frame(box,padding=14)
    body.pack(fill='both',expand=True)
    def bar():
        frame=ttk.Frame(body)
        frame.pack(fill='x',pady=4)
        return frame
    def field(parent,title,value,width,choices=None):
        ttk.Label(parent,text=title).pack(side='left',padx=(0,5))
        widget=(ttk.Combobox(parent,textvariable=value,width=width,values=choices,state='readonly')
                if choices else ttk.Entry(parent,textvariable=value,width=width))
        widget.variable=value
        widget.pack(side='left',padx=(0,12))
        return widget
    def token(text):
        return re.sub(r'[^\w-]+','_',text).strip('_')[:48] or 'Camera'
    top=bar()
    event=field(top,'Event',tk.StringVar(),46,
                [f'{rows[0].event.name}  ·  {rows[0].root}  ·  {len(rows)} checked' for rows in events])
    event.current(0)
    ttk.Label(top,text='Only checked files with capture dates appear here.').pack(side='left')
    settings=bar()
    prefix,start,style=tk.StringVar(),tk.StringVar(),tk.StringVar(value=FORMATS[0])
    field(settings,'Prefix',prefix,20)
    field(settings,'Start',start,9)
    field(settings,'Format',style,32,FORMATS)
    ttk.Label(body,text='Set each camera clock below. Add seconds for a slow clock. UTC offset fills missing zones only, e.g. -07:00.').pack(anchor='w',pady=6)
    controls=bar()
    selector=field(controls,'Camera',tk.StringVar(),26,['—'])
    inputs=[field(controls,k,tk.StringVar(),w) for k,w in [('Label',14),('± seconds',10),('UTC offset',9)]]
    footer=ttk.Frame(body)
    footer.pack(side='bottom',fill='x',pady=6)
    info=tk.StringVar()
    ttk.Label(body,textvariable=info,wraplength=850).pack(side='bottom',anchor='w',pady=6)
    grid=ttk.Treeview(body,columns=('Corrected local time','Source','New filename'),show='headings')
    for title,width in zip(('Corrected local time','Source','New filename'),(240,290,320)):
        grid.heading(title,text=title)
        grid.column(title,width=width)
    scroll=ttk.Scrollbar(body,command=grid.yview)
    grid.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y')
    grid.pack(fill='both',expand=True)
    clocks={}
    plan=[]

    def invalidate(*args):
        plan.clear()
        use.configure(state='disabled')
        grid.delete(*grid.get_children())
        info.set('Preview to check the order. No files change until you approve Copy or Move.')

    def switch(*args):
        for widget,var in zip(inputs,list(clocks.values())[selector.current()]):
            widget.configure(textvariable=var)
            widget.variable=var

    def load(*args):
        rows=events[event.current()]
        clocks.clear()
        for r in rows:
            key=camera(r)
            if key not in clocks:
                c=r.naming.clock if r.naming else Clock(token(key[0] or key[1]))
                clocks[key]=[tk.StringVar(value=v) for v in (c.label,c.seconds,c.offset)]
                for var in clocks[key]:
                    var.trace_add('write',invalidate)
        selector.configure(values=[f'{i+1} · '+(' / '.join(filter(None,k)) or 'Event root') for i,k in enumerate(clocks)])
        selector.current(0)
        switch()
        first=rows[0]
        prefix.set(first.naming.prefix if first.naming else token(first.event.name))
        style.set(first.naming.style if first.naming else FORMATS[0])
        with closing(receipts.connect(app.fs.logdir())) as db:
            start.set(next_number(db,first))

    def render():
        invalidate()
        try:
            options={k:Clock(a.get().strip(),int(b.get()),c.get().strip()) for k,(a,b,c) in clocks.items()}
            rows=events[event.current()]
            plan.extend(preview(rows,options,prefix.get().strip(),int(start.get()),style.get()))
        except (ValueError,OverflowError) as ex:
            info.set(str(ex))
            return
        for old,new in plan:
            grid.insert('','end',values=(new.naming.capture(old.media).date,
                        str(old.src.relative_to(old.event)),new.dst.name))
        local=plan[0][1].naming.clock.corrected(plan[0][0].media).tzinfo is None
        info.set(('Assuming all clocks share one time zone.' if local else 'Sorted by UTC. Times shown in camera zones.')+
                 '  Corrected dates set shooting folders. Use names updates the plan only.')
        use.configure(state='normal')

    def reset():
        for row in events[event.current()]:
            row.naming=None
            row.folder=pp.event_folder(row.src,row.event,row.media)
            row.reason=f'{row.event.name} · {pp.shooting_day(row.media)}'
        box.destroy()
        app.show()

    def accept():
        if not plan:
            return
        try:
            with closing(receipts.connect(app.fs.logdir())) as db:
                stage(plan,app.rows,app.fs,db)
        except (ValueError,OSError) as ex:
            messagebox.showerror('Could not use names',str(ex),parent=box)
            return
        box.destroy()
        app.query.set('')
        app.mode.set('Checked')
        app.show()

    ttk.Button(footer,text='Preview order',command=render).pack(side='left')
    use=ttk.Button(footer,text='Use names',style='Accent.TButton',command=accept)
    use.pack(side='left',padx=8)
    ttk.Button(footer,text='Restore original plan',command=reset).pack(side='left')
    ttk.Button(footer,text='Cancel',command=box.destroy).pack(side='right')
    for v in (prefix,start,style):
        v.trace_add('write',invalidate)
    event.bind('<<ComboboxSelected>>',load)
    selector.bind('<<ComboboxSelected>>',switch)
    load()
    render()
    box.grab_set()
