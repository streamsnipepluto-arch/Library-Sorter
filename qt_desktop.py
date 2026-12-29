"""Berserk Studios / Library Sorter. Qt desktop, sharing the classic file engine."""
import os
from pathlib import Path
import shutil
import sys
import threading
import time
from contextlib import closing
from datetime import datetime

ROOT = Path(__file__).resolve().parent
if sys.flags.isolated:
    sys.path.insert(0,str(ROOT))

from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QPushButton,
    QHBoxLayout,QVBoxLayout,QFrame,QTableWidget,QTableWidgetItem,QHeaderView,
    QMessageBox,QFileDialog,QComboBox,QLineEdit,QInputDialog,QProgressBar,
    QAbstractItemView,QSplitter,QDialog,QPlainTextEdit)

import sorter as fs
import weekly, volumes, pipelines, receipts, filing_rules, archive_index
import universal_index as index
import universal_duplicates as matches
import berserk_brand as brand
import transfer_plan, transfer_recovery, reclamation, cleanup_activity, purge_audit
import duplicate_cleanup, quarantine, qt_space, launcher
from duplicates import size_text, Cancelled

STYLE = """
QWidget {background:#101011;color:#f3f3f3;font:14px 'Segoe UI';}
QFrame#rail,QFrame#rail QLabel {background:#080809;}
QFrame#panel,QFrame#panel QLabel {background:#1b1b1d;border-radius:10px;}
QLabel#title {font-size:29px;font-weight:650;}
QLabel#metric {font-size:24px;font-weight:600;}
QLabel#sub {color:#b7b7bc;font-size:13px;}
QLabel#eyebrow {color:#aeafb4;font-size:11px;font-weight:600;letter-spacing:1px;}
QPushButton,QLineEdit,QComboBox {border:1px solid #39393c;background:#1c1c1e;padding:9px 13px;border-radius:6px;}
QPushButton:hover {background:#363639;}
QPushButton:focus,QLineEdit:focus {border:1px solid #aaa;}
QPushButton#nav {text-align:left;background:transparent;border:none;padding:10px;color:#bcbcc0;}
QPushButton#nav:hover,QPushButton#nav:checked {background:#29292c;color:white;}
QPushButton#primary {background:#f0f0f1;color:#101011;border:none;font-weight:600;}
QPushButton#primary:hover {background:#ccc;}
QPushButton:disabled,QPushButton#primary:disabled {color:#808085;background:#242426;}
QTableWidget,QPlainTextEdit {background:#161618;border:1px solid #2b2b2e;border-radius:6px;selection-background-color:#404044;selection-color:white;}
QHeaderView::section {background:#222224;color:#bdbdc1;text-align:left;border:none;padding:10px;}
QProgressBar {border:none;background:#28282a;max-height:5px;}
QProgressBar::chunk {background:#eee;}
QScrollBar {background:#19191a;}
QScrollBar::handle {background:#454548;min-height:28px;}
"""


def label(layout,text,kind='sub'):
    node = QLabel(str(text))
    node.setTextFormat(Qt.PlainText)
    node.setObjectName(kind)
    node.setWordWrap(True)
    layout.addWidget(node)
    return node


def row(layout):
    line = QHBoxLayout()
    layout.addLayout(line)
    return line


def panel(layout,weight=1):
    frame = QFrame()
    frame.setObjectName('panel')
    body = QVBoxLayout(frame)
    body.setContentsMargins(17,14,17,14)
    layout.addWidget(frame,weight)
    return body


def combo(layout,values):
    box = QComboBox()
    box.addItems(values)
    layout.addWidget(box)
    return box


def table(layout,titles):
    view = QTableWidget(0,len(titles))
    view.setHorizontalHeaderLabels(titles)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setSelectionMode(QAbstractItemView.SingleSelection)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(37)
    view.setShowGrid(False)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    view.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
    layout.addWidget(view,1)
    return view


def fill(view,records):
    view.setRowCount(0)
    view.setRowCount(len(records))
    for i,values in enumerate(records):
        for j,value in enumerate(values):
            cell = QTableWidgetItem(str(value))
            cell.setToolTip(str(value))
            view.setItem(i,j,cell)


def selected(view,rows):
    i = view.currentRow()
    if not 0<=i<len(rows): raise ValueError('Select a row first.')
    return rows[i]


class Worker(QThread):
    progress = Signal(str)

    def __init__(self,fn):
        super().__init__()
        self.fn = fn
        self.stop = threading.Event()
        self.error = None
        self.stamp = 0.

    def notify(self,msg):
        if time.monotonic()-self.stamp>.12:
            self.progress.emit(str(msg))
            self.stamp = time.monotonic()

    def run(self):
        try:
            self.result = self.fn(self.notify,self.stop)
        except Exception as exc:
            self.error = exc


def commit_week(rows,settings,notify):
    if settings is None or not rows:
        raise ValueError('Build a weekly plan first.')
    sources = {r.src for r in rows}
    for r in rows:
        if (not r.checked or r.status!='Ready' or r.operation not in ('Copy','Move') or
                r.origin is None or (r.partner and (r.operation!='Copy' or r.partner not in sources))):
            raise ValueError('Invalid selection. Keep Live Photo pairs together and rebuild the plan.')
    batch = sorted(rows,key=lambda r:(fs.timeline.group(r),r.naming.number) if r.naming else (('~',''),0))
    return fs.execute_batch(batch,{r.src for r in batch if r.operation=='Move'},settings,'WEEKLY',notify)


class Studio(QMainWindow):
    pages = ('Command center','Organize','Storage','Duplicates','Archives','Transfers','Recovery','Rules','Cleanup','Reclaim')

    def __init__(self):
        super().__init__()
        self.setWindowTitle(brand.TITLE)
        self.setWindowIcon(QIcon(str(brand.LOGO)))
        self.setMinimumSize(1000,650)
        self.resize(1320,820)
        self.directory = fs.logdir()
        self.worker = None
        self.staged = None
        self.sources = weekly.sources(self.directory,fs.defaults())
        root = QWidget()
        self.setCentralWidget(root)
        container = QHBoxLayout(root)
        container.setContentsMargins(0,0,0,0)
        self.sidebar = QFrame()
        self.sidebar.setObjectName('rail')
        self.sidebar.setFixedWidth(202)
        rail = QVBoxLayout(self.sidebar)
        rail.setContentsMargins(14,18,14,16)
        rail.setSpacing(4)
        container.addWidget(self.sidebar)
        logo = row(rail)
        badge = QLabel()
        badge.setPixmap(QPixmap(str(brand.LOGO)).scaled(57,57,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        logo.addWidget(badge)
        label(logo,'BERSERK\nS T U D I O S','brand')
        rail.addSpacing(14)
        self.tabs = []
        for i,name in enumerate(self.pages):
            btn = self.button(rail,f'{i:02}    {name}',lambda n=i:self.page(n),'nav')
            btn.setCheckable(True)
            btn.setShortcut('Ctrl+'+str(i))
            self.tabs.append(btn)
        rail.addStretch()
        self.button(rail,'Classic tools',self.classic)
        self.button(rail,'Open reports',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.directory))))
        label(rail,'LIBRARY SORTER   /   '+brand.VERSION,'eyebrow')
        body = QVBoxLayout()
        container.addLayout(body,1)
        body.setContentsMargins(22,20,24,16)
        body.setSpacing(14)
        self.title = label(body,'','title')
        self.host = QVBoxLayout()
        body.addLayout(self.host,1)
        self.loader = QProgressBar()
        self.loader.setRange(0,0)
        self.loader.hide()
        body.addWidget(self.loader)
        foot = row(body)
        self.status = label(foot,'Ready   /   Local files only')
        foot.addStretch()
        self.cancel = self.button(foot,'Stop scan',lambda:self.worker.stop.set())
        self.cancel.hide()
        self.content = None
        self.page(0)

    def safe(self,fn):
        try: fn()
        except Exception as ex: self.warn(str(ex))

    def warn(self,msg):
        QMessageBox.warning(self,'Library Sorter',msg)

    def confirm(self,title,msg):
        box = QMessageBox(QMessageBox.Question,title,'',QMessageBox.Yes|QMessageBox.No,self)
        box.setTextFormat(Qt.PlainText)
        box.setText(msg)
        box.setDefaultButton(QMessageBox.No)
        return box.exec()==QMessageBox.Yes

    def button(self,layout,name,fn,kind=''):
        btn = QPushButton(name)
        btn.setObjectName(kind)
        btn.clicked.connect(lambda _=False:self.safe(fn))
        layout.addWidget(btn)
        return btn

    def job(self,name,fn,done,cancellable=False):
        if self.worker: return
        self.sidebar.setEnabled(False)
        self.content.setEnabled(False)
        self.status.setText(name+'…')
        self.loader.show()
        self.cancel.setVisible(cancellable)
        self.worker = Worker(fn)
        self.worker.progress.connect(self.status.setText)
        self.complete = done
        self.worker.finished.connect(self.finish)
        self.worker.start()

    def finish(self):
        w,self.worker = self.worker,None
        self.sidebar.setEnabled(True)
        self.content.setEnabled(True)
        self.loader.hide()
        self.cancel.hide()
        w.deleteLater()
        if w.error:
            self.status.setText('Stopped. Check Recovery if any transfers started.')
            if not isinstance(w.error,Cancelled): self.warn(str(w.error))
            return
        self.status.setText('Complete')
        done,self.complete = self.complete,None
        self.safe(lambda:done(w.result))

    def closeEvent(self,event):
        if self.worker:
            event.ignore()
            self.warn('Finish the current operation or stop the scan before closing.')
        else: event.accept()

    def classic(self):
        import subprocess
        subprocess.Popen([sys.executable,'-I','-B',str(ROOT/'sorter.py')],cwd=ROOT)
        self.close()

    def page(self,n):
        if self.worker: return
        if self.content:
            self.host.removeWidget(self.content)
            self.content.hide()
            self.content.deleteLater()
        self.content = QWidget()
        self.host.addWidget(self.content)
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0,0,0,0)
        self.body.setSpacing(12)
        self.title.setText(self.pages[n])
        for j,btn in enumerate(self.tabs): btn.setChecked(n==j)
        (self.home,self.organize,self.storage,self.duplicates,self.archives,self.transfers,
         self.recovery,self.rules,self.cleanup,self.reclaim)[n]()

    def home(self):
        drives = volumes.online()
        history = receipts.history(self.directory)
        pending = transfer_recovery.pending(self.directory)
        cards = row(self.body)
        for name,value in [('ONLINE VOLUMES',len(drives)),('WEEKLY SOURCES',len(self.sources)),
                           ('INTERRUPTED',len(pending)),('RECEIPTS',len(history))]:
            box = panel(cards)
            label(box,name,'eyebrow')
            label(box,f'{value:,}','metric')
        middle = row(self.body)
        visual = panel(middle,3)
        top = row(visual)
        label(top,'STORAGE   /   LIVE CAPACITY','eyebrow')
        top.addStretch()
        self.button(top,'Explore drives  →',lambda:self.page(2))
        graph = qt_space.explorer()
        visual.addWidget(graph,1)
        data = []
        drive_ids = []
        for uid,mount in drives.items():
            try: usage = shutil.disk_usage(mount)
            except OSError: continue
            data.append((str(mount),usage.used))
            drive_ids.append(uid)
            line = row(visual)
            label(line,str(mount),'brand')
            gauge = QProgressBar()
            gauge.setRange(0,1000)
            gauge.setValue(int(1000*usage.used/max(usage.total,1)))
            gauge.setTextVisible(False)
            line.addWidget(gauge,1)
            label(line,f'{size_text(usage.free)} free of {size_text(usage.total)}')
        graph.populate(data)
        def explore(i):
            self.requested_drive = drive_ids[i] if i>=0 else None
            self.page(2)
        graph.chosen.connect(lambda i:self.safe(lambda:explore(i)))
        side = panel(middle,2)
        label(side,'WEEKLY ROUTINE','eyebrow')
        label(side,'Organize my files','metric')
        label(side,'Prepare a verified plan from saved folders. Review every move before it starts.')
        self.button(side,'Build weekly plan  →',self.week,'primary')
        self.button(side,'Configure sources',lambda:self.page(1))
        side.addSpacing(12)
        label(side,'NEXT ACTIONS','eyebrow')
        if pending: self.button(side,'Review interrupted transfers',lambda:self.page(6),'primary')
        self.button(side,'Review storage savings',lambda:self.page(9))
        self.button(side,'Check quarantine',lambda:self.page(8))
        self.updates = self.button(side,'',self.toggle_updates)
        self.update_caption()
        side.addStretch()
        label(side,'LAST RECEIPT','eyebrow')
        label(side,history[0]['batch'] if history else 'No recorded file operations')
        self.button(side,'Operation history',lambda:self.page(6))
        self.body.setStretch(1,1)

    def update_caption(self):
        self.updates.setText('Automatic updates   /   '+('On' if launcher.marker().exists() else 'Off'))

    def toggle_updates(self):
        enable = not launcher.marker().exists()
        if enable and not self.confirm('Enable automatic updates?',
                'At startup Git will contact GitHub and fast-forward a clean main branch. '
                'New code runs automatically. Close other copies and tests before launching.'):
            return
        launcher.set_updates(enable)
        self.update_caption()

    def organize(self):
        bar = row(self.body)
        self.button(bar,'Build weekly plan',self.week,'primary')
        self.button(bar,'Add folder',self.add)
        self.button(bar,'Remove source',self.remove)
        self.button(bar,'Set pipeline',lambda:self.configure(True))
        self.button(bar,'Copy or move',lambda:self.configure(False))
        bar.addStretch()
        online = volumes.online()
        moves = weekly.moves(self.directory)
        modes = pipelines.load(self.directory)
        self.source_table = table(self.body,['Source folder','Pipeline','Action'])
        fill(self.source_table,[(str(online[u]/rel) if u in online else 'Offline · '+rel,
            modes.get((u,Path(rel)),pipelines.WEEKLY),'Move' if (u,Path(rel)) in moves else 'Copy')
            for u,rel in self.sources])
        label(self.body,'Removing a source only changes the saved list. Use Classic tools for subfolders and custom destination mapping.')
        if self.staged: self.button(self.body,'Reopen weekly preview',self.preview)

    def save(self):
        weekly.save(self.directory,self.sources)
        self.staged = None
        self.page(1)

    def add(self):
        name = QFileDialog.getExistingDirectory(self,'Choose a source')
        if not name: return
        p = Path(name)
        if p==Path(p.anchor): raise ValueError('Choose a folder inside a drive.')
        fs.ensure(p)
        key = volumes.key(p)
        if key not in self.sources:
            self.sources.append(key)
            self.save()

    def remove(self):
        self.sources.remove(selected(self.source_table,self.sources))
        self.save()

    def configure(self,pipeline):
        key = selected(self.source_table,self.sources)
        values = pipelines.MODES if pipeline else ['Copy','Move']
        choice,ok = QInputDialog.getItem(self,'Weekly settings','Pipeline' if pipeline else
            'Move removes originals after verification. Keep an independent backup.',values,0,False)
        if ok:
            (pipelines.save if pipeline else weekly.set_action)(self.directory,[key],choice)
            self.staged = None
            self.page(1)

    def week(self):
        if not self.sources:
            self.page(1)
            self.status.setText('Add a source folder first.')
            return
        self.staged = None
        def ready(result):
            self.staged = result
            self.preview()
        self.job('Preparing weekly plan',lambda p,c:fs.build_preview(list(self.sources),p,c),ready,True)

    def preview(self):
        for i,tab in enumerate(self.tabs): tab.setChecked(i==1)
        self.content.hide()
        self.host.removeWidget(self.content)
        self.content.deleteLater()
        self.content = QWidget()
        self.host.addWidget(self.content)
        layout = QVBoxLayout(self.content)
        rows,settings,note = self.staged
        self.title.setText('Weekly preview')
        label(layout,note)
        bar = row(layout)
        self.button(bar,'Sources',lambda:self.page(1))
        self.button(bar,'Review checked files',self.approve,'primary')
        count = label(bar,'')
        view = table(layout,['File','Action','Status','Size'])
        detail = label(layout,'Select a row to inspect its paths and reason.')
        def update():
            chosen = [r for r in rows if r.checked]
            count.setText(f'{len(chosen):,} checked   /   '+size_text(sum(r.sig[2] for r in chosen)))
        def toggle(cell):
            if cell.column()==0:
                rows[cell.row()].checked = cell.checkState()==Qt.Checked
                update()
        def show():
            if view.currentRow()<0: return
            r = rows[view.currentRow()]
            detail.setText(f'{r.src}\n→ {r.dst if r.folder else "No destination"}   /   {r.reason}')
        fill(view,[(r.src.name,r.operation,r.status,size_text(r.sig[2])) for r in rows])
        for i,r in enumerate(rows):
            if r.status=='Ready': view.item(i,0).setCheckState(Qt.Checked if r.checked else Qt.Unchecked)
        view.itemChanged.connect(toggle)
        view.itemSelectionChanged.connect(show)
        update()

    def approve(self):
        rows,settings,note = self.staged
        batch = [r for r in rows if r.checked]
        if not batch: raise ValueError('Check at least one ready file.')
        question = weekly.approval(batch,note)+'Copies keep originals. Moves remove originals and can break links. Confirm you have a backup and close open files.'
        if not self.confirm('Run checked plan?',question): return
        self.staged = None
        self.page(1)
        self.job('Organizing',lambda p,c:commit_week(batch,settings,p),self.completed)

    def completed(self,text):
        self.staged = None
        self.page(6)
        self.status.setText(str(text))

    def storage(self):
        bar = row(self.body)
        self.button(bar,'Scan all drives',lambda:self.job('Indexing drives',
            lambda p,c:index.scan(self.directory,p,c,project=fs.project_reason),lambda _:self.page(2),True),'primary')
        choice = combo(bar,[])
        drives = index.drives(self.directory)
        online = volumes.online()
        for d in drives:
            choice.addItem(str(online.get(d['uid'],d['mount']))+('  ·  Online' if d['uid'] in online else '  ·  Offline'))
        requested = getattr(self,'requested_drive',None)
        self.requested_drive = None
        if requested:
            found = next((i for i,d in enumerate(drives) if d['uid']==requested),-1)
            choice.setCurrentIndex(found)
            if found<0: self.status.setText('This drive needs a saved index. Choose Scan all drives.')
        path = Path('.')
        offset = 0
        entries = []
        def load():
            if choice.currentIndex()<0: return
            drive = drives[choice.currentIndex()]
            result = index.page(self.directory,drive['uid'],path,offset)
            entries[:] = result[:index.PAGE]
            back.setEnabled(bool(offset))
            more.setEnabled(len(result)>index.PAGE)
            address.setText(f"{Path(drive['mount'])/path}    /    Page {1+offset//index.PAGE}    /    Saved {datetime.fromtimestamp(drive['measured']):%Y-%m-%d %H:%M}")
            graph.populate([(r['name'],r['size']) for r in entries])
            fill(view,[(r['name'],size_text(r['size']),r['kind']) for r in entries])
            detail.setText('Click a sphere or double-click a folder. The center goes up one level.')
        def browse(i):
            nonlocal path,offset
            if i<0: path = path.parent
            elif i>=len(entries): return
            elif entries[i]['kind']=='Directory': path = path/entries[i]['name']
            else:
                view.selectRow(i)
                return
            offset = 0
            load()
        def shift(n):
            nonlocal offset
            offset = max(0,offset+n)
            load()
        def reset():
            nonlocal path
            path = Path('.')
            browse(-1)
        def show():
            i = view.currentRow()
            if 0<=i<len(entries):
                r = entries[i]
                graph.selected = i
                graph.update()
                detail.setText(f"{r['name']}   /   {size_text(r['size'])}   {r['issue']}")
        self.button(bar,'Parent',lambda:browse(-1))
        back = self.button(bar,'Previous',lambda:shift(-index.PAGE))
        more = self.button(bar,'Next',lambda:shift(index.PAGE))
        bar.addStretch()
        address = label(self.body,'No saved index. Scan all drives for a read-only inventory.')
        split = QSplitter()
        graph = qt_space.explorer()
        split.addWidget(graph)
        right = QWidget()
        view = table(QVBoxLayout(right),['Name','Size','Type'])
        split.addWidget(right)
        split.setSizes([580,405])
        self.body.addWidget(split,1)
        detail = label(self.body,'The map uses saved metadata. Scanning never selects files to move.')
        graph.chosen.connect(lambda i:self.safe(lambda:browse(i)))
        view.cellDoubleClicked.connect(lambda i,j:self.safe(lambda:browse(i)))
        view.itemSelectionChanged.connect(show)
        choice.currentIndexChanged.connect(lambda _:self.safe(reset))
        load()

    def duplicates(self):
        bar = row(self.body)
        self.button(bar,'Compare indexed files',lambda:self.job('Comparing',
            lambda p,c:matches.scan(self.directory,fs,p,c),lambda _:self.page(3),True),'primary')
        self.button(bar,'Review cleanup',lambda:self.page(9))
        kind = combo(bar,['File','Directory'])
        note = label(self.body,'Use Storage to index drives first. Comparisons may take hours. No files are removed.')
        view = table(self.body,['Group','Copies','Drives','Extra','Protection'])
        paths = QPlainTextEdit()
        paths.setReadOnly(True)
        paths.setMaximumHeight(135)
        self.body.addWidget(paths)
        groups = []
        offset = 0
        def load(n):
            nonlocal offset
            if not matches.summary(self.directory): return
            offset = max(0,n)
            data = matches.groups(self.directory,kind.currentText(),offset,51)
            groups[:] = data[:50]
            prev.setEnabled(offset>0)
            nxt.setEnabled(len(data)>50)
            note.setText(f'Page {1+offset//50}   /   Saved matches. Folder sizes overlap. Select a group to see up to 100 paths.')
            paths.clear()
            fill(view,[(r['id'],r['copies'],r['drives'],size_text(r['extra']),r['guard'] or 'Review') for r in groups])
        def show():
            if 0<=view.currentRow()<len(groups):
                paths.setPlainText('\n'.join(matches.paths(self.directory,groups[view.currentRow()])))
        prev = self.button(bar,'Previous',lambda:load(offset-50))
        nxt = self.button(bar,'Next',lambda:load(offset+50))
        kind.currentIndexChanged.connect(lambda _:self.safe(lambda:load(0)))
        view.itemSelectionChanged.connect(lambda:self.safe(show))
        load(0)

    def archives(self):
        bar = row(self.body)
        query = QLineEdit()
        query.setPlaceholderText('Search saved names, paths and batches')
        bar.addWidget(query,1)
        state = combo(bar,['All','Online','Offline','Missing','History'])
        def find(n=0):
            term,scope = query.text(),state.currentText()
            def search(p,c):
                with closing(receipts.connect(self.directory)) as db: archive_index.sync(db)
                mounts = volumes.online()
                total,items = archive_index.search(self.directory,mounts,query=term,status=scope,page=n)
                return [(str(mounts.get(r['uid'],Path('Offline'))/r['rel']),size_text(r['bytes']),
                         r['origin'],r['uid'][-8:]) for r in items],total
            def show(result):
                rows,total = result
                fill(view,rows)
                note.setText(f'{total:,} matches   /   Page {n+1}')
                prev.setEnabled(n>0)
                nxt.setEnabled((n+1)*100<total)
                self.archive_page = n
            self.job('Searching',search,show)
        def add():
            name = QFileDialog.getExistingDirectory(self,'Index archive folder')
            if name: self.job('Indexing archive',lambda p,c:archive_index.index_folder(self.directory,Path(name),fs,p,c),lambda _:find(),True)
        self.button(bar,'Search',find,'primary')
        self.button(bar,'Index folder',add)
        self.archive_page = 0
        prev = self.button(bar,'Previous',lambda:find(self.archive_page-1))
        nxt = self.button(bar,'Next',lambda:find(self.archive_page+1))
        prev.setEnabled(False)
        nxt.setEnabled(False)
        note = label(self.body,'Search your local archive records, including disconnected drives.')
        view = table(self.body,['Saved location','Size','Source','Volume'])
        query.returnPressed.connect(find)

    def transfers(self):
        label(self.body,'Choose a complete source folder and a parent on another drive. Linked projects remain copy-only.')
        fields = []
        for name in ('Source folder','Destination parent'):
            bar = row(self.body)
            field = QLineEdit()
            field.setReadOnly(True)
            bar.addWidget(field,1)
            fields.append(field)
            def pick(f=field,title=name):
                path = QFileDialog.getExistingDirectory(self,title)
                if path: f.setText(path)
            self.button(bar,name,pick)
        action = combo(self.body,['Copy','Move'])
        def plan():
            if not all(f.text() for f in fields): raise ValueError('Choose both folders.')
            src,dest = [Path(f.text()) for f in fields]
            move = action.currentIndex()==1
            def ready(route):
                if not route.allowed: raise ValueError('Insufficient destination space including reserve.')
                if move and route.copy_only: raise ValueError('This project requires Copy.')
                message = (f'{action.currentText()} {size_text(route.size)} from {src} to {route.items[0].target}?\n'
                           f'{len(route.nodes)} dependency nodes. External links are not rewritten. Close editing apps.\n'
                           +('Move removes originals. Verify your independent backup first.' if move else 'Original files stay in place.'))
                if self.confirm('Approve transfer?',message):
                    self.job('Transferring',lambda p,c:transfer_plan.execute(route,move,self.directory,fs,p),self.completed)
            self.job('Inspecting folder',lambda p,c:transfer_plan.inspect([transfer_plan.endpoint(src,fs)],
                     transfer_plan.endpoint(dest,fs),fs,self.directory),ready)
        self.button(self.body,'Inspect transfer',plan,'primary')
        self.button(self.body,'View receipts and recovery',lambda:self.page(6))
        self.body.addStretch()

    def recovery(self):
        pending = transfer_recovery.pending(self.directory)
        history = receipts.history(self.directory)
        label(self.body,f'{len(pending)} interrupted transfers   /   Select a batch to inspect the receipt before restoring.')
        view = table(self.body,['Batch','Undoable','Restored','Uncertain'])
        fill(view,[(r['batch'],r['ready'],r['restored'],r['uncertain']) for r in history])
        bar = row(self.body)
        def batch(): return selected(view,history)['batch']
        def inspect():
            with closing(receipts.connect(self.directory)) as db:
                lines = [f"{r['state']}   {r['kind']}\n{r['source']}\n→ {r['target']}\n{r['detail'] or ''}" for r in
                         db.execute('SELECT * FROM entries WHERE batch=? ORDER BY id LIMIT 500',(batch(),))]
            self.report('Receipt · first 500 entries','\n\n'.join(lines))
        def undo():
            key = batch()
            if self.confirm('Undo batch?',key+'\nUndo every eligible entry, including entries outside the preview? Close affected applications.'):
                self.job('Restoring',lambda p,c:receipts.undo(self.directory,key,fs.restore_entry),
                         lambda counts:self.completed(f'{counts[0]} restored · {counts[1]} skipped'))
        def resume():
            key = batch()
            item = next((r for r in pending if r['batch']==key),None)
            if not item: raise ValueError('Choose an interrupted transfer.')
            move = item['kind']=='drive_move'
            if self.confirm('Resume transfer?',f"{item['source']} → {item['target']}\n"+('Move can remove originals.' if move else 'Keep originals.')):
                self.job('Resuming',lambda p,c:transfer_recovery.resume(self.directory,key,fs,p,confirm_move=move),self.completed)
        self.button(bar,'View receipt',inspect,'primary')
        self.button(bar,'Resume selected',resume)
        self.button(bar,'Undo batch',undo)
        if pending: label(self.body,'Interrupted   /   '+', '.join(r['batch'] for r in pending[:4]))

    def report(self,title,text):
        box = QDialog(self)
        box.resize(790,520)
        box.setWindowTitle(title)
        layout = QVBoxLayout(box)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(text)
        layout.addWidget(view)
        self.button(layout,'Close',box.accept)
        box.exec()

    def rules(self):
        config = filing_rules.load(self.directory)
        label(self.body,'First enabled match wins. Save to activate the selected preset. Classic tools offers advanced conditions.')
        bar = row(self.body)
        presets = combo(bar,list(config.sets))
        presets.setCurrentText(config.active)
        def refresh():
            config.active = presets.currentText()
            fill(view,[(r.name,r.extensions or r.pattern,r.action,r.destination,'On' if r.enabled else 'Off') for r in config.rules])
        def create():
            name,ok = QInputDialog.getText(self,'New preset','Name')
            if ok:
                config.create(name)
                presets.addItem(config.active)
                presets.setCurrentText(config.active)
        def add():
            if config.active==filing_rules.BUILTIN: raise ValueError('Create a custom preset first.')
            ext,ok = QInputDialog.getText(self,'File types','Extensions separated by commas')
            if not ok: return
            folder,ok = QInputDialog.getItem(self,'Destination','Library folder',list(fs.DIRS),0,False)
            if ok:
                config.rules.append(filing_rules.Rule(ext,filing_rules.ACTIONS[0],folder,extensions=ext))
                refresh()
        def remove():
            config.rules.remove(selected(view,config.rules))
            refresh()
        def save():
            config.save(self.directory,fs.DIRS)
            self.staged = None
            self.status.setText('Saved. Build a new weekly plan.')
        self.button(bar,'New preset',create)
        self.button(bar,'Add extension rule',add)
        self.button(bar,'Remove rule',remove)
        self.button(bar,'Save and activate',save,'primary')
        view = table(self.body,['Name','Match','Action','Destination','Enabled'])
        presets.currentIndexChanged.connect(lambda _:refresh())
        refresh()

    def cleanup(self):
        bar = row(self.body)
        self.button(bar,'Run purge check',lambda:self.job('Testing disposable files',lambda p,c:purge_audit.run(self.directory),
                    lambda result:self.report(result.message,result.report or result.message)))
        self.button(bar,'Audit report',lambda:self.report('Windows purge check',purge_audit.latest(self.directory).report or 'Run the check first.'))
        self.button(bar,'Recovery',lambda:self.page(6))
        note = label(self.body,'Review quarantine receipts. Restoring checks file identity and contents.')
        batches = combo(self.body,[])
        view = table(self.body,['Original path','Status','Size','Protection'])
        self.bin_report = None
        def show(report):
            self.bin_report = report
            batches.blockSignals(True)
            batches.clear()
            batches.addItems(report.batches)
            batches.setCurrentText(report.batch)
            batches.blockSignals(False)
            fill(view,[(i.source,i.status,size_text(i.size),i.caution) for i in report.items])
            note.setText(f'{len(report.held)} in bin   /   {size_text(sum(i.size for i in report.held))} held   /   {len(report.review)} need review. Quarantine frees 0 B.')
        def load(key=None):
            self.job('Checking receipts',lambda p,c:cleanup_activity.load(self.directory,fs,key),show)
        def restore():
            report = self.bin_report
            if not report: return
            item = selected(view,report.items)
            if item.eligible and self.confirm('Restore selected?',item.source+'\nExisting files will not be overwritten.'):
                self.job('Restoring',lambda p,c:receipts.undo_bin(self.directory,report.batch,fs.restore_entry,item.key),
                         lambda counts:self.completed(f'{counts[0]} restored · {counts[1]} skipped'))
        def inspect():
            if not self.bin_report: return
            i = selected(view,self.bin_report.items)
            self.report('Cleanup entry',f'{i.source}\nBin   {i.target}\nKept   {i.keeper}\n{i.reason}\n{i.detail}')
        batches.activated.connect(lambda _:load(batches.currentText()))
        self.button(bar,'Inspect',inspect)
        self.button(bar,'Restore selected',restore,'primary')
        def preview_purge():
            report = self.bin_report
            if not report: return
            item = selected(view,report.items)
            self.job('Verifying keeper and bin contents',
                     lambda p,c:quarantine.preview(self.directory,report.batch,[item],fs,p),review_purge)
        def review_purge(plan):
            if not plan.ready:
                return self.report('Purge blocked','\n'.join(f'{path}  /  {why}' for path,why in plan.blocked))
            candidate = plan.ready[0]
            audit = purge_audit.latest(self.directory)
            warning = '' if audit.status=='Passed' else 'Keep the file until the purge check passes.\n'
            box = QDialog(self)
            box.setWindowTitle('Permanent purge')
            box.resize(680,420)
            layout = QVBoxLayout(box)
            label(layout,'Bypasses the Recycle Bin. Cannot be undone.','metric')
            label(layout,audit.message+'\n'+warning)
            text = QPlainTextEdit()
            text.setReadOnly(True)
            text.setPlainText(f'Original   {candidate.source}\nBin   {candidate.target}\nKEEP   {candidate.keeper}\nLogical size   {size_text(candidate.signature[2])}')
            layout.addWidget(text)
            field = QLineEdit()
            field.setPlaceholderText('Type '+plan.phrase+' to confirm')
            layout.addWidget(field)
            buttons = row(layout)
            cancel = self.button(buttons,'Cancel',box.reject)
            cancel.setDefault(True)
            delete = self.button(buttons,'Permanently delete',box.accept)
            delete.setAutoDefault(False)
            delete.setEnabled(False)
            field.textChanged.connect(lambda value:delete.setEnabled(value==plan.phrase))
            if box.exec()!=QDialog.Accepted or field.text()!=plan.phrase: return
            phrase = field.text()
            def finished(message):
                self.report('Purge result',message)
                load(plan.batch)
            self.job('Rechecking selected duplicate',lambda p,c:quarantine.execute(self.directory,plan,phrase,fs,p),finished)
        footer = row(self.body)
        label(footer,'Purge only one verified duplicate after its review date. No automatic deletion.')
        self.button(footer,'Preview purge…',preview_purge)
        if receipts.history(self.directory): load(getattr(self,'pending_batch',None))
        self.pending_batch = None

    def reclaim(self):
        bar = row(self.body)
        note = label(self.body,'Rank saved scans by risk. Quarantine and protected sizes stay separate from estimated savings.')
        view = table(self.body,['File or batch','Category','Priority','Size'])
        details = label(self.body,'Select a result to inspect its evidence.')
        rows = []
        def ready(out):
            rows[:] = out.ranked()
            fill(view,[(r.name,r.category,r.risk,size_text(r.size)) for r in rows])
            note.setText('Potential   '+(size_text(out.potential) if out.potential is not None else 'unknown')+'   /   '+'  '.join(out.notes))
        def review():
            item = selected(view,rows)
            if item.action=='Review batch':
                self.pending_batch = item.payload
                self.page(8)
            elif item.action=='Review group':
                group = item.payload
                keep,*rest = group.copies
                text = 'KEEP   '+str(keep.path)+'\n\n'+'\n'.join('BIN   '+str(r.path) for r in rest)
                self.report('Review all paths',text)
                if self.confirm('Move duplicate copies to quarantine?',f'Keep {keep.path}\nMove {len(rest)} files to the bin? Links can break. No space is freed. Review after 30 days.'):
                    self.job('Quarantining',lambda p,c:duplicate_cleanup.execute(self.directory,(group,),fs,p),lambda key:self.page(8))
            else:
                self.report(item.category,item.detail)
        self.button(bar,'Analyze saved scans',lambda:self.job('Reviewing storage',
                    lambda p,c:reclamation.analyze(self.directory,fs,p,c),ready,True),'primary')
        self.button(bar,'Review selected',review)
        view.itemSelectionChanged.connect(lambda:details.setText(rows[view.currentRow()].detail) if 0<=view.currentRow()<len(rows) else None)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = Studio()
    window.show()
    return app.exec()


if __name__=='__main__':
    sys.exit(main())
