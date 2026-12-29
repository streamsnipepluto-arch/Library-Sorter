"""Local project links. Only open inventoried source files, never link targets."""
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path, PureWindowsPath
import re
import xml.etree.ElementTree as ET
import tkinter as tk
from tkinter import ttk
from urllib.parse import unquote

import creative
from hologram import BG,CYAN,DIM,GOLD

COLORS={'Missing':'#ffffff','External':GOLD,'Unchecked':'#9e9e9e','Included':CYAN}
FORMATS={'gltf','obj','mtl','rpp','blend','fcpxml'}
LIMIT=8*1024**2


@dataclass(frozen=True)
class Link:
    reference: str
    state: str
    detail: str
    target: Path | None = None


@dataclass(frozen=True)
class Node:
    source: Path
    links: tuple
    note: str = ''


def resolve(root,source,reference,inventory):
    """Normalize paths lexically, including Windows paths when testing on POSIX."""
    raw=reference.strip()
    suffix=source.suffix.lower()
    if suffix in ('.gltf','.fcpxml'):
        raw=unquote(re.split('[?#]',raw,1)[0],errors='strict')
    if suffix=='.blend' and raw.startswith('//'):
        raw=raw[2:]
    if not raw or any(ord(c)<32 for c in raw) or any(c in raw for c in '*<>|?'):
        return Link(reference,'Unchecked','Invalid or patterned reference')
    p=PureWindowsPath(raw)
    if p.anchor or re.match(r'^[a-zA-Z][\w+.-]*:',raw):
        return Link(reference,'External','Absolute path or URI. May still point to the original.')
    parts=list(source.parent.relative_to(root).parts)
    for part in p.parts:
        if part=='..':
            if not parts:
                return Link(reference,'External','Leaves the selected folder. Target was not opened.')
            parts.pop()
        else:
            parts.append(part)
    target=root.joinpath(*parts)
    if target in inventory:
        return Link(reference,'Included',str(target.relative_to(root)),target)
    return Link(reference,'Missing','Absent from inventory · '+str(target.relative_to(root)),target)


def references(ext,blob):
    if ext=='blend':
        if not blob.startswith(b'BLENDER'):
            raise ValueError('Compressed or unknown Blender file')
        for match in re.finditer(rb'(?:^|\x00)(//[^\x00\r\n]{1,1024}\.[A-Za-z0-9]{1,10})\x00',blob):
            yield match[1].decode('utf8')
        return
    text=blob.decode('utf-8-sig')
    if ext=='fcpxml':
        if '<!ENTITY' in text:
            raise ValueError('Unsupported entities')
        tree=ET.fromstring(text)
        if tree.tag!='fcpxml':
            raise ValueError('Invalid FCPXML')
        for element in tree.iter():
            if element.tag in ('asset','media-rep') and element.get('src'):
                yield element.get('src')
        return
    if ext=='gltf':
        obj=json.loads(text)
        if not isinstance(obj,dict) or 'asset' not in obj:
            raise ValueError('Invalid glTF')
        for key in ('images','buffers'):
            for record in obj.get(key,[]):
                uri=record.get('uri')
                if uri is not None and not uri.lower().startswith('data:'):
                    yield uri
        return
    for line in text.splitlines():
        fields=line.strip().split(None,1)
        if len(fields)!=2:
            continue
        key,arg=fields[0].lower(),fields[1].strip()
        if ext=='rpp' and key=='file':
            yield arg[1:].split(arg[0],1)[0] if arg.startswith(('"',"'","`")) else arg.split()[0]
        elif ext=='obj' and key=='mtllib':
            yield arg.split('#')[0].strip().strip('"')
        elif ext=='mtl' and (key.startswith('map_') or key in ('bump','disp','decal','norm','refl')):
            yield arg.split('#')[0].strip().strip('"')


def inspect(root,files,fs):
    inventory={root/rel for rel in files}
    nodes=[]
    budget=64*1024**2
    for rel,sig in files.items():
        source=root/rel
        ext=source.suffix.lower()[1:]
        if ext not in FORMATS:
            if ext in creative.PROJECT:
                nodes.append(Node(source,(),'Unsupported format. Check links in the editor.'))
            continue
        if sig[2]>min(LIMIT,budget):
            nodes.append(Node(source,(),'Scan size limit reached. Check in the editor.'))
            continue
        budget-=sig[2]
        links=[]
        note='Blender path hints only. Verify in Blender.' if ext=='blend' else ''
        try:
            fs.ensure(source.parent)
            if fs.stamp(source)!=sig:
                raise ValueError('Changed')
            with source.open('rb') as stream:
                blob=stream.read(sig[2]+1)
            if len(blob)!=sig[2] or fs.stamp(source)!=sig:
                raise ValueError('Changed')
            seen=set()
            for raw in references(ext,blob):
                if raw in seen:
                    continue
                if len(seen)>=1000:
                    note='Partial scan. First 1,000 distinct references shown.'
                    break
                seen.add(raw)
                if len(raw)>2048 or (ext=='mtl' and raw.startswith('-')) or (
                        ext=='obj' and raw.lower().count('.mtl')>1):
                    links.append(Link(raw[:200],'Unchecked','Complex directive. Review in editor.'))
                else:
                    links.append(resolve(root,source,raw,inventory))
        except (OSError,ValueError,TypeError,AttributeError,RecursionError,ET.ParseError):
            note='Unreadable, changed or unsupported encoding. Review in editor.'
        links.sort(key=lambda link:list(COLORS).index(link.state))
        nodes.append(Node(source,tuple(links),note))
    return tuple(sorted(nodes,key=lambda n:(not any(x.state!='Included' for x in n.links),
                                           not bool(n.note),str(n.source))))


def summary(nodes):
    counts=Counter(x.state for n in nodes for x in n.links)
    return '   ·   '.join(f'{counts[s]} {s.lower()}' for s in COLORS)+f'   ·   {sum(bool(n.note) for n in nodes)} source notes'


def draw(c,w,node,index):
    c.delete('all')
    cx,cy=w/2,112
    def label(x,y,s,color=CYAN):
        c.create_text(x,y,text=s if len(s)<=23 else s[:11]+'…'+s[-11:],fill=color,font=('Segoe UI',-12,'bold'))
    for k in (0.68,1):
        a,b=k*w*.33,k*80
        c.create_oval(cx-a,cy-b,cx+a,cy+b,outline='#3d3d3d',dash=(4,5))
    start=index//8*8
    hits=[]
    for j,link in enumerate(node.links[start:start+8]):
        angle=j*math.pi/4
        x,y=cx+w*.33*math.cos(angle),cy+80*math.sin(angle)
        color=COLORS[link.state]
        c.create_line(cx,cy,x,y,fill=color if j+start==index else '#5d5d5d',width=2)
        hits.append((x,y,start+j))
    for r in (36,29,21):
        c.create_oval(cx-r,cy-r,cx+r,cy+r,outline=CYAN if r==29 else '#646464',fill=BG)
    label(cx,cy,node.source.suffix[1:].upper(),CYAN)
    label(cx,cy+47,node.source.name,DIM)
    for x,y,i in hits:
        link=node.links[i]
        color=COLORS[link.state]
        if i==index:
            c.create_oval(x-11,y-11,x+11,y+11,outline=color,width=2)
        c.create_oval(x-6,y-6,x+6,y+6,fill=color,outline='')
        label(x,y-19 if y<cy else y+19,PureWindowsPath(link.reference).name,color)
        label(x,y+18 if y<cy else y-18,link.state,color)
    return hits


class Viewer:
    def __init__(self,parent,nodes):
        self.nodes=nodes
        self.by_path={n.source:i for i,n in enumerate(nodes)}
        self.hits=[]
        self.index=0
        self.box=b=tk.Toplevel(parent)
        b.title('Library Sorter   /   Project dependencies')
        b.transient(parent)
        b.geometry(f'{min(960,parent.winfo_screenwidth()-40)}x{min(735,parent.winfo_screenheight()-85)}')
        b.minsize(700,530)
        b.grab_set()
        def close(*_):
            b.destroy()
            if isinstance(parent,tk.Toplevel):
                parent.grab_set()
        b.protocol('WM_DELETE_WINDOW',close)
        b.bind('<Escape>',close)
        head=ttk.Frame(b)
        head.pack(fill='x',padx=12,pady=8)
        ttk.Button(head,text='Close',command=close).pack(side='right')
        ttk.Label(head,text=summary(nodes)).pack(side='left')
        ttk.Label(b,text='Only detected references are shown. Check external links and unsupported formats in your editor.').pack(anchor='w',padx=12)
        if not nodes:
            ttk.Label(b,text='No recognized project files in this folder. Dependencies remain unknown.').pack(pady=32)
            return
        nav=ttk.Frame(b)
        nav.pack(fill='x',padx=12,pady=6)
        self.follow=ttk.Button(nav,text='Follow link',command=self.jump)
        self.follow.pack(side='right')
        self.choose=ttk.Combobox(nav,state='readonly',values=[f'{len(n.links)} links   /   {n.source}' for n in nodes])
        self.choose.pack(fill='x',expand=True,side='left')
        self.choose.bind('<<ComboboxSelected>>',self.load)
        self.canvas=tk.Canvas(b,height=224,bg=BG,highlightthickness=0)
        self.canvas.pack(fill='x',padx=12)
        self.canvas.bind('<Button-1>',self.pick)
        self.note=ttk.Label(b)
        self.note.pack(anchor='w',padx=12,pady=5)
        self.detail=ttk.Label(b,wraplength=660)
        self.detail.pack(side='bottom',anchor='w',padx=12,pady=6)
        pane=ttk.Frame(b)
        pane.pack(fill='both',expand=True,padx=12)
        self.tree=t=ttk.Treeview(pane,columns=('Status','Reference'),show='headings',height=4)
        scroll=ttk.Scrollbar(pane,command=t.yview)
        scroll.pack(side='right',fill='y')
        t.configure(yscrollcommand=scroll.set)
        t.pack(fill='both',expand=True)
        for col in t['columns']:
            t.heading(col,text=col,anchor='w')
        t.column('Status',width=130,stretch=False)
        for state,color in COLORS.items():
            t.tag_configure(state,foreground=color)
        t.bind('<<TreeviewSelect>>',self.selected)
        self.choose.current(0)
        self.load()
        self.canvas.bind('<Configure>',self.paint)

    def load(self,*_):
        self.node=self.nodes[self.choose.current()]
        self.index=0
        self.tree.delete(*self.tree.get_children())
        for i,x in enumerate(self.node.links):
            self.tree.insert('','end',iid=str(i),values=(x.state,x.reference),tags=(x.state,))
        if self.node.links:
            self.tree.selection_set('0')
        self.paint()

    def paint(self,*_):
        self.hits=draw(self.canvas,self.canvas.winfo_width(),self.node,self.index)
        x=self.node.links[self.index] if self.node.links else None
        self.follow.configure(state='normal' if x and x.target in self.by_path else 'disabled')
        self.detail.configure(text=(x.state+'   /   '+x.reference+'   ·   '+x.detail)[:340] if x else 'No supported references detected.')
        start=self.index//8*8
        self.note.configure(text=(f'{start+1}–{start+len(self.hits)} of {len(self.node.links)}   ·   ' if x else '')+
                            (self.node.note or 'Select a node or row to inspect the link.'))

    def selected(self,*_):
        ids=self.tree.selection()
        if ids:
            self.index=int(ids[0])
            self.paint()

    def pick(self,event):
        for x,y,i in self.hits:
            if math.hypot(event.x-x,event.y-y)<16:
                self.tree.selection_set(str(i))
                self.tree.see(str(i))
                return

    def jump(self):
        target=self.node.links[self.index].target
        if target in self.by_path:
            self.choose.current(self.by_path[target])
            self.load()
