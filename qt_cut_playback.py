"""Preview the exact source choices currently visible in the rough cut editor."""
import base64
import json
from time import monotonic

from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QPixmap,QShortcut
from PySide6.QtWidgets import QDialog,QCheckBox,QLabel,QSlider,QVBoxLayout,QSizePolicy

import audio_review
import berserk_brand as brand
from cut_playback import Sequence
import qt_audio_review
import qt_media
from qt_tools import label,row


def clock(ms):
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'


class Preview(QDialog):
    def __init__(self,w,parent,bundle,parts,index):
        super().__init__(parent)
        self.w = w
        self.seq = Sequence(bundle,parts)
        self.setObjectName('cutPlayback')
        self.setWindowTitle('Berserk Studios   /   Rough cut playback')
        self.resize(min(w.width()-40,1060),min(w.height()-40,760))
        self.decoder = self.player = self.pending = self.sent = None
        self.generation = 0
        self.shot = -1
        self.silent = set()
        self.bad = None
        self.image = QPixmap()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        body = QVBoxLayout(self)
        body.setContentsMargins(18,14,18,14)
        body.setSpacing(10)
        header = row(body)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        header.addWidget(logo)
        label(header,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
        header.addSpacing(16)
        label(header,'Rough cut playback','title')
        header.addStretch()
        self.angle = label(header,'','brand')
        self.canvas = QLabel()
        self.canvas.setAlignment(Qt.AlignCenter)
        self.canvas.setStyleSheet('background:black;color:#dddddf;font-size:18px;')
        self.canvas.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.canvas.setMinimumHeight(140)
        body.addWidget(self.canvas,1)
        from qt_rough_cut import Strip
        import rough_cut
        self.strip = Strip(tuple(g.camera for g in bundle.groups))
        self.strip.parts = self.strip.cuts = rough_cut.shots(parts)
        self.strip.starts = [p.start for p in self.strip.parts]
        self.strip.pick = lambda i:self.seek(self.seq.starts[i])
        body.addWidget(self.strip)
        line = row(body)
        self.time = label(line,'','brand')
        self.time.setWordWrap(False)
        line.addStretch()
        self.source = label(line,'')
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName('Rough cut playhead')
        self.slider.setRange(0,self.seq.duration)
        self.slider.valueChanged.connect(self.seek)
        body.addWidget(self.slider)
        actions = row(body)
        w.button(actions,'Back to cut',self.reject)
        actions.addStretch()
        self.prev = w.button(actions,'Previous shot',lambda:self.jump(-1))
        self.play = w.button(actions,'Play',self.toggle,'primary')
        self.next = w.button(actions,'Next shot',lambda:self.jump(1))
        actions.addStretch()
        self.sound = QCheckBox('Camera audio')
        self.sound.toggled.connect(self.monitor)
        actions.addWidget(self.sound)
        self.status = label(body,'Space to play or pause. Drag to scrub. Left and right step one second.','guide')
        for key,fn in [('Space',self.toggle),('Left',lambda:self.seek(self.pos-1000)),
                       ('Right',lambda:self.seek(self.pos+1000)),('Home',lambda:self.seek(0))]:
            shortcut = QShortcut(key,self)
            shortcut.activated.connect(fn)
        self.finished.connect(self.shutdown)
        self.finished.connect(self.deleteLater)
        self.display(parts[index].start-self.seq.origin)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not self.image.isNull(): self.paint_frame()

    def paint_frame(self):
        self.canvas.setPixmap(self.image.scaled(self.canvas.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def slate(self,text):
        self.image = QPixmap()
        self.canvas.setText(text)

    def launch(self,key):
        p = QProcess(self)
        setattr(self,key,p)
        p.guard = QTimer(p)
        p.guard.setSingleShot(True)
        p.guard.timeout.connect(lambda:self.fail(key,p,'Media worker timed out.'))
        p.guard.start(30000)
        p.setStandardErrorFile(QProcess.nullDevice())
        p.readyReadStandardOutput.connect(lambda:self.receive(key,p))
        p.finished.connect(lambda *_:self.fail(key,p,'Media worker stopped.'))
        p.errorOccurred.connect(lambda *_:self.fail(key,p,'Cannot run media worker.'))
        p.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'cut_playback.py')])
        return p

    def stop(self,key):
        p = getattr(self,key)
        if p:
            setattr(self,key,None)
            p.guard.stop()
            p.kill()
            p.waitForFinished(500)
            p.deleteLater()

    def fail(self,key,p,text):
        if getattr(self,key) is not p: return
        self.pause()
        if key=='decoder':
            self.stop(key)
            self.sent = self.pending = None
            self.slate('Video unavailable')
        else: self.sound.setChecked(False)
        self.status.setText(text)

    def receive(self,key,p):
        while getattr(self,key) is p and p.canReadLine():
            msg = json.loads(bytes(p.readLine()))
            if 'error' in msg: return self.fail(key,p,msg['error'])
            if key=='player':
                p.guard.start(30000)
                if 'silent' in msg: self.silent.add(msg['silent'])
                elif 'done' in msg: self.seek(self.seq.duration)
                else: self.display(msg['position'])
                continue
            p.guard.stop()
            generation,shot = self.sent
            self.sent = None
            if generation==self.generation and shot==self.shot:
                if 'unavailable' in msg:
                    self.bad = shot
                    self.pending = None
                    self.slate('Footage unavailable · Check original and drive')
                else:
                    self.image.loadFromData(base64.b64decode(msg['jpeg']))
                    self.paint_frame()
            self.pump()

    def pump(self):
        if self.sent is not None or self.pending is None: return
        p = self.decoder or self.launch('decoder')
        self.sent = self.generation,self.shot
        p.guard.start(30000)
        p.write(json.dumps(self.pending).encode()+b'\n')
        self.pending = None

    def monitor(self,enabled):
        self.pause()
        if enabled and not qt_audio_review.install(self.w,self,self.status,'miniaudio','audio playback',audio_review.VERSION):
            self.sound.setChecked(False)

    def pause(self):
        self.timer.stop()
        self.stop('player')
        self.play.setText('Play')

    def shutdown(self):
        self.pause()
        self.stop('decoder')

    def toggle(self):
        if self.timer.isActive(): return self.pause()
        if self.pos>=self.seq.duration: self.seek(0)
        self.play.setText('Pause')
        self.epoch = monotonic()-self.pos/1000
        self.timer.start(33)
        if self.sound.isChecked():
            self.silent.clear()
            p = self.launch('player')
            p.write(json.dumps(dict(rows=self.seq.rows[self.shot:],start=self.pos)).encode()+b'\n')

    def tick(self):
        if self.player: return
        ms = round((monotonic()-self.epoch)*1000)
        if ms>=self.seq.duration: self.seek(self.seq.duration)
        else: self.display(ms)

    def jump(self,step):
        i = max(0,min(len(self.seq.rows)-1,self.shot+step))
        self.seek(self.seq.starts[i])

    def seek(self,ms):
        self.pause()
        self.generation += 1
        self.bad = None
        self.display(min(self.seq.duration,max(0,ms)))

    def display(self,ms):
        self.pos = ms
        self.slider.blockSignals(True)
        self.slider.setValue(ms)
        self.slider.blockSignals(False)
        index,part,source = self.seq.locate(ms)
        self.time.setText(clock(ms)+'    /    '+clock(self.seq.duration))
        if index!=self.shot:
            self.bad = None
            self.shot = index
            self.strip.active = index
            self.strip.update()
            self.slate('Loading…')
            self.prev.setEnabled(index>0)
            self.next.setEnabled(index+1<len(self.seq.rows))
            self.angle.setText(f'{index+1} / {len(self.seq.rows)}    ·    '+part['label'])
        if not part['item']:
            self.pending = None
            self.source.setText('Silence')
            self.slate('Choose an angle in the editor' if part['label']=='Review' else part['label'])
            return
        muted = '    ·    No audio' if part['start'] in self.silent else ''
        self.source.setText(part['name']+'    /    '+clock(source)+muted)
        if self.bad!=index:
            self.pending = dict(item=part['item'],ms=source)
            self.pump()
