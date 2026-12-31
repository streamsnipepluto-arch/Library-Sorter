"""Single linked storyline with ripple edits and local revision history."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QPainter,QShortcut
from PySide6.QtWidgets import (QCheckBox,QComboBox,QFileDialog,QHBoxLayout,QLabel,
                               QMessageBox,QSpinBox)
import cut_projects
import cut_playback
import nle_export
import nonlinear
import qt_audio_review
import qt_media
from qt_cut_playback import Preview,clock
from qt_visual_timeline import Waveform
import rough_cut
import transcript_library


class Track(Waveform):
    margin = 65

    def __init__(self,p):
        super().__init__(p)
        self.p,self.model = p,p.model
        self.wave = self.process = self.drag = self.mark = None
        self.zoom,self.left = 1,0
        self.setFixedHeight(112)
        self.setAccessibleName('Linked video and audio sequence')
        self.setCursor(Qt.CrossCursor)

    def follow(self,ms):
        self.span = max(1,self.model.edges[-1]//self.zoom)
        if not self.left<=ms<self.left+self.span:
            self.left = max(0,min(ms-self.span//3,self.model.edges[-1]-self.span))
        self.p.select(self.model.at(ms))
        self.update()

    def scale(self,factor):
        self.zoom = max(1,min(128,self.zoom*factor,self.model.edges[-1]//500))
        self.left = -self.model.edges[-1]
        self.follow(self.p.pos)

    def x(self,ms):
        return self.margin+round((ms-self.left)*(self.width()-self.margin)/self.span)

    def time(self,x,snap=False):
        scale = self.span/max(1,self.width()-self.margin)
        ms = min(self.model.edges[-1],max(0,self.left+round((x-self.margin)*scale)))
        return self.model.snap(ms,round(scale*10)) if snap and self.p.snap.isChecked() else ms

    def mousePressEvent(self,event):
        x,y = event.position().toTuple()
        if event.button()!=Qt.LeftButton or x<self.margin: return
        self.p.pause()
        self.drag = (x,None if y<26 else self.model.at(self.time(x)))

    def mouseMoveEvent(self,event):
        if self.drag is None: return
        x = event.position().x()
        if self.drag[1] is None: self.p.seek(self.time(x))
        else:
            self.mark = self.time(x,True)
            self.update()

    def mouseReleaseEvent(self,event):
        if self.drag is None: return
        start,i = self.drag
        self.drag = self.mark = None
        self.update()
        x = event.position().x()
        if not self.rect().contains(event.position().toPoint()) or x<self.margin: return
        if i is None or abs(start-x)<5: self.p.seek(self.time(x))
        else: self.p.w.safe(lambda:self.p.move_clip(i,self.time(x,True)))

    def paintEvent(self,event):
        g = QPainter(self)
        try:
            g.fillRect(self.rect(),QColor('#121214'))
            g.setPen(QColor('#d5d5d9'))
            g.drawText(6,16,f'{self.zoom:g}×')
            g.drawText(6,51,'V1')
            g.drawText(6,93,'A1  ↗')
            g.setClipRect(self.margin,0,self.width()-self.margin,self.height())
            for n in range(6):
                ms = self.left+self.span*n//6
                g.drawText(self.x(ms)+3,16,clock(ms))
            for i in range(self.model.at(self.left),len(self.model.items)):
                a,b = self.model.edges[i:i+2]
                if a>=self.left+self.span: break
                x = max(self.margin,self.x(a))
                width = max(1,min(self.width(),self.x(b))-x-2)
                shot = self.model.shots[self.model.items[i][0]]
                title = shot.clip.path.name if shot.clip else shot.reason
                active = i==self.p.index
                g.fillRect(x,25,width,39,QColor('#eeeeef' if active else '#38383c'))
                g.fillRect(x,67,width,40,QColor('#46464c' if active else '#242426'))
                if width>36:
                    g.setPen(QColor('#151516' if active else '#eeeeef'))
                    g.drawText(x+6,50,g.fontMetrics().elidedText(title,Qt.ElideMiddle,width-12))
            if self.wave:
                step = self.wave['width']/48
                for i,v in enumerate(self.wave['peaks']):
                    h = max(1,round(v*19/32768))
                    x = self.x(i*step)
                    g.fillRect(x,87-h,max(1,self.x((i+1)*step)-x),2*h,QColor('#cacacf'))
            else:
                g.setPen(QColor('#dddddf'))
                g.drawText(self.margin+8,92,'Analyzing…' if self.process else 'Linked audio    /    Choose Waveform to inspect peaks')
            for ms,width in [(self.p.pos,2),(self.mark,4)]:
                if ms is not None: g.fillRect(min(self.width()-width,self.x(ms)),0,width,109,QColor('white'))
        finally: g.end()


class Editor(Preview):
    def __init__(self,w,parent,state,rev):
        self.state = state
        self.model = m = nonlinear.Sequence(rough_cut.shots(transcript_library.assembly(state)),state.fps)
        self.history = nonlinear.History(w.directory,rev)
        versions = self.history.list()
        self.latest = self.version = versions[0][0] if versions else 0
        m.set(self.history.read(m,self.version))
        self.saved = m.items
        parts,mix = m.build(state.mix)
        super().__init__(w,parent,state.bundle,parts,0,mix)
        self.setObjectName('sequenceEditor')
        self.setWindowTitle(f'Berserk Studios   /   {rev.name}   /   Rough cut #{rev.number}')
        self.resize(min(1190,w.width()-30),min(810,w.height()-40))
        self.heading.setText('Sequence editor')
        self.source.setMaximumWidth(430)
        self.mix_tools.hide()
        self.captions.hide()
        self.strip.hide()
        self.slider.setStyleSheet("QSlider::groove:horizontal {height:3px;background:#38383c;} QSlider::sub-page:horizontal {background:white;} QSlider::handle:horizontal {background:white;width:10px;margin:-4px 0;}")
        index = self.layout().indexOf(self.strip)
        tools = QHBoxLayout()
        self.layout().insertLayout(index,tools)
        self.timeline = t = Track(self)
        self.layout().insertWidget(index+1,t)
        options = QHBoxLayout()
        self.layout().insertLayout(index+2,options)
        self.index = None
        self.snap = QCheckBox('Snap')
        self.snap.setChecked(True)
        self.snap.setToolTip('Snap drops to nearby edits within 10 pixels.')
        self.versions = QComboBox()
        self.versions.setMinimumContentsLength(23)
        self.versions.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        tools.addWidget(self.versions)
        self.populate()
        w.button(tools,'Load',self.load)
        self.undo = w.button(tools,'Undo',self.replay)
        self.redo = w.button(tools,'Redo',lambda:self.replay(True))
        tools.addStretch()
        t.scan = w.button(tools,'Waveform',t.analyze)
        w.button(tools,'−',lambda:t.scale(.5))
        w.button(tools,'+',lambda:t.scale(2))
        tools.addWidget(self.snap)
        w.button(tools,'Save version',self.save,'primary')
        import qt_layers
        w.button(tools,'Tracks…',lambda:qt_layers.show(self,rev))
        self.info = QLabel()
        options.addWidget(self.info)
        def field(text):
            options.addWidget(QLabel(text))
            spin = QSpinBox()
            spin.setSuffix(' ms')
            spin.setAccessibleName('Shot '+text)
            options.addWidget(spin)
            return spin
        self.start,self.end = field('In'),field('Out')
        w.button(options,'Trim',self.trim)
        w.button(options,'Split',self.split)
        w.button(options,'Ripple delete',self.remove)
        options.addStretch()
        w.button(options,'Export WAV…',self.export_mix)
        w.button(options,'Export timeline…',self.export)
        for key,fn in [('Ctrl+Z',self.replay),('Ctrl+Y',lambda:self.replay(True)),('Ctrl+S',self.save),('Ctrl+B',self.split)]:
            shortcut = QShortcut(key,self)
            shortcut.activated.connect(lambda f=fn:w.safe(f))
        self.finished.connect(lambda *_:t.invalidate())
        self.refresh(0)
        self.status.setText('Drag to insert a linked clip. In and Out are relative to its original shot. Trim and delete close the gap.')

    def populate(self):
        self.versions.clear()
        for n,parent,date in self.history.list():
            self.versions.addItem(f'V{n}   ·   {date}',n)
            self.versions.setItemData(self.versions.count()-1,f'Based on V{parent}',Qt.ToolTipRole)
        self.versions.addItem('Original rough cut',0)
        self.versions.setCurrentIndex(self.versions.findData(self.version))

    def select(self,i):
        if self.index==i: return
        self.index = i
        k,a,b = self.model.items[i]
        self.info.setText(f'Clip {i+1} / {len(self.model.items)}')
        for spin,value in [(self.start,a),(self.end,b)]:
            spin.setRange(0,self.model.base[k][2])
            spin.setValue(value)

    def refresh(self,at):
        self.pause()
        self.timeline.invalidate()
        self.stop('decoder')
        self.pending = self.sent = None
        self.shot = -1
        self.silent.clear()
        parts,self.mix = self.model.build(self.state.mix)
        self.seq = self.audio_seq = cut_playback.Sequence(self.state.bundle,parts,keep_cuts=True)
        self.strip.parts = self.strip.cuts = parts
        self.slider.blockSignals(True)
        self.slider.setMaximum(self.seq.duration)
        self.slider.blockSignals(False)
        self.undo.setEnabled(bool(self.model.undo))
        self.redo.setEnabled(bool(self.model.redo))
        self.index = None
        self.seek(min(at,self.seq.duration-1))
        self.status.setText(f'Based on V{self.version}   /   '+('Unsaved edits' if self.saved!=self.model.items else 'No unsaved edits'))

    def split(self):
        self.model.split(self.pos)
        self.refresh(self.pos)

    def move_clip(self,i,ms):
        self.refresh(self.model.move(i,ms))

    def trim(self):
        self.model.trim(self.index,self.start.value(),self.end.value())
        self.refresh(self.model.edges[self.index])

    def remove(self):
        self.model.splice(self.index)
        self.refresh(self.model.edges[self.index])

    def replay(self,forward=False):
        self.model.replay(forward)
        self.refresh(self.pos)

    def save(self):
        self.pause()
        self.version = self.latest = self.history.save(self.model,self.version,self.latest)
        self.saved = self.model.items
        self.populate()
        self.status.setText(f'Saved sequence V{self.version}. The rough cut is unchanged.')

    def load(self):
        version = self.versions.currentData()
        if self.saved!=self.model.items and not self.w.confirm('Load version?','Discard the unsaved sequence changes?'): return
        self.model.set(self.history.read(self.model,version))
        self.model.undo.clear()
        self.model.redo.clear()
        self.saved = self.model.items
        self.version = version
        self.refresh(0)

    def reject(self):
        self.pause()
        if self.saved!=self.model.items:
            answer = QMessageBox.question(self,'Unsaved sequence','Save as a new sequence version?',
                QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
            if answer==QMessageBox.Cancel: return
            if answer==QMessageBox.Save:
                self.w.safe(self.save)
                if self.saved!=self.model.items: return
        super().reject()

    def export(self):
        from qt_camera_angles import background
        self.pause()
        suffix = self.state.suffix
        path,_ = QFileDialog.getSaveFileName(self,'New timeline','Sequence'+suffix,
                      f'Timeline (*{suffix})',options=QFileDialog.DontConfirmOverwrite)
        if not path: return
        if not path.lower().endswith(suffix): path += suffix
        parts,_ = self.model.build(self.state.mix)
        data = background(self,lambda p,c:rough_cut.prepare(self.state.bundle,parts,
                    nle_export.RATES[self.state.fps],suffix,p,c,keep_cuts=True))
        if data is None: return
        rough_cut.write(Path(path),data)
        self.status.setText('Timeline exported with camera audio. Export WAV separately for the master mix.')


def show(w,parent,rev,note):
    if not rev: return
    for name in ('av','Pillow'):
        if not qt_audio_review.install(w,parent,note,name,'sequence playback',qt_media.PACKAGES[name]): return
    box = Editor(w,parent,cut_projects.load(w.directory,rev),rev)
    box.open()
    return box
