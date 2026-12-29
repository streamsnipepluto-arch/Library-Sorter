"""Local multicamera review using isolated decoders and one transport clock."""
import json
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QColor,QPainter,QShortcut
from PySide6.QtWidgets import (QApplication,QComboBox,QDialog,QGridLayout,QLabel,
    QPushButton,QSizePolicy,QSpinBox,QVBoxLayout,QWidget)

import audio_review
import multicam
import qt_media
from qt_footage import picture,timecode
from qt_tools import row,label


class Lanes(QWidget):
    margin = 195

    def __init__(self,view):
        super().__init__()
        self.v = view
        self.setMinimumHeight(60)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self,event):
        v = self.v
        p = QPainter(self)
        p.fillRect(self.rect(),QColor('#101010'))
        scale = (self.width()-self.margin-2)/max(1,v.end-v.origin)
        for lane,(i,start) in enumerate(v.rows):
            y = lane*29
            selected = lane==v.track.currentIndex()
            p.setPen(Qt.white if selected else QColor('#bbbbbb'))
            name = p.fontMetrics().elidedText(v.names[i],Qt.ElideMiddle,self.margin-12)
            p.drawText(5,y+19,name)
            x = self.margin+round((start-v.origin)*scale)
            size = max(2,round(v.durations[i]*scale))
            p.fillRect(x,y+2,size,25,QColor('#ededed' if selected else '#454545'))
            p.setPen(Qt.black if selected else Qt.white)
            wave = v.waves[i]
            span = min(120000,v.durations[i])*scale
            for j,value in enumerate(wave):
                px = x+int(j*span/len(wave))
                h = round(value*.11)
                p.drawLine(px,y+14-h,px,y+14+h)
        p.fillRect(self.margin+round(v.pos*scale),0,2,self.height(),QColor('#ffa56a'))

    def mousePressEvent(self,event):
        if not self.v.rows: return
        self.v.track.setCurrentIndex(min(len(self.v.rows)-1,int(event.position().y()/29)))
        x = event.position().x()-self.margin
        if x>=0: self.v.seek(round(x*(self.v.end-self.v.origin)/max(1,self.width()-self.margin-2)))


class Production(QDialog):
    def __init__(self,browser,items):
        super().__init__(browser)
        self.browser = browser
        self.items = items
        self.names = [f"{i+1:02}  {Path(item['rel']).name}" for i,item in enumerate(items)]
        self.setWindowTitle('Berserk Studios   /   Production timeline')
        self.resize(1180,760)
        self.setMinimumWidth(820)
        self.rows,self.groups,self.durations = [],[],[]
        self.generation = 0
        self.waves = [[] for _ in items]
        self.origin = self.end = self.pos = 0
        self.decoder = self.matcher = self.player = None
        self.busy = False
        self.pending = None
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.timers = {}
        layout = QVBoxLayout(self)
        top = row(layout)
        label(top,'Production timeline','title')
        self.group = QComboBox()
        self.group.currentIndexChanged.connect(self.choose)
        top.addWidget(self.group,1)
        def button(line,title,fn):
            btn = browser.w.button(line,title,fn)
            btn.setAutoDefault(False)
            return btn
        self.auto = button(top,'Group by audio',self.match)
        self.reset = button(top,'Reset all',self.restore)
        button(top,'Close',self.accept)
        self.grid = QGridLayout()
        layout.addLayout(self.grid,1)
        self.panes,self.badges = [],[]
        for name in self.names:
            pane = QLabel(name)
            pane.setTextFormat(Qt.PlainText)
            pane.setAlignment(Qt.AlignCenter)
            pane.setStyleSheet('background:#050505;color:#aaaaaa')
            pane.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
            self.panes.append(pane)
            badge = QLabel(pane)
            badge.setTextFormat(Qt.PlainText)
            badge.setStyleSheet('background:rgba(0,0,0,190);color:white;padding:3px 7px')
            badge.move(5,5)
            self.badges.append(badge)
            pane.hide()
        self.status = label(layout,'Opening recordings…','guide')
        playbar = row(layout)
        self.play = button(playbar,'Play',self.toggle)
        self.time = label(playbar,'')
        playbar.addStretch()
        self.listen = QComboBox()
        self.listen.activated.connect(self.monitor)
        playbar.addWidget(self.listen)
        button(playbar,'Copy group timing',self.copy)
        self.lanes = Lanes(self)
        layout.addWidget(self.lanes)
        edit = row(layout)
        self.track = QComboBox()
        self.track.currentIndexChanged.connect(self.select)
        edit.addWidget(self.track,1)
        for picker in (self.track,self.listen,self.group):
            picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            picker.setMinimumContentsLength(14)
        label(edit,'Start relative to track one')
        self.shift = QSpinBox()
        self.shift.setRange(-3600000,3600000)
        self.shift.setSuffix(' ms')
        self.shift.setKeyboardTracking(False)
        self.shift.valueChanged.connect(self.move_track)
        edit.addWidget(self.shift)
        self.adjust = button(edit,'Set start at playhead',self.place)
        QShortcut('Space',self,activated=self.toggle)
        self.finished.connect(self.shutdown)
        self.enable(False)
        self.launch('decoder','footage_worker',dict(items=items,positions=[None]*len(items)))

    def enable(self,ready):
        for w in (self.auto,self.reset,self.play,self.track,self.group,self.listen,self.lanes):
            w.setEnabled(ready)
        self.adjust.setEnabled(ready and self.track.currentIndex()>0)
        self.shift.setEnabled(self.adjust.isEnabled())

    def launch(self,key,script,req):
        p = QProcess(self)
        setattr(self,key,p)
        timer = QTimer(p)
        self.timers[key] = timer
        timer.setSingleShot(True)
        timer.timeout.connect(lambda:self.failed(key,p,'Worker timed out.'))
        timer.start(90000 if key=='matcher' else 30000)
        p.setStandardErrorFile(QProcess.nullDevice())
        p.readyReadStandardOutput.connect(lambda:self.read(key,p))
        p.finished.connect(lambda *_:self.failed(key,p,'Worker stopped. Check the recordings.'))
        p.errorOccurred.connect(lambda *_:self.failed(key,p,'Could not run media worker.'))
        p.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/(script+'.py'))])
        p.write(json.dumps(req).encode()+b'\n')

    def kill(self,key):
        p = getattr(self,key)
        setattr(self,key,None)
        if p:
            self.timers.pop(key).stop()
            p.kill()
            p.waitForFinished(500)
            p.deleteLater()

    def shutdown(self):
        self.pause()
        self.kill('matcher')
        self.kill('decoder')

    def failed(self,key,p,message):
        if p is not getattr(self,key): return
        if key=='decoder':
            self.shutdown()
            self.enable(False)
            for pane in self.panes: pane.clear()
        elif key=='matcher': self.finish_match()
        else:
            self.pause()
            self.listen.setCurrentIndex(0)
        self.status.setText(message)

    def read(self,key,p):
        while p is getattr(self,key) and p.canReadLine():
            data = json.loads(bytes(p.readLine()))
            if 'error' in data: return self.failed(key,p,data['error'])
            if key=='matcher':
                if 'progress' in data:
                    self.timers[key].start(90000)
                    self.status.setText(data['progress'])
                else:
                    self.finish_match()
                    self.waves = data['waves']
                    self.populate(data['groups'])
                    self.status.setText('Review matches by ear. Single tracks have no accepted match. Waveforms show up to 120 seconds.')
            elif key=='player':
                if 'done' in data: self.seek(self.end-self.origin)
                else:
                    self.timers[key].start(10000)
                    self.display(data['position'])
            else:
                self.timers[key].stop()
                if not self.durations:
                    self.durations = data['durations']
                    if min(self.durations)<=0: return self.failed(key,p,'A track has no duration. Reopen without it.')
                    self.enable(True)
                    self.restore()
                else:
                    self.busy = False
                    if self.sent_group==self.generation:
                        for i,frame in enumerate(data['pictures']):
                            pane = self.panes[i]
                            badge = self.badges[i]
                            badge.setVisible(bool(frame and 'jpeg' in frame))
                            if not frame: pane.setText(self.names[i]+' · Outside recording')
                            elif 'jpeg' not in frame: pane.setText(self.names[i]+' · WAV · '+timecode(round(frame['at']*1000)))
                            else:
                                name = badge.fontMetrics().elidedText(self.names[i],Qt.ElideMiddle,max(40,pane.width()-120))
                                badge.setText(name+'   '+timecode(round(frame['at']*1000)))
                                badge.adjustSize()
                                pix = picture(frame['jpeg'])
                                pane.setPixmap(pix.scaled(pane.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
                    self.pump()

    def restore(self):
        self.populate([[[i,0] for i in range(len(self.items))]])
        self.status.setText('All starts at zero. Group by audio or set track starts manually.')

    def populate(self,groups):
        self.groups = groups
        self.group.blockSignals(True)
        self.group.clear()
        for i,group in enumerate(groups):
            self.group.addItem(f'Group {i+1}  ·  {len(group)} tracks  /  '+self.names[group[0][0]])
        self.group.blockSignals(False)
        self.choose(0)

    def choose(self,index):
        if index<0: return
        self.pause()
        self.rows = self.groups[index]
        self.listen.clear()
        self.listen.addItem('Mute')
        self.track.clear()
        for pane in self.panes:
            self.grid.removeWidget(pane)
            pane.hide()
        cols = 1 if len(self.rows)==1 else 2 if len(self.rows)<=4 else 3
        for lane,(i,start) in enumerate(self.rows):
            pane = self.panes[i]
            self.badges[i].hide()
            pane.setText(self.names[i])
            pane.setToolTip(self.items[i]['rel'])
            self.grid.addWidget(pane,lane//cols,lane%cols)
            pane.show()
            self.listen.addItem('Listen · '+self.names[i],i)
            self.track.addItem(self.names[i])
        self.lanes.setFixedHeight(len(self.rows)*29)
        self.retime(0)

    def select(self,index):
        if index<0: return
        self.shift.blockSignals(True)
        self.shift.setValue(self.rows[index][1])
        self.shift.blockSignals(False)
        self.shift.setEnabled(index>0)
        self.adjust.setEnabled(index>0)
        self.lanes.update()

    def place(self):
        self.shift.setValue(self.origin+self.pos)

    def move_track(self,value):
        index = self.track.currentIndex()
        if index<=0: return
        self.rows[index][1] = value
        self.retime(self.origin+self.pos)

    def retime(self,instant):
        self.generation += 1
        self.origin,self.end = multicam.bounds(self.rows,self.durations)
        self.seek(instant-self.origin)

    def match(self):
        if self.matcher:
            self.finish_match()
            self.status.setText('Cancelled. Previous timing retained.')
            return
        self.pause()
        if not self.browser.audio.install('numpy','audio sync'):
            self.status.setText('Audio grouping needs NumPy. Manual timing is available.')
            return
        self.enable(False)
        self.auto.setEnabled(True)
        self.auto.setText('Cancel grouping')
        self.status.setText('Reading recordings…')
        self.launch('matcher','multicam',self.items)

    def finish_match(self):
        self.kill('matcher')
        self.auto.setText('Group by audio')
        self.enable(True)

    def copy(self):
        if not self.rows or not self.decoder: return
        lines = ['Track\tVolume\tPath\tStart relative to first (ms)\tTimeline start (ms)\tDuration (ms)']
        for i,start in self.rows:
            item = self.items[i]
            lines.append(f"{i+1}\t{item['uid']}\t{item['rel']}\t{start}\t{start-self.origin}\t{self.durations[i]}")
        QApplication.clipboard().setText('\n'.join(lines))
        self.status.setText('Copied current group timing and paths.')

    def monitor(self,index):
        self.pause()
        if index and not self.browser.audio.install('miniaudio','audio playback',audio_review.VERSION):
            self.listen.setCurrentIndex(0)
            self.status.setText('Monitoring requires miniaudio. Preview is muted.')

    def pause(self):
        self.clock.stop()
        self.kill('player')
        self.play.setText('Play')

    def toggle(self):
        if not self.play.isEnabled(): return
        if self.clock.isActive(): return self.pause()
        if self.pos>=self.end-self.origin: self.seek(0)
        self.epoch = monotonic()-self.pos/1000
        self.clock.start(50)
        self.play.setText('Pause')
        i = self.listen.currentData()
        if i is not None:
            self.launch('player','audio_review',dict(item=self.items[i],start=self.pos,
                        end=self.end-self.origin,offset=self.origin-dict(self.rows)[i]))

    def tick(self):
        if self.player: return
        pos = round((monotonic()-self.epoch)*1000)
        if pos>=self.end-self.origin: self.seek(self.end-self.origin)
        else: self.display(pos)

    def seek(self,pos):
        self.pause()
        self.display(min(self.end-self.origin,max(0,pos)))

    def display(self,pos):
        self.pos = pos
        self.time.setText(timecode(pos)+' / '+timecode(self.end-self.origin))
        self.lanes.update()
        self.pending = [None]*len(self.items)
        for i,start in self.rows: self.pending[i] = self.origin+pos-start
        self.pump()

    def pump(self):
        if self.busy or self.pending is None or not self.decoder: return
        self.busy = True
        self.sent_group = self.generation
        self.decoder.write(json.dumps(dict(positions=self.pending)).encode()+b'\n')
        self.pending = None
        self.timers['decoder'].start(30000)


def show(browser):
    order = [browser.a.currentIndex()]
    if browser.b.currentIndex(): order.append(browser.b.currentIndex()-1)
    order.extend(range(len(browser.clips)))
    items = []
    for i in dict.fromkeys(order):
        item = {k:browser.clips[i]['item'][k] for k in ('uid','rel','signature')}
        if item not in items: items.append(item)
    if not 2<=len(items)<=multicam.LIMIT:
        browser.status.setText('Select two to eight distinct recordings in the catalog, including any added WAVs.')
        return
    box = Production(browser,items)
    try: box.exec()
    finally:
        box.shutdown()
        box.deleteLater()
