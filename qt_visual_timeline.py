"""Synchronized camera decisions on the rough-cut monitor."""
from bisect import bisect_right
import json

from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QPainter,QColor,QPen,QShortcut
from PySide6.QtWidgets import QWidget,QHBoxLayout,QLabel,QComboBox
from cut_playback import Sequence
import qt_media
import rough_cut


def angles(windows,first,last,track):
    changes = {}
    for i in range(min(first,last),max(first,last)+1):
        window = windows[i]
        options = [c for c in window.clips if c.track==track]
        if len(options)!=1:
            raise ValueError('Choose a range with one available recording per window on that camera.')
        changes[window.start] = options[0]
    return changes


class Waveform(QWidget):
    def invalidate(self):
        self.wave = None
        if self.process:
            proc,self.process = self.process,None
            proc.kill()
            proc.waitForFinished(500)
            proc.deleteLater()
        self.scan.setText('Waveform')
        self.update()

    def analyze(self):
        if self.process:
            self.invalidate()
            self.p.status.setText('Waveform cancelled.')
            return
        if self.p.needs_numpy() and not self.p.audio_tools(): return
        self.wave = None
        self.scan.setText('Cancel scan')
        self.update()
        self.p.status.setText('Measuring the export mix locally. Playback can continue.')
        proc = self.process = QProcess(self)
        proc.setStandardErrorFile(QProcess.nullDevice())
        def finish(*_):
            if self.process is not proc: return
            self.process = None
            self.scan.setText('Waveform')
            try:
                data = json.loads(bytes(proc.readAllStandardOutput()))
                if 'peaks' not in data: raise ValueError()
                self.wave = data
                self.p.status.setText('Export mix peaks   /   '+str(data['missing'])+' shots with unavailable camera audio.')
            except ValueError:
                self.p.status.setText('Waveform unavailable. Check media and audio dependencies.')
            proc.deleteLater()
            self.update()
        proc.finished.connect(finish)
        proc.errorOccurred.connect(finish)
        proc.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'cut_playback.py')])
        proc.write(json.dumps(dict(waveform=True,rows=self.p.seq.rows,mix=self.p.mix)).encode()+b'\n')
        proc.closeWriteChannel()


class Timeline(Waveform):
    margin = 104
    lane = 26

    def __init__(self,p,bundle,windows,parts,edits,apply):
        super().__init__(p)
        self.p,self.bundle,self.windows,self.parts = p,bundle,windows,parts
        self.edits,self.apply = edits,apply
        self.names = p.strip.names
        self.starts = [w.start-p.seq.origin for w in windows]
        self.history,self.future = [],[]
        self.zoom = 1
        self.left = self.top = 0
        self.drag = self.process = self.wave = None
        self.visible_tracks = min(4,len(self.names))
        self.setFixedHeight(26+self.visible_tracks*self.lane+44)
        self.setCursor(Qt.CrossCursor)
        self.scrubbing = False
        self.setAccessibleName('Camera tracks and mixed audio')
        self.setToolTip('Click to seek. Drag from a clip onto a camera lane to switch angles across that range. Scroll for more cameras.')

    def follow(self,ms):
        self.span = max(1,self.p.seq.duration//self.zoom)
        if not self.left<=ms<self.left+self.span:
            self.left = max(0,min(ms-self.span//3,self.p.seq.duration-self.span))
        i = max(0,bisect_right(self.starts,ms)-1)
        if getattr(self,'index',None)!=i:
            self.index = i
            part = self.parts[i]
            self.options.clear()
            for clip in self.windows[i].clips:
                self.options.addItem(self.names[clip.track]+' · '+clip.path.name,clip)
            self.options.addItem('Leave gap',None)
            self.options.setCurrentIndex(next((j for j,c in enumerate(self.windows[i].clips) if c==part.clip),
                                             -1 if part.reason=='Review' else self.options.count()-1))
            self.props.setText(f'{part.reason}   ·   {(part.end-part.start)/1000:g} s')
            self.props.setToolTip(str(part.clip.path) if part.clip else part.reason)
        self.update()

    def scale(self,factor):
        self.zoom = max(1,min(128,self.zoom*factor,self.p.seq.duration//500))
        self.left = -self.p.seq.duration
        self.follow(self.p.pos)

    def commit(self,changes,i):
        before = {k:self.edits.get(k,False) for k in changes}
        if before==changes: return
        self.replace(changes,i)
        self.history.append((before,changes,i))
        del self.history[:-80]
        self.future.clear()
        self.buttons()

    def buttons(self):
        self.undo.setEnabled(bool(self.history))
        self.redo.setEnabled(bool(self.future))

    def replay(self,redo=False):
        src,dst = (self.future,self.history) if redo else (self.history,self.future)
        if not src: return
        before,after,i = src[-1]
        self.replace(after if redo else before,i)
        dst.append(src.pop())
        self.buttons()

    def replace(self,changes,i):
        p = self.p
        p.pause()
        self.invalidate()
        self.parts = self.apply(changes,i)
        p.seq = p.audio_seq = Sequence(self.bundle,self.parts)
        p.strip.parts = p.strip.cuts = rough_cut.shots(self.parts)
        p.strip.starts = [part.start for part in p.strip.parts]
        p.silent.clear()
        p.stop('decoder')
        p.pending = p.sent = None
        p.shot = -1
        self.index = None
        p.seek(self.starts[i])
        p.transcript.reload()
        p.status.setText('Camera choices updated. Save a revision to keep this cut.')

    def x(self,t):
        return self.margin+round((t-self.left)*(self.width()-self.margin)/self.span)

    def time(self,x):
        return max(0,min(self.p.seq.duration-1,self.left+round((x-self.margin)*self.span/max(1,self.width()-self.margin))))

    def wheelEvent(self,event):
        self.top = max(0,min(len(self.names)-self.visible_tracks,self.top-(1 if event.angleDelta().y()>0 else -1)))
        self.update()

    def mousePressEvent(self,event):
        if event.button()!=Qt.LeftButton or event.position().x()<self.margin: return
        self.p.pause()
        self.drag = event.position()
        self.scrubbing = self.drag.y()<26
        if self.scrubbing:
            self.anchor = self.left

    def mouseMoveEvent(self,event):
        if self.drag is not None and self.scrubbing:
            self.left = self.anchor
            self.p.seek(self.time(min(self.width()-1,max(self.margin,event.position().x()))))

    def mouseReleaseEvent(self,event):
        if self.drag is None: return
        a,b = self.drag,event.position()
        self.drag = None
        if not self.rect().contains(b.toPoint()) or b.x()<self.margin: return
        if self.scrubbing: self.left = self.anchor
        end = self.time(b.x())
        lane = lambda point:int((point.y()-26)//self.lane)
        if not 0<=lane(a)<self.visible_tracks or (a-b).manhattanLength()<5:
            self.p.seek(end)
            return
        if not 0<=lane(b)<self.visible_tracks: return
        first = bisect_right(self.starts,self.time(a.x()))-1
        last = bisect_right(self.starts,end)-1
        if not any(c.track==self.top+lane(a) for c in self.windows[first].clips): return
        try: changes = angles(self.windows,first,last,self.top+lane(b))
        except ValueError as exc:
            self.p.status.setText(str(exc))
            return
        self.p.w.safe(lambda:self.commit(changes,min(first,last)))

    def paintEvent(self,event):
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(),QColor('#111113'))
            painter.setPen(QColor('#bdbdc3'))
            painter.drawText(5,17,f'{self.zoom:g}×  /  {self.top+1}–{self.top+self.visible_tracks}')
            for j in range(6):
                ms = self.left+self.span*j/6
                painter.drawText(self.x(ms)+3,17,f'{int(ms//60000):02}:{ms/1000%60:05.2f}')
            for j in range(self.visible_tracks):
                y = 26+j*self.lane
                painter.drawText(4,y+17,painter.fontMetrics().elidedText(self.names[self.top+j],Qt.ElideRight,93))
            audio = self.height()-42
            painter.drawText(4,audio+25,'Mix' if self.p.mix else 'Camera')
            painter.setClipRect(self.margin,0,self.width()-self.margin,self.height())
            for i in range(max(0,bisect_right(self.starts,self.left)-1),len(self.parts)):
                if self.starts[i]>=self.left+self.span: break
                part = self.parts[i]
                x = max(self.margin,self.x(self.starts[i]))
                width = min(self.width(),self.x(part.end-self.p.seq.origin))-x
                for clip in self.windows[i].clips:
                    row = clip.track-self.top
                    if not 0<=row<self.visible_tracks: continue
                    y = 26+row*self.lane
                    active = clip==part.clip
                    painter.fillRect(x,y,max(1,width-2),23,QColor('#e7e7ea' if active else '#353539'))
                    if width>42:
                        painter.setPen(QColor('#121214' if active else '#babac0'))
                        painter.drawText(x+5,y+16,painter.fontMetrics().elidedText(clip.path.name,Qt.ElideMiddle,width-13))
            painter.fillRect(self.margin,audio,self.width(),40,QColor('#242427'))
            painter.setPen(QColor('#ceced2'))
            if self.wave:
                step = self.wave['width']/48
                for j,peak in enumerate(self.wave['peaks']):
                    x = self.x(j*step)
                    h = max(1,round(peak*19/32768))
                    painter.fillRect(x,audio+20-h,max(1,self.x((j+1)*step)-x),2*h,QColor('#cacacf'))
            else: painter.drawText(self.margin+8,audio+25,'Scanning…' if self.process else 'Select Waveform to analyze audio')
            painter.setPen(QPen(QColor('white'),2))
            x = min(self.width()-1,self.x(self.p.pos))
            painter.drawLine(x,0,x,self.height())
        finally: painter.end()


def attach(p,bundle,windows,parts,edits,apply,commit):
    p.setWindowTitle('Berserk Studios   /   Visual timeline')
    p.resize(min(1170,p.w.width()-30),min(800,p.w.height()-40))
    p.heading.setText('Visual timeline')
    p.source.setMaximumWidth(460)
    p.mix_tools.hide()
    p.strip.hide()
    p.slider.hide()
    line = QHBoxLayout()
    index = p.layout().indexOf(p.strip)
    p.layout().insertLayout(index,line)
    t = p.timeline = Timeline(p,bundle,windows,parts,edits,apply)
    p.layout().insertWidget(index+1,t)
    t.props = QLabel()
    line.addWidget(t.props)
    t.options = QComboBox()
    t.options.setMinimumContentsLength(10)
    t.options.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    line.addWidget(t.options,1)
    def button(title,fn): return p.w.button(line,title,fn)
    def set_choice():
        if t.options.currentIndex()>=0: t.commit({windows[t.index].start:t.options.currentData()},t.index)
    button('Apply',set_choice)
    button('Reset',lambda:t.commit({windows[t.index].start:False},t.index))
    t.undo = button('Undo',t.replay)
    t.redo = button('Redo',lambda:t.replay(True))
    t.buttons()
    button('−',lambda:t.scale(.5))
    button('+',lambda:t.scale(2))
    t.scan = button('Waveform',t.analyze)
    button('Mixer',lambda:p.mix_tools.setVisible(p.mix_tools.isHidden()))
    def save():
        p.pause()
        number = commit(t.index)
        if number: p.status.setText(f'Saved revision {number}.')
    button('Save',save)
    for key,fn in [('Ctrl+Z',t.replay),('Ctrl+Y',lambda:t.replay(True)),('Ctrl+S',save)]:
        shortcut = QShortcut(key,p)
        shortcut.activated.connect(lambda f=fn:p.w.safe(f))
    p.finished.connect(lambda *_:t.invalidate())
    t.follow(p.pos)
    p.status.setText('Drag across camera lanes to switch angles. Bright clips are in the cut. Scrub on the ruler.')
