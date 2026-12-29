"""Audio controls for the footage browser. Only isolated child processes read samples."""
import json
from pathlib import Path
from importlib import metadata

from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget,QVBoxLayout,QComboBox,QProgressDialog,QSpinBox,QFileDialog,QApplication,QHBoxLayout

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
        self.offset = 0
        self.aligned = False
        self.sync_bar = QWidget()
        self.matching = False
        top = row(body)
        viewer.w.button(top,'Add WAV…',self.add_wave)
        top.addWidget(self.sync_bar,1)
        bar = QHBoxLayout(self.sync_bar)
        bar.setContentsMargins(0,0,0,0)
        self.sync_btn = viewer.w.button(bar,'Sync B to A',self.sync)
        label(bar,'B time = A +')
        self.shift = QSpinBox()
        self.shift.setRange(-3600000,3600000)
        self.shift.setSuffix(' ms')
        self.shift.setKeyboardTracking(False)
        self.shift.valueChanged.connect(self.manual)
        bar.addWidget(self.shift)
        viewer.w.button(bar,'Reset',lambda:self.apply(0,'Original timing',False))
        self.copy_btn = viewer.w.button(bar,'Copy timing',self.copy_timing)
        self.note = label(bar,'')
        bar.setStretchFactor(self.note,1)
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

    def add_wave(self):
        path,_ = QFileDialog.getOpenFileName(self,'External microphone recording','','WAV audio (*.wav *.WAV)')
        if not path: return
        import sorter,volumes
        path = Path(path)
        try:
            if path.suffix.lower()!='.wav': raise ValueError()
            sorter.ensure(path.parent)
            uid,rel = volumes.key(path)
            item = dict(uid=uid,rel=rel,signature=json.dumps(sorter.stamp(path)))
        except (ValueError,OSError):
            self.summary.setText('Choose a readable local WAV recording.')
            return
        self.v.clips.append(dict(item=item))
        self.v.b.addItem('Mic · '+path.name)
        self.v.b.setItemData(self.v.b.count()-1,str(path),Qt.ToolTipRole)
        self.v.b.setCurrentIndex(self.v.b.count()-1)

    def copy_timing(self):
        a = self.v.clip['item']['rel']
        b = self.v.clips[self.v.b.currentIndex()-1]['item']['rel']
        QApplication.clipboard().setText(f'A\t{a}\nB\t{b}\nB time minus A time (ms)\t{self.offset:+d}\n'
                                         f'Place B relative to A (ms)\t{-self.offset:+d}')
        self.note.setText('Timing copied')

    def manual(self,value):
        self.apply(value,'Manual offset')

    def apply(self,value,message,aligned=True):
        self.cancel_scan('')
        self.offset,self.aligned = value,aligned
        self.shift.blockSignals(True)
        self.shift.setValue(value)
        self.shift.blockSignals(False)
        self.note.setText(message)
        self.results.clear()
        self.points.clear()
        self.points.setEnabled(False)
        self.v.timeline.setMinimumHeight(42)
        self.summary.setText('Analyze audio to view aligned waveforms.')
        self.v.seek(self.v.pos)

    def sync(self):
        if self.scan:
            self.cancel_scan('Scan cancelled.')
            return
        self.v.seek(self.v.pos)
        if not self.install('numpy','audio sync'): return
        self.watch.start(90000)
        self.summary.setText('Matching shared sound…')
        self.matching = True
        self.sync_btn.setText('Cancel sync')
        ref = self.v.clip['item']
        self.scan = self.start(1,reference={k:ref[k] for k in ('uid','rel','signature')},
                               durations=[self.v.duration,round(self.v.durations[1]*1000) or self.v.duration])

    def reset(self):
        self.sync_bar.setEnabled(False)
        self.shift.blockSignals(True)
        self.shift.setValue(0)
        self.shift.blockSignals(False)
        self.offset,self.aligned = 0,False
        self.note.setText('Match shared sound' if self.v.b.currentIndex() else 'Choose B to match shared sound.')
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
        if not self.install('miniaudio','audio playback',audio_review.VERSION):
            self.source.setCurrentIndex(0)

    def install(self,name,feature,version=None):
        return install(self.v.w,self.v,self.summary,name,feature,version)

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
            elif 'sync' in data:
                result = data['sync']
                self.apply(result['offset'],f"Match {result['score']:.2f} · {result['overlap']:g}s overlap")
            elif self.matching:
                self.cancel_scan(data.get('error','Sync unavailable.'))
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
        self.player = self.start(self.source.currentIndex()-1,start=start,end=end,offset=self.offset if self.source.currentIndex()==2 else 0)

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
        self.matching = False
        self.sync_btn.setText('Sync B to A')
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
        offset = self.offset if index else 0
        duration = self.v.duration+offset
        if index and self.v.durations[1]>0: duration = min(duration,round(self.v.durations[1]*1000))
        self.scan = self.start(index,duration=duration,start_ms=max(0,offset))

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
                    if index:
                        a,b = a-min(0,self.offset),b-min(0,self.offset)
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

    def paint(self,p,width,project):
        for index,r in self.results.items():
            delay = -min(0,self.offset) if index else 0
            def x(ms): return project(ms+delay)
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


def install(w,parent,summary,name,feature,version=None):
    try:
        current = metadata.version(name)
        if version is None or current==version: return True
    except metadata.PackageNotFoundError: pass
    if not w.confirm(f'Install {feature}?',
            f'Install {name} from PyPI into the private app environment for {feature}?'):
        return False
    import sys
    if sys.prefix==sys.base_prefix:
        summary.setText('Use Start.cmd to install audio in the private app environment.')
        return
    dialog = QProgressDialog(f'Installing {feature}…','Cancel',0,0,parent)
    dialog.setWindowTitle('Berserk Studios')
    proc = QProcess(dialog)
    proc.finished.connect(lambda *_:dialog.accept())
    proc.errorOccurred.connect(lambda *_:dialog.reject())
    QTimer.singleShot(300000,dialog,dialog.reject)
    proc.start(str(qt_media.PYTHON),['-I','-m','pip','install','--disable-pip-version-check',
               '--only-binary=:all:',name+('=='+version if version else '')])
    ok = dialog.exec() and proc.exitCode()==0
    if proc.state()!=QProcess.NotRunning:
        proc.kill()
        proc.waitForFinished(1000)
    dialog.deleteLater()
    if not ok: summary.setText('Install cancelled or unavailable. Check your connection.')
    return ok
