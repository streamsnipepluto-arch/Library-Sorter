"""Named Source ranges and a project-wide ordered selects list."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QLabel,
    QTreeWidget,QTreeWidgetItem,QHeaderView,QInputDialog,QPushButton,QMenu,QMessageBox)
import cut_mix
import multitrack as mt
import qt_layer_live as live
from qt_cut_playback import clock
import subclips


def timecode(frame):
    return f'{frame//108000:02}:{frame//1800%60:02}:{frame//30%60:02}:{frame%30:02}'


class SelectsPanel(QWidget):
    def __init__(self,p):
        super().__init__()
        self.p = p
        self.store = subclips.Selects(p.browser.store)
        self.setStyleSheet('QPushButton,QComboBox {padding:4px 7px;}')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6,6,6,6)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        button = p.w.button
        button(bar,'+ Subclip',self.create)
        button(bar,'Up',lambda:self.move(-1))
        button(bar,'Down',lambda:self.move(1))
        menu_button = QPushButton('Manage')
        menu_button.setAutoDefault(False)
        bar.addWidget(menu_button)
        menu = QMenu(menu_button)
        menu_button.setMenu(menu)
        for title,fn in [('Open in Source',self.recall),('Rename…',self.rename),
                         ('Replace from Source marks…',self.replace),('Remove from list…',self.remove),
                         ('Check all',lambda:self.check_all(True)),('Clear checks',lambda:self.check_all(False)),
                         ('Reload selects',self.reload)]:
            menu.addAction(title).triggered.connect(lambda _,f=fn:p.w.safe(f))
        self.table = t = QTreeWidget()
        t.setAccessibleName('Selects in stringout order')
        t.setRootIsDecorated(False)
        t.setHeaderLabels(['Subclip','In','Out','Frames'])
        t.header().setStretchLastSection(False)
        t.header().setSectionResizeMode(0,QHeaderView.Stretch)
        for col,width in [(1,92),(2,92),(3,65)]: t.setColumnWidth(col,width)
        t.setMinimumHeight(70)
        t.setToolTip('Check takes to include them. Double-click to recall Source marks. Timecode uses 30 fps.')
        t.itemChanged.connect(lambda item,_:p.w.safe(lambda:self.toggle(item)))
        t.itemDoubleClicked.connect(lambda *_:p.w.safe(self.recall))
        layout.addWidget(t,1)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        line = QHBoxLayout()
        layout.addLayout(line)
        def choice(label,items):
            box = QComboBox()
            box.setAccessibleName(label)
            box.addItems(items)
            line.addWidget(box)
            return box
        self.mode = choice('Placement',['Append','Insert here'])
        self.mode.setToolTip('Append at sequence end or ripple insert at the Program playhead.')
        self.video = choice('Stringout picture',[*mt.VIDEO,'Video off'])
        self.audio = choice('Stringout sound',[*mt.AUDIO,'Audio off'])
        self.build = button(line,'Assemble',self.assemble,'primary')
        self.build.setToolTip('Place checked subclips in list order. Undo reverses the entire stringout.')
        self.fill()

    def reload(self):
        self.store.reload()
        self.fill()

    def fill(self,index=0):
        t = self.table
        t.blockSignals(True)
        t.clear()
        checked = total = 0
        for row in self.store.rows:
            frames = row['stop']-row['first']
            entry = QTreeWidgetItem(t,[row['name'],timecode(row['first']),timecode(row['stop']-1),str(frames)])
            entry.setToolTip(0,row['item']['rel'])
            entry.setCheckState(0,Qt.Checked if row['checked'] else Qt.Unchecked)
            if row['checked']:
                checked += 1
                total += frames
        if t.topLevelItemCount():
            t.setCurrentItem(t.topLevelItem(min(index,t.topLevelItemCount()-1)))
        t.blockSignals(False)
        self.summary.setText(f'{checked} checked  ·  {total} frames  ·  {timecode(total)} at 30 fps'
                             if self.store.rows else 'Open a recording, mark In and Out, then choose + Subclip.')
        self.build.setEnabled(bool(checked))

    def commit(self,rows,index):
        try: self.store.save(rows)
        finally: self.fill(index)

    def current(self):
        i = self.table.currentIndex().row()
        if i<0: raise ValueError('Select a subclip first.')
        return i,self.store.rows[i]

    def toggle(self,item):
        i = self.table.indexOfTopLevelItem(item)
        rows = self.store.rows.copy()
        rows[i] = dict(rows[i],checked=item.checkState(0)==Qt.Checked)
        self.commit(rows,i)

    def check_all(self,state):
        self.commit([dict(r,checked=state) for r in self.store.rows],0)

    def move(self,delta):
        i,_ = self.current()
        j = i+delta
        rows = self.store.rows.copy()
        if 0<=j<len(rows):
            rows.insert(j,rows.pop(i))
            self.commit(rows,j)

    def source(self):
        s = self.p.source
        if not s or not s.item: raise ValueError('Open a recording in Source first.')
        s.player.pause()
        if cut_mix.source(s.path)!=s.item: raise ValueError('Source changed. Reopen the recording.')
        return s

    def create(self):
        s = self.source()
        rows = self.store.rows
        default = f'{Path(s.path).stem[:95]} · {len(rows)+1:02}'
        name,ok = QInputDialog.getText(self.p,'Save subclip','Name this Source range',text=default)
        if not ok: return
        row = subclips.take(name,s.item,s.info,s.first,s.stop)
        self.commit([*rows,row],len(rows))
        self.p.tabs.setCurrentWidget(self)
        self.p.note.setText('Subclip saved locally. Mark another range or assemble the checked takes.')

    def recall(self):
        _,row = self.current()
        s = self.p.browser.open(row['item'])
        if not s: return
        if any(s.info[k]!=v for k,v in row['info'].items()): raise ValueError('Recording properties changed.')
        s.first,s.stop = row['first'],row['stop']
        s.show_marks()
        s.player.jump(s.first)

    def rename(self):
        i,row = self.current()
        name,ok = QInputDialog.getText(self,'Rename subclip','Name',text=row['name'])
        if ok:
            rows = self.store.rows.copy()
            rows[i] = dict(row,name=name.strip())
            self.commit(rows,i)

    def replace(self):
        i,row = self.current()
        s = self.source()
        if s.item!=row['item']: raise ValueError('Open the same recording to update this range.')
        if QMessageBox.question(self,'Update subclip','Use the current Source marks? Existing edits stay unchanged.',
                                 QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            rows = self.store.rows.copy()
            rows[i] = dict(row,first=s.first,stop=s.stop)
            self.commit(rows,i)

    def remove(self):
        i,_ = self.current()
        if QMessageBox.question(self,'Remove subclip','Remove this reference? Media and timeline edits stay in place.',
                                 QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            rows = self.store.rows.copy()
            rows.pop(i)
            self.commit(rows,i)

    def assemble(self):
        from qt_shorts import worker
        p = self.p
        p.player.pause()
        if p.source: p.source.player.pause()
        rows = [r for r in self.store.rows if r['checked']]
        frame = (p.duration*30+999)//1000 if self.mode.currentIndex()==0 else p.player.current
        video,audio = self.video.currentText(),self.audio.currentText()
        clips = subclips.assemble(rows,frame,video if video in mt.VIDEO else None,
                                  audio if audio in mt.AUDIO else None)
        if not worker(p,dict(rows=rows),'Checking stringout recordings…','subclips.py'): return
        p.model.change('stringout',clips=clips)
        p.selected = clips[0]['id']
        p.sync()
        p.player.jump(frame)
        p.note.setText(f'{len(rows)} subclips assembled at {clock(live.frame_ms(frame,p.duration))} · Undo reverses the entire edit.')
