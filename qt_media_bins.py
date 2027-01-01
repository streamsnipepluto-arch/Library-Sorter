"""Project browser shared by the docked and floating Tracks inspector."""
from pathlib import Path
import json
from PySide6.QtGui import QDrag
from PySide6.QtCore import Qt,QMimeData
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QLineEdit,
    QPushButton,QMenu,QTreeWidget,QTreeWidgetItem,QInputDialog,QFileDialog,QMessageBox,
    QLabel,QAbstractItemView,QHeaderView)
import media_bins as bins
import clip_catalog as cat
from qt_clip_catalog import Editorial
import clip_logging as logs
from qt_clip_logging import Logging
import multitrack as mt
import qt_layer_live as live

MIME = 'application/x-berserk-recording'


class Recordings(QTreeWidget):
    def mimeData(self,rows):
        data = QMimeData()
        if len(rows)==1: data.setData(MIME,b'1')
        return data

    def startDrag(self,actions):
        rows = self.selectedItems()
        if len(rows)!=1: return
        drag = QDrag(self)
        drag.setMimeData(self.mimeData(rows))
        drag.exec(Qt.CopyAction)
        drag.deleteLater()


def local_paths(data):
    return [u.toLocalFile() for u in data.urls() if u.isLocalFile()]


class Browser(QWidget,Editorial,Logging):
    def __init__(self,p,parent):
        super().__init__()
        self.p = p
        self.store = bins.Bins(p.w.directory,p.store.key[0])
        self.log_store = logs.Logs(self.store)
        self.shoot = []
        self.cameras = {}
        bundle = getattr(getattr(parent,'state',None),'bundle',None)
        for g in getattr(bundle,'groups',()):
            for c in g.clips:
                self.shoot.append(dict(uid=g.uid,rel=str(c.path.relative_to(c.path.anchor)),
                    signature=json.dumps(c.sig),root=str(g.root.relative_to(g.root.anchor)),
                    identity=list(g.identity)))
                if g.camera: self.cameras[cat.key(self.shoot[-1])] = str(g.camera)
        body = QVBoxLayout(self)
        bar = QHBoxLayout()
        body.addLayout(bar)
        self.combo = QComboBox()
        self.combo.setAccessibleName('Project bins')
        self.combo.setMinimumContentsLength(10)
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        bar.addWidget(self.combo,1)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search clips and logs')
        self.search.setClearButtonEnabled(True)
        bar.addWidget(self.search,1)
        self.view = QPushButton('List')
        self.view.setAutoDefault(False)
        self.view.setToolTip('Switch between thumbnails and details')
        bar.addWidget(self.view)
        button = QPushButton('Manage')
        button.setAutoDefault(False)
        bar.addWidget(button)
        self.menu = QMenu(button)
        button.setMenu(self.menu)
        self.menu.aboutToShow.connect(self.actions)
        self.tree = t = Recordings()
        t.setHeaderLabels(['Recording','Folder','Used','Rating','Favorite','Metadata','Label','Keywords','Markers','Notes'])
        t.setRootIsDecorated(False)
        t.setUniformRowHeights(True)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setDragEnabled(True)
        t.setDefaultDropAction(Qt.CopyAction)
        t.setSortingEnabled(True)
        t.sortByColumn(0,Qt.AscendingOrder)
        t.header().setStretchLastSection(False)
        t.setColumnWidth(0,170)
        t.setColumnWidth(3,78)
        t.setColumnWidth(4,75)
        t.setColumnWidth(5,440)
        t.setColumnWidth(1,125)
        t.setColumnWidth(2,55)
        t.setMinimumHeight(65)
        from qt_media_grid import Grid
        from PySide6.QtWidgets import QStackedWidget
        self.grid = Grid(self)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.grid)
        self.pages.addWidget(t)
        body.addWidget(self.pages,1)
        self.view.clicked.connect(self.switch_view)
        self.setup_catalog(body)
        self.hint = QLabel()
        body.addWidget(self.hint)
        self.combo.currentIndexChanged.connect(self.populate)
        self.search.textChanged.connect(self.filter)
        t.itemActivated.connect(lambda r,_:p.w.safe(lambda:self.open(json.loads(r.data(0,Qt.UserRole)))))
        self.setAcceptDrops(True)
        self.refresh()

    def switch_view(self):
        show = self.pages.currentWidget() is self.tree
        target = self.grid if show else self.tree
        self.pages.setCurrentWidget(target)
        self.view.setText('List' if show else 'Grid')
        if target.currentIndex().isValid(): target.scrollTo(target.currentIndex())
        target.setFocus()
        self.filter()

    def actions(self):
        m = self.menu
        m.clear()
        def action(menu,title,fn):
            menu.addAction(title).triggered.connect(lambda _:self.p.w.safe(fn))
        n = self.combo.currentData()
        items = [json.loads(r.data(0,Qt.UserRole)) for r in self.tree.selectedItems()]
        action(m,'Add files…',lambda:self.import_paths(QFileDialog.getOpenFileNames(
            self,'Add recordings','','Recordings (*.mov *.mp4 *.mkv *.avi *.wav)')[0]))
        action(m,'Add folder recursively…',lambda:self.import_paths([QFileDialog.getExistingDirectory(self)]))
        action(m,'Read missing project metadata…',lambda:self.read_metadata(
            [i for i in self.project_items if not self.facts(i).get('kind')]))
        if items: action(m,'Refresh selected metadata…',lambda:self.read_metadata(items))
        if isinstance(n,str) and n.startswith('custom/'):
            action(m,'Edit smart bin…',lambda:self.smart(n[7:]))
            action(m,'Delete smart bin…',lambda:self.remove_smart(n[7:]))
        action(m,'New bin…',lambda:self.named())
        if items:
            target = m.addMenu('Add selection to')
            action(target,'New bin…',lambda:self.named(add=items))
            for i,(name,_) in self.saved.items():
                if i!=n: action(target,name,lambda i=i:self.refresh(self.store.edit(i,add=items)))
        if n in self.saved:
            m.addSeparator()
            if items: action(m,'Remove selection from bin',lambda:self.refresh(self.store.edit(n,remove=items)))
            action(m,'Rename bin…',lambda:self.named(n))
            action(m,'Delete bin…',lambda:self.delete(n))
        action(m,'Refresh bins',self.refresh)

    def named(self,n=None,add=()):
        name,ok = QInputDialog.getText(self,'Project media','Bin name',text=self.saved[n][0] if n else '')
        if ok: self.refresh(self.store.edit(n,name=name,add=add))

    def delete(self,n):
        if QMessageBox.question(self,'Delete bin','Remove this bin and its references? Files and edits stay in place.',
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.store.edit(n,delete=True)
            self.refresh()

    def dragEnterEvent(self,e):
        if local_paths(e.mimeData()):
            e.setDropAction(Qt.CopyAction)
            e.accept()

    def dropEvent(self,e):
        paths = local_paths(e.mimeData())
        if paths:
            e.setDropAction(Qt.CopyAction)
            e.accept()
            self.p.w.safe(lambda:self.import_paths(paths))

    def import_paths(self,paths):
        if not paths or not paths[0]: return
        from qt_shorts import worker
        n = self.combo.currentData()
        self.p.player.pause()
        result = worker(self.p,dict(paths=paths),'Indexing local recordings…','media_bins.py')
        if not result: return
        items = result['items']
        if not items: raise ValueError('No accessible MOV, MP4, MKV, AVI or WAV recordings found.')
        default = next((i for i,(name,_) in self.saved.items() if name.lower()=='imports'),None)
        target = n if n in self.saved else default
        before = len(self.saved[target][1]) if target else 0
        self.refresh(self.store.edit(target,name=None if target else 'Imports',add=items))
        count = self.tree.topLevelItemCount()-before
        self.p.note.setText(f"{count} added · {len(items)-count} already present · {result['skipped']} inaccessible or protected")

    def refresh(self,n=None):
        self.grid.clear_jobs()
        self.grid.cache.clear()
        self.reload_logs()
        self.saved = self.store.read()
        self.notes,self.rules = self.catalog.read()
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem('All project media')
        for i,(name,_) in self.saved.items(): self.combo.addItem('Bin / '+name,i)
        for name in cat.BUILTINS: self.combo.addItem(name,'auto/'+name)
        for name in self.rules: self.combo.addItem('Smart / '+name,'custom/'+name)
        self.combo.setCurrentIndex(max(0,self.combo.findData(n)) if n else 0)
        self.combo.blockSignals(False)
        self.search.clear()
        self.populate()

    def populate(self,restore=None):
        self.snapshot = self.p.data
        used = {cat.key(c['item']) for c in self.snapshot['clips'] if c['item']}
        items = list(self.shoot)
        for d in (self.p.base,self.snapshot):
            items.extend(c['item'] for c in d['clips'] if c['item'])
            if d.get('mix'): items.append(d['mix']['item'])
        if self.snapshot.get('mix'): used.add(cat.key(self.snapshot['mix']['item']))
        n = self.combo.currentData()
        for _,members in self.saved.values(): items.extend(members)
        self.project_items = list({cat.key(i):i for i in items}.values())
        items = self.saved[n][1] if n in self.saved else self.project_items
        rule = {}
        if isinstance(n,str):
            prefix,name = n.split('/',1)
            rule = (cat.BUILTINS if prefix=='auto' else self.rules)[name]
        self.tree.blockSignals(True)
        t = self.tree
        t.setSortingEnabled(False)
        t.clear()
        seen = set()
        for item in items:
            k = cat.key(item)
            row = self.facts(item)
            in_use = k in used
            if k in seen or not cat.matches(rule,row,in_use): continue
            seen.add(k)
            path = Path(item['rel'])
            rating = '★'*row.get('rating',0)
            favorite = 'FAV' if row.get('favorite') else ''
            r = QTreeWidgetItem(t,[path.name,path.parent.name,'Yes' if in_use else '—',rating,favorite,cat.summary(row),
                                   row.get('color','None'),', '.join(row.get('keywords',[])),
                                   str(len(row.get('markers',[]))),row.get('notes','')])
            r.setData(0,Qt.UserRole+1,logs.search_text(item,row))
            if isinstance(restore,set) and k in restore: r.setSelected(True)
            r.setData(0,Qt.UserRole,json.dumps(item))
            for i in (0,1): r.setToolTip(i,str(item['uid'])+' / '+str(path))
        t.setSortingEnabled(True)
        t.blockSignals(False)
        self.filter()
        self.selection_changed()

    def filter(self):
        self.grid.reset_hover()
        self.grid.jobs.clear()
        query = self.search.text().casefold()
        count = 0
        for i in range(self.tree.topLevelItemCount()):
            r = self.tree.topLevelItem(i)
            hide = query not in r.data(0,Qt.UserRole+1)
            if hide: r.setSelected(False)
            r.setHidden(hide)
            self.grid.setRowHidden(i,hide)
            if not hide: count += 1
        tip = "Hover to scrub" if self.pages.currentWidget() is self.grid else "Sort by column"
        self.hint.setText(f"{count}  ·  {tip}  ·  Drag to insert  ·  Shift to overwrite")

    def open(self,item):
        from qt_shorts import worker
        path,current = bins.resolve(item)
        s = self.p.source_panel()
        self.p.player.pause()
        s.player.pause()
        if s.item!=current:
            info = worker(self.p,dict(probe=current),'Reading recording…','layer_render.py')
            if not info: return
            s.load(path,current,info)
        return s

    def payload(self,e):
        if e.source() in (self.tree,self.grid) and e.mimeData().hasFormat(MIME):
            rows = self.tree.selectedItems()
            if len(rows)==1: return json.loads(rows[0].data(0,Qt.UserRole))
        paths = local_paths(e.mimeData())
        if len(paths)==1 and Path(paths[0]).suffix.lower() in bins.FORMATS:
            return paths[0]

    def place(self,item,track,frame,action):
        if isinstance(item,str):
            item = bins.scan_file(Path(item))
        s = self.open(item)
        if not s: return
        _,current = bins.resolve(item)
        if current!=s.item: raise ValueError('Source changed during edit.')
        video = track if track in mt.VIDEO else None
        audio = ('A'+track[1:] if s.info['audio'] else None) if video else track
        clips = mt.marked_clips(current,s.info,s.first,s.stop,frame,video,audio)
        p = self.p
        p.model.change(action,clips=clips)
        p.selected = clips[0]['id']
        p.slider.blockSignals(True)
        p.slider.setValue(live.frame_ms(frame,p.data['duration']))
        p.slider.blockSignals(False)
        p.sync()
        p.note.setText(f"{action.title()} · {Path(item['rel']).name} · {' + '.join(c['track'] for c in clips)} · Undo reverses this edit.")
