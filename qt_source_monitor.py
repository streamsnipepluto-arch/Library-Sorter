"""Independent raw-recording transport and three-point edits for Tracks."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QPainter,QShortcut
from PySide6.QtWidgets import (QWidget,QSlider,QSizePolicy,QLabel,QComboBox,QFileDialog,
                               QVBoxLayout,QHBoxLayout)
import cut_mix
import clip_catalog as cat
from clip_logging import COLORS
import multitrack as mt
import qt_layer_live as live
from qt_cut_playback import clock


class SourceSlider(QSlider):
    def __init__(self,p):
        super().__init__(Qt.Horizontal,p)
        self.source = p
        self.setAccessibleName('Source frame')
        self.setMinimumHeight(21)

    def seek_at(self,e):
        x = min(1,max(0,(e.position().x()-5)/max(1,self.width()-11)))
        self.setValue(round(x*self.maximum()))

    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton: self.seek_at(e)

    def mouseMoveEvent(self,e):
        if e.buttons() & Qt.LeftButton: self.seek_at(e)

    def paintEvent(self,e):
        super().paintEvent(e)
        with QPainter(self) as g:
            unit = (self.width()-10)/(self.source.player.last+1)
            left = round(self.source.first*unit)
            right = round(self.source.stop*unit)
            g.fillRect(5+left,self.height()-3,max(1,right-left),3,QColor('white'))
            if self.source.item:
                log = self.source.editor.browser.logs.get(cat.key(self.source.item),{})
                color = QColor(COLORS[log.get('color','None')])
                for m in log.get('markers',[]):
                    x = 5+round((self.width()-11)*m['frame']/max(1,self.source.player.last))
                    g.fillRect(x-1,0,3,8,color)


class Source(QWidget):
    def __init__(self,editor):
        super().__init__(editor)
        self.editor,self.w,self.note = editor,editor.w,editor.note
        self.duration = 1
        self.first,self.stop = 0,1
        self.item = None
        self.setStyleSheet('QPushButton {padding:4px 7px;}')
        stack = QVBoxLayout(self)
        stack.setContentsMargins(0,0,0,0)
        top = QHBoxLayout()
        stack.addLayout(top)
        self.title = QLabel()
        self.title.setObjectName('eyebrow')
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        top.addWidget(self.title,1)
        self.time = QLabel()
        self.time.setObjectName('sub')
        top.addWidget(self.time)
        self.monitor = live.Raster()
        self.monitor.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        stack.addWidget(self.monitor,1)
        self.slider = SourceSlider(self)
        self.slider.setStyleSheet(editor.slider.styleSheet())
        self.slider.setToolTip('Drag to seek. I and O mark the range. Shift+I and Shift+O revisit the marks.')
        stack.addWidget(self.slider)
        transport = QHBoxLayout()
        stack.addLayout(transport)
        self.player = live.Player(self,transport,source=True)
        self.player.peer = editor.player
        editor.player.peer = self.player
        self.slider.valueChanged.connect(self.player.seek)
        self.bar = QWidget()
        self.bar.setStyleSheet('QPushButton,QComboBox {padding:5px 8px;}')
        line = QHBoxLayout(self.bar)
        line.setContentsMargins(0,0,0,0)
        self.w.button(line,'Mark In',lambda:self.mark(True)).setToolTip('I · Mark first included frame')
        self.w.button(line,'Mark Out',lambda:self.mark(False)).setToolTip('O · Mark last included frame')
        self.w.button(line,'Clear',self.clear_marks)
        add = lambda:editor.browser.mark_source(self)
        self.w.button(line,'+ Marker',add).setToolTip('M · Add marker   ·   Shift+M next   ·   Ctrl+Shift+M previous')
        self.w.button(line,'Log',lambda:editor.browser.log_dialog([self.item])).setToolTip('Clip notes and markers')
        for key,fn in [('M',add),('Shift+M',lambda:editor.browser.nearby(self,True)),
                       ('Ctrl+Shift+M',lambda:editor.browser.nearby(self,False))]:
            shortcut = QShortcut(key,self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda f=fn:self.w.safe(f))
        self.w.button(line,'+ Subclip',editor.selects.create).setToolTip('Save this Source range to Selects')
        self.range = QLabel()
        self.range.setObjectName('sub')
        line.addWidget(self.range)
        line.addStretch()
        self.video = QComboBox()
        self.audio = QComboBox()
        for box,tracks,title in [(self.video,mt.VIDEO,'Video'),(self.audio,mt.AUDIO,'Audio')]:
            box.setAccessibleName(title+' destination')
            box.addItems(tracks)
            box.addItem(title+' off')
            line.addWidget(box)
        self.w.button(line,'Insert',lambda:self.apply('insert'),'primary').setToolTip(
            'Make room on all tracks at the program playhead')
        self.w.button(line,'Overwrite',lambda:self.apply('overwrite')).setToolTip(
            'Replace the marked duration on the chosen tracks')
        self.w.button(line,'Close source',self.close_source)
        editor.workspace.upper.insertWidget(1,self.bar)
        for key,head in [('I',True),('O',False)]:
            shortcut = QShortcut(key,self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda h=head:self.w.safe(lambda:self.mark(h)))
            recall = QShortcut('Shift+'+key,self)
            recall.activated.connect(lambda h=head:self.player.jump(self.first if h else self.stop-1))
        self.hide()
        self.bar.hide()

    def choose(self):
        from qt_shorts import worker
        self.editor.player.pause()
        self.player.pause()
        path,_ = QFileDialog.getOpenFileName(self.editor,'Open source recording','',
                                             'Media (*.mp4 *.mov *.mkv *.avi *.wav)')
        if not path: return
        path = Path(path)
        item = cut_mix.source(path)
        info = worker(self.editor,dict(probe=item),'Reading source…','layer_render.py')
        if info: self.load(path,item,info)

    def load(self,path,item,info):
        if not 0<info['length']<=2147483647 or not (info['video'] or info['audio']):
            raise ValueError('Choose a recording with a usable duration and stream.')
        self.editor.player.pause()
        self.player.shutdown()
        self.path,self.item,self.info = path,item,info
        self.duration = info['length']
        self.data = mt.initial([dict(start=0,end=self.duration,item=item)],None)
        for video,box,tracks in [(True,self.video,mt.VIDEO),(False,self.audio,mt.AUDIO)]:
            enabled = info['video' if video else 'audio']
            box.setEnabled(enabled)
            box.setCurrentIndex(0 if enabled else len(tracks))
            if not enabled:
                self.data['clips'] = [c for c in self.data['clips'] if c['track'] not in tracks]
                self.data['clips'][0]['link'] = None
        self.player.sound.setEnabled(info['audio'])
        self.player.sound.setChecked(not info['video'])
        self.player.last = (self.duration*30-1)//1000
        self.slider.blockSignals(True)
        self.slider.setRange(0,self.duration-1)
        self.slider.setValue(0)
        self.slider.blockSignals(False)
        self.title.setToolTip(str(path))
        self.title.setTextFormat(Qt.PlainText)
        self.title.setText(('SOURCE   /   ' if info['video'] else 'AUDIO   /   ')+path.name)
        self.clear_marks()
        self.show()
        self.bar.show()
        self.editor.program_title.show()
        self.player.seek()
        self.note.setText('Mark In and Out in Source. Place the program playhead, choose tracks and insert or overwrite.')

    def position(self):
        self.time.setText(clock(self.slider.value())+' / '+clock(self.duration))

    def clear_marks(self):
        self.first,self.stop = 0,self.player.last+1
        self.show_marks()

    def mark(self,head):
        if self.item is None: return
        self.player.pause()
        index = self.player.current
        if head:
            if index>=self.stop: raise ValueError('Mark In before Out or clear the marks.')
            self.first = index
        else:
            if index<self.first: raise ValueError('Mark Out at or after In.')
            self.stop = index+1
        self.show_marks()

    def show_marks(self):
        self.range.setText(f'{clock(live.frame_ms(self.first,self.duration))} → '
                           f'{clock(live.frame_ms(self.stop-1,self.duration))}   ·   {self.stop-self.first}f')
        self.slider.update()

    def apply(self,action):
        if self.item is None: raise ValueError('Open a source first.')
        self.player.pause()
        p = self.editor
        p.player.pause()
        if cut_mix.source(self.path)!=self.item:
            raise ValueError('The source changed. Reopen it before editing.')
        at = p.player.current
        video = self.video.currentText() if self.video.currentText() in mt.VIDEO else None
        audio = self.audio.currentText() if self.audio.currentText() in mt.AUDIO else None
        clips = mt.marked_clips(self.item,self.info,self.first,self.stop,at,video,audio)
        p.model.change(action,clips=clips)
        p.selected = clips[0]['id']
        p.slider.blockSignals(True)
        p.slider.setValue(live.frame_ms(at,p.data['duration']))
        p.slider.blockSignals(False)
        p.sync()
        p.note.setText(f'{action.title()} · {self.stop-self.first} frames at {clock(p.slider.value())} · '
                       'Undo reverses the entire edit.')

    def close_source(self):
        self.player.shutdown()
        self.monitor.layers = ()
        self.item = None
        self.player.snapshot = None
        self.bar.hide()
        self.hide()
        self.editor.program_title.hide()
