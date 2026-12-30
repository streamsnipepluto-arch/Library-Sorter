"""Local dual-pane footage viewer with timeline, skimming and non-destructive marks."""
import base64
import json
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt,QProcess,QTimer,QSize
from PySide6.QtGui import QPainter,QColor,QPixmap,QIcon,QShortcut
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QWidget,QLabel,QSizePolicy,QListWidget,
                               QListWidgetItem,QListView,QApplication,QPushButton,QComboBox,QCheckBox)

import footage
import qt_media
from qt_audio_review import Audio
from qt_tools import row,label
from qt_video import stamp


def timecode(ms):
    return stamp(ms/1000)


def picture(data):
    pix = QPixmap()
    if not pix.loadFromData(base64.b64decode(data),'JPEG'): raise ValueError('Invalid preview.')
    return pix


class Timeline(QWidget):
    def __init__(self,viewer):
        super().__init__()
        self.v = viewer
        self.hover = None
        self.setMinimumHeight(42)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self,event):
        v = self.v
        p = QPainter(self)
        p.fillRect(self.rect(),QColor('#090909'))
        if not v.duration: return
        def x(ms): return round((self.width()-1)*ms/v.duration)
        p.fillRect(0,13,self.width(),16,QColor('#303030'))
        for a,b in v.saved: p.fillRect(x(a),30,max(2,x(b)-x(a)),4,QColor('#999999'))
        if v.start<v.end: p.fillRect(x(v.start),13,x(v.end)-x(v.start),16,QColor('#646464'))
        for t in v.cuts: p.fillRect(x(t),11,1,20,QColor('#101010'))
        for ms in (v.start,v.end): p.fillRect(x(ms),9,2,23,Qt.white)
        v.audio.paint(p,self.width(),x)
        p.fillRect(x(v.pos),4,2,self.height()-6,Qt.white)
        p.fillRect(x(v.pos)-3,3,8,5,Qt.white)
        if self.hover is not None: p.fillRect(x(self.hover),7,1,self.height()-9,QColor('#bbbbbb'))

    def pointer(self,event):
        return round(self.v.duration*min(1,max(0,event.position().x()/max(1,self.width()-1))))

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton: self.v.seek(self.pointer(event))

    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.LeftButton: self.v.seek(self.pointer(event))
        elif not self.v.clock.isActive() and self.v.duration:
            self.hover = self.pointer(event)
            self.v.request(self.hover)

    def leaveEvent(self,event):
        if self.hover is not None:
            self.hover = None
            self.v.request(self.v.pos)


class Browser(QDialog):
    def __init__(self,w,clips,parent=None,initial=0,at=0):
        super().__init__(parent or w)
        self.w,self.clips = w,list(clips)
        self.setWindowTitle('Berserk Studios   /   Footage browser')
        self.resize(min(1180,w.width()),min(800,w.height()))
        self.duration = self.pos = self.start = self.end = 0
        self.saved,self.cuts,self.tiles = [],[],[]
        self.proc = self.busy = self.pending = None
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(lambda:self.fail('Decoder timed out. Reopen the clip.'))
        body = QVBoxLayout(self)
        head = row(body)
        label(head,'Footage','title')
        self.a,self.b = QComboBox(),QComboBox()
        self.b.addItem('Single view')
        for picker in (self.a,self.b):
            picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            picker.setMinimumContentsLength(12)
            for i,clip in enumerate(clips,1):
                name = clip['item']['rel']
                picker.addItem(f'{i}   /   '+Path(name).name)
                picker.setItemData(picker.count()-1,name,Qt.ToolTipRole)
        self.a.setCurrentIndex(initial)
        for title,picker in [('A',self.a),('B',self.b)]:
            label(head,title)
            head.addWidget(picker,1)
        self.proxies = {}
        self.use_proxy = QCheckBox('Use proxies')
        self.use_proxy.setChecked(True)
        self.use_proxy.hide()
        self.use_proxy.clicked.connect(lambda:self.seek(self.pos))
        head.addWidget(self.use_proxy)
        w.button(head,'Proxies…',self.generate_proxies)
        w.button(head,'Production timeline',self.production)
        w.button(head,'Reload',lambda:self.open_clip(self.pos,True))
        w.button(head,'Close',self.accept)
        screens = row(body)
        body.setStretchFactor(screens,1)
        self.panes = []
        for _ in range(2):
            pane = QLabel()
            pane.setAlignment(Qt.AlignCenter)
            pane.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
            pane.setMinimumHeight(130)
            pane.setStyleSheet('background:#050505')
            screens.addWidget(pane,1)
            self.panes.append(pane)
        self.status = label(body,'','guide')
        self.timeline = Timeline(self)
        body.addWidget(self.timeline)
        self.audio = Audio(self)
        body.addWidget(self.audio)
        controls = row(body)
        self.play = w.button(controls,'Play',self.toggle,'primary')
        self.position = label(controls,'')
        controls.addStretch()
        self.in_btn = w.button(controls,'In · I',lambda:self.mark(True))
        self.out_btn = w.button(controls,'Out · O',lambda:self.mark(False))
        self.span = label(controls,'')
        self.save = w.button(controls,'Save favorite',lambda:self.update_ranges(add=(self.start,self.end)))
        self.strip = QListWidget()
        self.strip.setViewMode(QListView.IconMode)
        self.strip.setMovement(QListView.Static)
        self.strip.setWrapping(False)
        self.strip.setHorizontalScrollMode(QListView.ScrollPerPixel)
        self.strip.setIconSize(QSize(128,72))
        self.strip.setGridSize(QSize(144,100))
        self.strip.setFixedHeight(126)
        self.strip.itemClicked.connect(lambda item:self.seek(item.data(Qt.UserRole)))
        body.addWidget(self.strip)
        foot = row(body)
        label(foot,'Favorites · A')
        self.favorites = QComboBox()
        foot.addWidget(self.favorites,1)
        self.favorites.activated.connect(self.recall)
        self.preview = w.button(foot,'Play range',lambda:self.begin(self.start,self.end))
        self.remove = w.button(foot,'Remove favorite',lambda:self.update_ranges(remove=self.favorites.currentData()))
        self.copy = w.button(foot,'Copy ranges',self.copy_ranges)
        self.help = label(body,'')
        for b in self.findChildren(QPushButton): b.setAutoDefault(False)
        for key,b in [('Space',self.play),('I',self.in_btn),('O',self.out_btn)]:
            QShortcut(key,self,activated=b.click)
        self.a.currentIndexChanged.connect(lambda:self.open_clip(0))
        self.b.currentIndexChanged.connect(lambda:self.open_clip(self.pos,True))
        self.finished.connect(self.stop)
        self.open_clip(round(1000*at))

    def generate_proxies(self):
        import qt_proxies
        if self.clock.isActive(): self.seek(self.pos)
        items = [{k:c['item'][k] for k in ('uid','rel','signature')} for c in self.clips
                 if Path(c['item']['rel']).suffix.lower()!='.wav']
        for i,link in qt_proxies.show(self,items).items():
            self.proxies[items[i]['signature']] = link
        if self.proxies:
            self.use_proxy.show()
            self.use_proxy.setChecked(True)
        self.request(self.pos)

    def production(self):
        import qt_multicam
        if self.clock.isActive(): self.seek(self.pos)
        qt_multicam.show(self)

    def open_clip(self,pos,keep=False):
        self.stop()
        self.pos = pos
        self.timeline.hover = None
        self.duration = 0
        self.saved,self.tiles,self.cuts = [],[],[]
        self.favorites.clear()
        self.strip.clear()
        self.keep = keep and self.end>0
        self.clip = self.clips[self.a.currentIndex()]
        for picker in (self.a,self.b):
            picker.setToolTip(picker.currentData(Qt.ToolTipRole) or '')
        self.help.setText('')
        if not self.keep: self.start = self.end = 0
        self.panes[1].setVisible(self.b.currentIndex()>0)
        for pane in self.panes: pane.clear()
        self.status.setText('Loading previews…')
        self.refresh()
        p = self.proc = QProcess(self)
        p.setStandardErrorFile(QProcess.nullDevice())
        p.readyReadStandardOutput.connect(lambda:self.receive(p))
        p.errorOccurred.connect(lambda _:self.failed_process(p))
        p.finished.connect(lambda *_:self.failed_process(p))
        p.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'footage_worker.py')])
        self.request(pos)

    def failed_process(self,p):
        if p is self.proc: self.fail('Preview stopped. Check media tools and original drives.')

    def stop(self):
        self.clock.stop()
        self.audio.reset()
        self.timeout.stop()
        p,self.proc = self.proc,None
        self.busy = self.pending = None
        if p:
            p.kill()
            p.waitForFinished(1200)
            p.deleteLater()

    def fail(self,message):
        self.stop()
        self.duration = 0
        self.status.setText(message)
        self.strip.clear()
        for pane in self.panes: pane.clear()
        self.refresh()

    def request(self,ms):
        if not self.proc: return
        self.pending = ms
        self.refresh()
        self.pump()

    def pump(self):
        if self.busy or not self.proc: return
        tile = None
        if self.pending is not None:
            ms,self.pending = self.pending,None
        elif self.tiles and not self.clock.isActive() and self.timeline.hover is None:
            tile = self.tiles.pop(0)
            ms = tile.data(Qt.UserRole)
        else: return
        req = dict(ms=ms,tile=tile is not None,offset=self.audio.offset,aligned=self.audio.aligned)
        clips = [self.clip]
        if self.b.currentIndex(): clips.append(self.clips[self.b.currentIndex()-1])
        if self.use_proxy.isChecked():
            req['proxies'] = [self.proxies.get(c['item']['signature']) for c in clips]
        if not self.duration:
            req['items'] = [{k:c['item'][k] for k in ('uid','rel','signature')} for c in clips]
        self.busy = (ms,tile)
        self.proc.write(json.dumps(req).encode()+b'\n')
        self.timeout.start(25000)

    def receive(self,p):
        if p is not self.proc or not p.canReadLine(): return
        self.timeout.stop()
        ms,tile = self.busy
        self.busy = None
        try:
            data = json.loads(bytes(p.readLine()))
            if 'error' in data: return self.fail(data['error'])
            if not self.duration:
                self.durations = data['durations']
                self.duration = round((self.clip.get('duration') or data['durations'][0])*1000)
                if self.duration<=0: return self.fail('Duration unavailable. Try Analyze video first.')
                self.pos = min(self.duration,self.pos)
                if not self.keep: self.start,self.end = 0,self.duration
                if self.end>self.duration or self.start>self.duration: self.start,self.end = 0,self.duration
                self.populate()
                self.audio.button.setEnabled(True)
                self.audio.sync_bar.setEnabled(bool(self.b.currentIndex()))
                self.update_ranges()
            if tile is not None:
                tile.setIcon(QIcon(picture(data['pictures'][0]['jpeg'])))
            else:
                times = []
                for pane,frame,name in zip(self.panes,data['pictures'],'AB'):
                    if 'message' in frame:
                        pane.setText(frame['message'])
                        times.append(name+'   '+(stamp(frame['at']) if 'at' in frame else frame['message']))
                        continue
                    pix = picture(frame['jpeg'])
                    pane.setPixmap(pix.scaled(pane.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
                    times.append(name+' · '+frame.get('decoder','CPU')+(' · Proxy   ' if frame.get('proxy') else '   ')+stamp(frame['at']))
                self.status.setText(self.audio.source.currentText()+'   /   '+'     ·     '.join(times))
        except Exception as exc:
            return self.fail(str(exc))
        self.pump()

    def populate(self):
        scenes = self.clip.get('scenes',[])
        self.cuts = [round(s['start']*1000) for s in scenes] or [self.duration*i//8 for i in range(8)]
        for i,ms in enumerate(self.cuts):
            tile = QListWidgetItem(timecode(ms),self.strip)
            tile.setData(Qt.UserRole,ms)
            if scenes and scenes[i].get('jpeg'):
                tile.setIcon(QIcon(picture(scenes[i]['jpeg'])))
                tile.setToolTip('Scene preview at '+stamp(scenes[i]['at']))
            elif not scenes: self.tiles.append(tile)
        kind = 'Scene starts' if scenes else 'Evenly spaced previews · Analyze video for scenes'
        self.help.setText(kind+'   /   Hover to skim · Click to seek · Space plays · B time = A time + offset.')

    def refresh(self):
        ready = self.duration>0
        for btn in (self.play,self.in_btn,self.out_btn): btn.setEnabled(ready)
        for btn in (self.save,self.preview): btn.setEnabled(ready and self.start<self.end)
        self.copy.setEnabled(ready and bool(self.saved))
        self.remove.setEnabled(ready and bool(self.favorites.currentData()))
        self.favorites.setEnabled(ready and bool(self.saved))
        self.play.setText('Pause' if self.clock.isActive() else 'Play')
        pos = self.timeline.hover
        self.position.setText(('Skim '+timecode(pos) if pos is not None else timecode(self.pos))+' / '+timecode(self.duration))
        self.span.setText(timecode(self.start)+' – '+timecode(self.end))
        self.timeline.update()

    def seek(self,ms):
        self.clock.stop()
        self.audio.stop()
        self.timeline.hover = None
        self.pos = min(self.duration,max(0,ms))
        self.request(self.pos)

    def toggle(self):
        if self.clock.isActive(): self.seek(self.pos)
        else: self.begin(0 if self.pos>=self.duration else self.pos,self.duration)

    def begin(self,start,end):
        self.seek(start)
        self.until = end
        self.epoch = monotonic()-start/1000
        self.audio.play(start,end)
        self.clock.start(42)
        self.refresh()

    def tick(self):
        if self.audio.player: return
        ms = round((monotonic()-self.epoch)*1000)
        if ms>=self.until: self.seek(self.until)
        else:
            self.pos = ms
            self.request(ms)

    def mark(self,first):
        if first: self.start = self.pos
        else: self.end = self.pos
        self.favorites.setCurrentIndex(0)
        self.refresh()

    def update_ranges(self,**kwargs):
        self.saved = footage.ranges(self.w.directory,self.clip['item'],self.duration,**kwargs)
        self.favorites.clear()
        self.favorites.addItem(f'{len(self.saved)} saved · Choose range')
        for a,b in self.saved:
            self.favorites.addItem(timecode(a)+' – '+timecode(b),(a,b))
        if 'add' in kwargs: self.favorites.setCurrentIndex(1+self.saved.index(kwargs['add']))
        self.refresh()

    def recall(self,index):
        if index:
            self.start,self.end = self.saved[index-1]
            self.seek(self.start)
        self.refresh()

    def copy_ranges(self):
        self.update_ranges()
        lines = [self.clip['item']['rel'],'In\tOut']
        lines.extend(timecode(a)+'\t'+timecode(b) for a,b in self.saved)
        QApplication.clipboard().setText('\n'.join(lines))


def show(w,clips,parent=None,initial=0,at=0):
    box = Browser(w,clips,parent,initial,at)
    try: box.exec()
    finally:
        box.stop()
        box.deleteLater()


def run(w,items):
    if not items or any(r['kind']!='Video' for r in items): raise ValueError('Select video clips only.')
    clips = [dict(item=item) for item in items]
    if qt_media.installed(): show(w,clips)
    elif w.confirm('Install preview tools?','Install PyAV, Pillow and pillow-heif in the private app environment from PyPI?'):
        w.job('Preparing footage browser',lambda p,c:qt_media.prepare([],True,p,c),lambda _:show(w,clips))
