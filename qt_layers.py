"""Berserk Studios multitrack editor, scoped to a fixed sequence version."""
import base64
import json
from pathlib import Path
import tempfile
from uuid import uuid4
from PySide6.QtCore import Qt,QProcess,QTimer,QUrl
from PySide6.QtGui import QColor,QPainter,QPixmap,QDesktopServices,QShortcut
from PySide6.QtWidgets import (QDialog,QLabel,QVBoxLayout,QComboBox,QSpinBox,QMessageBox,
                               QWidget,QSizePolicy,QFileDialog,QInputDialog,QSlider)
import berserk_brand as brand
import cut_mix
import multitrack as mt
import qt_media
from qt_cut_playback import clock
from qt_tools import row,label,panel


class Tracks(QWidget):
    left = 153
    step = 21
    def __init__(self,p):
        super().__init__(p)
        self.p = p
        self.drag = None
        self.setFixedHeight(25+12*self.step)
        self.setToolTip('L locks edits. H hides video. M mutes audio. S solos audio. Drag clips to move.')
        self.setAccessibleName('Four video and eight audio tracks')

    def x(self,t):
        return self.left+round(t*(self.width()-self.left)/self.p.duration)

    def ms(self,x):
        return max(0,min(self.p.duration-1,round((x-self.left)*self.p.duration/max(1,self.width()-self.left))))

    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton: return
        p = self.p
        x,y = e.position().toTuple()
        i = int((y-25)//self.step)
        if i<0:
            p.slider.setValue(self.ms(x))
            return
        t = mt.TRACKS[i]
        if x<self.left:
            if x<42: p.track.setCurrentText(t)
            elif x<108 or t in mt.AUDIO:
                action = 'locked' if x<75 else 'muted' if x<108 else 'solo'
                p.w.safe(lambda:p.change(action,track=t))
            return
        at = self.ms(x)
        c = next((c for c in p.data['clips'] if c['track']==t and c['start']<=at<c['start']+c['length']),None)
        p.selected = c['id'] if c else None
        p.slider.setValue(at)
        p.sync()
        p.track.setCurrentText(t)
        if c: self.drag = (c,at,x,i)

    def mouseReleaseEvent(self,e):
        if not self.drag: return
        c,at,x,i = self.drag
        self.drag = None
        xx,yy = e.position().toTuple()
        j = int((yy-25)//self.step)
        if not 0<=j<12 or not self.left<=xx<self.width() or (i==j and abs(xx-x)<4): return
        pos = max(0,min(self.p.duration-c['length'],c['start']+self.ms(xx)-at))
        self.p.w.safe(lambda:self.p.change('move',track=mt.TRACKS[j],start=pos))

    def paintEvent(self,event):
        p = self.p
        g = QPainter(self)
        try:
            g.fillRect(self.rect(),QColor('#111113'))
            g.setPen(QColor('#c5c5ca'))
            for i in range(6):
                at = p.duration*i//6
                g.drawText(self.x(at),16,clock(at))
            for j,t in enumerate(mt.TRACKS):
                y = 25+j*self.step
                g.fillRect(0,y,self.width(),self.step-1,QColor('#202022' if j%2 else '#19191b'))
                g.setPen(QColor('white'))
                g.drawText(9,y+15,t)
                for x,k,s in [(42,'locked','L'),(75,'muted','H' if t in mt.VIDEO else 'M'),(108,'solo','S')]:
                    if k=='solo' and t in mt.VIDEO: continue
                    on = t in p.data[k]
                    if on: g.fillRect(x,y,30,19,QColor('white'))
                    g.setPen(QColor('#111111' if on else '#bebec3'))
                    g.drawText(x+10,y+15,s)
            for c in p.data['clips']:
                t = c['track']
                y = 25+mt.TRACKS.index(t)*self.step
                x = self.x(c['start'])
                w = max(1,self.x(c['start']+c['length'])-x-1)
                active = p.selected==c['id']
                color = '#f1f1f1' if active else '#373739' if not mt.enabled(p.data,t) else '#626269' if t in mt.VIDEO else '#494950'
                g.fillRect(x,y,w,19,QColor(color))
                if w>26:
                    g.setPen(QColor('black' if active else 'white'))
                    g.drawText(x+4,y+15,g.fontMetrics().elidedText(('=  ' if c['link'] else '')+name(c),Qt.ElideMiddle,w-8))
            g.fillRect(self.x(p.slider.value()),19,2,self.height(),QColor('#ffffff'))
        finally: g.end()


def name(c):
    return Path(c['item']['rel']).name if c['item'] else 'Master mix'


class Layers(QDialog):
    def __init__(self,parent,rev,version,base):
        super().__init__(parent)
        w = self.w = parent.w
        self.store = mt.Store(w.directory,rev,version)
        self.base = base
        self.latest = self.version = self.store.latest()
        self.model = mt.Layers(self.store.read(self.latest) if self.latest else base)
        self.saved = self.data
        self.duration = self.data['duration']
        self.selected = self.proc = None
        self.preview_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.setWindowTitle(f'Berserk Studios   /   {rev.name}   /   Sequence V{version}')
        self.resize(min(w.width()-30,1190),min(w.height()-40,825))
        body = QVBoxLayout(self)
        top = row(body)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(43,43,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        top.addWidget(logo)
        label(top,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
        label(top,'Track editor','title').setWordWrap(False)
        top.addStretch()
        self.badge = label(top,'','eyebrow')
        w.button(top,'History',self.load)
        w.button(top,'Save layers',self.save,'primary')
        w.button(top,'Close',self.reject)
        middle = row(body)
        body.setStretchFactor(middle,1)
        self.monitor = QLabel()
        self.monitor.setAlignment(Qt.AlignCenter)
        self.monitor.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.monitor.setStyleSheet('background:black;color:white')
        middle.addWidget(self.monitor,3)
        props = panel(middle,2)
        self.title = label(props,'','brand')
        self.title.setWordWrap(False)
        place = row(props)
        self.track = QComboBox()
        self.track.addItems(mt.TRACKS)
        self.track.setCurrentText('V2')
        place.addWidget(self.track)
        def spin(line,title,lo,hi):
            label(line,title).setWordWrap(False)
            field = QSpinBox()
            field.setAccessibleName(title)
            field.setRange(lo,hi)
            line.addWidget(field)
            return field
        self.at = spin(place,'Start ms',0,self.duration-1)
        w.button(place,'Move',lambda:self.change('move',track=self.track.currentText(),start=self.at.value()))
        style = row(props)
        self.opacity = spin(style,'Opacity %',0,100)
        self.size_box = spin(style,'Size %',1,100)
        self.gain = spin(style,'dB',-60,12)
        loc = row(props)
        self.xx = spin(loc,'X %',0,100)
        self.yy = spin(loc,'Y %',0,100)
        w.button(loc,'Apply',self.apply_style,'primary')
        edits = row(props)
        self.link = w.button(edits,'Link',self.pair)
        w.button(edits,'Split',lambda:self.change('split',at=self.slider.value()))
        w.button(edits,'Remove',lambda:self.change('remove'))
        line = row(body)
        self.time = label(line,'','brand')
        self.time.setWordWrap(False)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0,self.duration-1)
        self.slider.setAccessibleName('Layer playhead')
        self.slider.setStyleSheet('QSlider::groove:horizontal {height:3px;background:#333;} QSlider::sub-page:horizontal {background:white;} QSlider::handle:horizontal {background:white;width:9px;margin:-4px 0;}')
        line.addWidget(self.slider,1)
        w.button(line,'Preview 5 s',lambda:self.output(True))
        self.tracks = Tracks(self)
        body.addWidget(self.tracks)
        bar = row(body)
        self.undo = w.button(bar,'Undo',self.replay)
        self.redo = w.button(bar,'Redo',lambda:self.replay(True))
        w.button(bar,'Add media…',self.add)
        label(bar,'L Lock    H Hide    M Mute    S Solo','sub').setWordWrap(False)
        bar.addStretch()
        w.button(bar,'Export MP4…',lambda:self.output(False),'primary')
        self.note = label(body,'Choose a destination track, position the playhead and add video or WAV. Drag a clip to move it.','sub')
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.frame)
        self.slider.valueChanged.connect(self.seek)
        for key,fn in [('Ctrl+Z',self.replay),('Ctrl+Y',lambda:self.replay(True)),('Ctrl+S',self.save)]:
            QShortcut(key,self).activated.connect(lambda f=fn:w.safe(f))
        self.finished.connect(self.shutdown)
        self.finished.connect(self.deleteLater)
        self.sync()

    @property
    def data(self): return self.model.data

    def stop(self):
        if self.proc:
            p,self.proc = self.proc,None
            p.kill()
            p.waitForFinished(500)
            p.deleteLater()

    def shutdown(self):
        self.timer.stop()
        self.stop()
        self.preview_dir.cleanup()

    def seek(self):
        self.time.setText(clock(self.slider.value())+'   /   '+clock(self.duration))
        self.tracks.update()
        self.timer.start(160)
        self.monitor.setText('Loading frame…')

    def frame(self):
        self.stop()
        at = self.slider.value()
        data = self.data
        proc = self.proc = QProcess(self)
        proc.setStandardErrorFile(QProcess.nullDevice())
        def finish(*_):
            if self.proc is not proc: return
            self.proc = None
            proc.deleteLater()
            if self.data is not data or self.slider.value()!=at: return
            try:
                result = json.loads(bytes(proc.readAllStandardOutput()))
                image = QPixmap()
                if not image.loadFromData(base64.b64decode(result['image'])): raise ValueError()
                self.monitor.setPixmap(image.scaled(self.monitor.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
            except (ValueError,KeyError):
                self.monitor.setText('Frame unavailable · Check source media')
        proc.finished.connect(finish)
        proc.errorOccurred.connect(finish)
        proc.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'layer_render.py')])
        proc.write(json.dumps(dict(data=data,frame=at)).encode()+b'\n')
        proc.closeWriteChannel()

    def sync(self):
        c = mt.find(self.data,self.selected)
        self.badge.setText(f'LAYERS {self.version}'+('   ·   UNSAVED' if self.data!=self.saved else ''))
        self.title.setText(self.title.fontMetrics().elidedText(name(c),Qt.ElideMiddle,320) if c else 'Select a clip')
        self.undo.setEnabled(bool(self.model.undo))
        self.redo.setEnabled(bool(self.model.redo))
        self.link.setText('Unlink' if c and c['link'] else 'Link')
        for field,k in [(self.at,'start'),(self.xx,'x'),(self.yy,'y'),(self.opacity,'opacity'),(self.size_box,'size'),(self.gain,'gain')]:
            if c: field.setValue(c[k])
            field.setEnabled(bool(c and (k=='start' or (k=='gain')==(c['track'] in mt.AUDIO))))
        if c: self.track.setCurrentText(c['track'])
        self.seek()

    def change(self,action,**kw):
        self.model.change(action,self.selected,**kw)
        if action=='add': self.selected = kw['clips'][0]['id']
        self.sync()

    def replay(self,redo=False):
        self.model.replay(redo)
        self.sync()

    def apply_style(self):
        self.change('style',opacity=self.opacity.value(),size=self.size_box.value(),
                    x=self.xx.value(),y=self.yy.value(),gain=self.gain.value())

    def pair(self):
        c = mt.find(self.data,self.selected)
        if not c: raise ValueError('Choose a clip.')
        if c['link']: return self.change('link')
        options = {o['track']+'   '+name(o):o['id'] for o in self.data['clips'] if not o['link'] and
                   o['track'][0]!=c['track'][0] and (o['start'],o['length'])==(c['start'],c['length'])}
        if not options: raise ValueError('Align an unlinked audio and video clip with equal start and length.')
        key,ok = QInputDialog.getItem(self,'Link','Partner',list(options),0,False)
        if ok: self.change('link',other=options[key])

    def add(self):
        from qt_shorts import worker
        path,_ = QFileDialog.getOpenFileName(self,'Select local recording','','Media (*.mp4 *.mov *.mkv *.avi *.wav)')
        if not path: return
        item = cut_mix.source(Path(path))
        info = worker(self,dict(probe=item),'Checking media…','layer_render.py')
        if not info: return
        t = self.track.currentText()
        at = self.slider.value()
        if not info['video' if t in mt.VIDEO else 'audio']: raise ValueError('Choose a compatible track.')
        if info['length']<34: raise ValueError('No usable media duration.')
        trim,ok = QInputDialog.getInt(self,'Place media','Source in (ms)',0,0,info['length']-34)
        if not ok: return
        limit = min(info['length']-trim,self.duration-at)
        if limit<34: raise ValueError('Move the playhead earlier.')
        length,ok = QInputDialog.getInt(self,'Place media','Duration (ms)',limit,34,limit)
        if not ok: return
        self.change('add',clips=[mt.clip(t,at,length,item,trim)])

    def save(self):
        self.version = self.latest = self.store.save(self.data,self.version,self.latest)
        self.saved = self.data
        self.sync()
        self.note.setText('Layer version saved locally.')

    def load(self):
        n,ok = QInputDialog.getInt(self,'Layer history','Version (0 opens the source sequence)',self.version,0,self.latest)
        if not ok or (self.saved!=self.data and not self.w.confirm('Load layers?','Discard unsaved layer changes?')): return
        self.model = mt.Layers(self.store.read(n) if n else self.base)
        self.version,self.saved,self.selected = n,self.data,None
        self.sync()

    def reject(self):
        if self.saved!=self.data:
            choice = QMessageBox.question(self,'Unsaved layers','Save a new layer version?',
                QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
            if choice==QMessageBox.Cancel: return
            if choice==QMessageBox.Save:
                self.w.safe(self.save)
                if self.saved!=self.data: return
        super().reject()

    def output(self,preview):
        from qt_shorts import worker
        import short_render,sorter
        req = dict(data=self.data)
        if preview:
            req['preview'] = self.slider.value()
            path = Path(self.preview_dir.name)/(uuid4().hex+'.mp4')
        else:
            choice,_ = QFileDialog.getSaveFileName(self,'Export layers','Layers.mp4','MP4 (*.mp4)',options=QFileDialog.DontConfirmOverwrite)
            if not choice: return
            path = Path(choice if choice.lower().endswith('.mp4') else choice+'.mp4')
            sorter.ensure(path.parent)
            if path.exists(): raise ValueError('Choose a new file name.')
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp)/'render.mp4'
            result = worker(self,dict(req,staged=str(staged)),'Rendering tracks…','layer_render.py')
            if not result: return
            short_render.publish(staged,path)
        if preview and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            raise ValueError('No MP4 player available.')
        self.note.setText(('Preview opened' if preview else 'Exported '+path.name)+
                          (' · Audio clipped. Reduce levels.' if result['peaks'] else ''))


def show(p,rev):
    p.pause()
    if p.saved!=p.model.items:
        if not p.w.confirm('Save sequence?','Save a sequence version before opening its track editor?'): return
        p.save()
    base = mt.initial(p.seq.rows,p.mix)
    box = Layers(p,rev,p.version,base)
    box.open()
    return box
