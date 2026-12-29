"""Audio controls for the footage browser. Only isolated child processes read samples."""
import json
from importlib import metadata

from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget,QVBoxLayout,QComboBox,QProgressDialog

import audio_review
import qt_media
from qt_tools import row,label
from qt_video import stamp


class Audio(QWidget):
    def __init__(self,viewer):
        super().__init__(viewer)
        self.v = viewer
        self.results = {}
        self.scan = self.player = None
        self.guard = QTimer(self)
        self.guard.setSingleShot(True)
        self.guard.timeout.connect(lambda:self.failure('Audio output timed out.'))
        self.watch = QTimer(self)
        self.watch.setSingleShot(True)
        self.watch.timeout.connect(lambda:self.cancel_scan('Audio scan timed out.'))
        body = QVBoxLayout(self)
        body.setContentsMargins(0,0,0,0)
        line = row(body)
        self.source = QComboBox()
        self.source.addItems(['Mute','Listen A','Listen B'])
        self.source.activated.connect(self.select)
        line.addWidget(self.source)
        self.button = viewer.w.button(line,'Analyze audio',self.analyze)
        self.points = QComboBox()
        self.points.setMinimumContentsLength(16)
        self.points.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.points.activated.connect(self.jump)
        line.addWidget(self.points,1)
        self.summary = label(line,'')
        line.setStretchFactor(self.summary,2)

    def reset(self):
        self.stop()
        self.cancel_scan('')
        self.results.clear()
        self.points.clear()
        self.points.setEnabled(False)
        self.source.model().item(2).setEnabled(bool(self.v.b.currentIndex()))
        if self.source.currentIndex()==2 and not self.v.b.currentIndex(): self.source.setCurrentIndex(0)
        self.button.setEnabled(False)
        self.summary.setText('Analyze to show waveforms, quiet sections and possible clipping.')
        self.v.timeline.setMinimumHeight(42)

    def select(self,index):
        if self.v.clock.isActive(): self.v.seek(self.v.pos)
        if not index: return
        try: installed = metadata.version('miniaudio')==audio_review.VERSION
        except metadata.PackageNotFoundError: installed = False
        if installed: return
        self.source.setCurrentIndex(0)
        if not self.v.w.confirm('Install audio playback?',
                'Install miniaudio from PyPI into the private app environment? Waveform analysis works without it.'):
            return
        import sys
        if sys.prefix==sys.base_prefix:
            self.summary.setText('Use Start.cmd to install audio in the private app environment.')
            return
        dialog = QProgressDialog('Installing audio playback…','Cancel',0,0,self.v)
        dialog.setWindowTitle('Berserk Studios')
        proc = QProcess(dialog)
        proc.finished.connect(lambda *_:dialog.accept())
        proc.errorOccurred.connect(lambda *_:dialog.reject())
        QTimer.singleShot(300000,dialog,dialog.reject)
        proc.start(str(qt_media.PYTHON),['-I','-m','pip','install','--disable-pip-version-check',
                   '--only-binary=:all:','miniaudio=='+audio_review.VERSION])
        ok = dialog.exec() and proc.exitCode()==0
        if proc.state()!=QProcess.NotRunning:
            proc.kill()
            proc.waitForFinished(1000)
        dialog.deleteLater()
        if ok: self.source.setCurrentIndex(index)
        else: self.summary.setText('Playback install cancelled or unavailable. Check your connection.')

    def start(self,index,**args):
        p = QProcess(self)
        p.setStandardErrorFile(QProcess.nullDevice())
        clip = self.v.clips[self.v.b.currentIndex()-1] if index else self.v.clip
        args['item'] = {key:clip['item'][key] for key in ('uid','rel','signature')}
        p.readyReadStandardOutput.connect(lambda:self.read(p,index))
        p.finished.connect(lambda *_:self.exited(p,index))
        p.errorOccurred.connect(lambda *_:QTimer.singleShot(0,self,lambda:self.exited(p,index)))
        p.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'audio_review.py')])
        p.write(json.dumps(args).encode()+b'\n')
        return p

    def exited(self,p,index):
        if p not in (self.scan,self.player): return
        self.read(p,index)
        if p is self.player: self.failure('Audio output stopped.')
        elif p is self.scan: self.cancel_scan('Audio scan stopped.')

    def read(self,p,index):
        while p in (self.scan,self.player) and p.canReadLine():
            data = json.loads(bytes(p.readLine()))
            if p is self.player:
                if 'error' in data:
                    self.failure(data['error'])
                elif 'done' in data:
                    self.v.seek(self.v.until)
                else:
                    self.guard.start(5000)
                    self.v.pos = min(self.v.until,data['position'])
                    self.v.request(self.v.pos)
            elif 'progress' in data:
                self.watch.start(45000)
                self.summary.setText(f"Scanning {'AB'[index]} · {stamp(data['progress']/1000)}")
            else:
                self.results[index] = data.get('analysis',data)
                self.cancel_scan('')
                if index==0 and self.v.b.currentIndex(): self.launch(1)
                else: self.show_results()

    def stop(self):
        self.guard.stop()
        p,self.player = self.player,None
        if p:
            p.kill()
            p.waitForFinished(500)
            p.deleteLater()

    def play(self,start,end):
        if not self.source.currentIndex() or start>=end: return
        self.guard.start(10000)
        self.player = self.start(self.source.currentIndex()-1,start=start,end=end)

    def failure(self,message):
        self.source.setCurrentIndex(0)
        self.v.seek(self.v.pos)
        self.summary.setText(message+' · Muted')

    def cancel_scan(self,message):
        self.watch.stop()
        p,self.scan = self.scan,None
        if p:
            p.kill()
            p.waitForFinished(500)
            p.deleteLater()
        self.button.setText('Analyze audio')
        if message: self.summary.setText(message)

    def analyze(self):
        if self.scan:
            self.cancel_scan('Scan cancelled.')
            return
        self.results.clear()
        self.points.clear()
        self.points.setEnabled(False)
        self.v.timeline.update()
        self.launch(0)

    def launch(self,index):
        self.button.setText('Stop audio scan')
        self.summary.setText('Reading audio…')
        self.watch.start(45000)
        duration = self.v.duration
        if index and self.v.durations[1]>0: duration = min(duration,round(self.v.durations[1]*1000))
        self.scan = self.start(index,duration=duration)

    def show_results(self):
        text = []
        self.points.addItem('Jump to warning')
        for index,r in self.results.items():
            name = 'AB'[index]
            if 'error' in r:
                text.append(name+' · '+r['error'])
                continue
            text.append(f"{name}   RMS {r['rms']:g} · Peak {r['peak']:g} dBFS · Quiet {r['silent_ms']/1000:g}s · Clip risk {r['hot_count']}")
            for key,title in [('hot','Clip risk'),('quiet','Quiet')]:
                for a,b in r[key]:
                    self.points.addItem(f'{name} · {title} · {stamp(a/1000)} – {stamp(b/1000)}',a)
        if len(self.results)==2 and all("rms" in r for r in self.results.values()):
            delta = self.results[1]["rms"]-self.results[0]["rms"]
            self.points.setItemText(0,f"Jump · B − A {delta:+.1f} dB RMS")
        self.points.setEnabled(self.points.count()>1)
        self.summary.setText('\n'.join(text))
        self.v.timeline.setMinimumHeight(42+len(self.results)*32)
        self.v.timeline.update()

    def jump(self,index):
        if index: self.v.seek(self.points.itemData(index))

    def paint(self,p,width,x):
        for index,r in self.results.items():
            y = 51+index*32
            p.setPen(Qt.white)
            if 'error' in r:
                p.drawText(4,y+4,'AB'[index]+' · Unavailable')
                continue
            for key,color in [('quiet','#373737'),('hot','#813934')]:
                for a,b in r[key]: p.fillRect(x(a),y-14,max(1,x(b)-x(a)),28,QColor(color))
            for i,value in enumerate(r['peaks']):
                left = x(i*r['step'])
                right = x(min(r['duration'],(i+1)*r['step']))
                height = max(1,round(13*(value/32768)**.5))
                p.fillRect(left,y-height,max(1,right-left),2*height,QColor('#eeeeee' if not index else '#bbbbbb'))
            p.fillRect(0,y-9,15,18,QColor('#111111'))
            p.drawText(3,y+5,'AB'[index])
