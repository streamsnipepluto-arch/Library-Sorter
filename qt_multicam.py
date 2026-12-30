"""Local multicamera review using isolated decoders and one transport clock."""
import json
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QColor,QPainter,QShortcut
from PySide6.QtWidgets import (QApplication,QComboBox,QDialog,QGridLayout,QLabel,
    QPushButton,QInputDialog,QCheckBox,QSizePolicy,QSpinBox,QVBoxLayout,QWidget)

import audio_review
import footage
import production_projects as projects
import qt_audio_review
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
    def __init__(self,browser,items,*,snapshot=None,name=""):
        super().__init__(browser)
        self.w = browser if snapshot else browser.w
        self.snapshot = snapshot
        self.baseline = None
        self.project_name = name
        self.favorites = [[] for _ in items]
        self.labels = [Path(item['rel']).name for item in items]
        if snapshot:
            self.labels = list(snapshot['labels'])
            self.favorites = snapshot['favorites']
        self.items = items
        self.proxies = list(snapshot.get('proxies',[None]*len(items))) if snapshot else [
            getattr(browser,'proxies',{}).get(item['signature']) for item in items]
        self.names = [f"{i+1:02}  {title}" for i,title in enumerate(self.labels)]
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
            btn = self.w.button(line,title,fn)
            btn.setAutoDefault(False)
            return btn
        self.proxy_btn = button(top,'Proxies…',self.generate_proxies)
        self.save_btn = button(top,'Save project…',self.save_project)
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
        self.use_proxy = QCheckBox('Use proxies')
        self.use_proxy.setChecked(True)
        self.use_proxy.setVisible(any(self.proxies))
        self.use_proxy.clicked.connect(lambda:self.seek(self.pos))
        playbar.addWidget(self.use_proxy)
        self.marks = QComboBox()
        self.marks.setMinimumContentsLength(15)
        self.marks.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.marks.activated.connect(self.jump)
        playbar.addWidget(self.marks)
        self.listen = QComboBox()
        self.listen.activated.connect(self.monitor)
        playbar.addWidget(self.listen)
        button(playbar,'Copy group timing',self.copy)
        self.export_btn = button(playbar,'Export timeline…',self.export_timeline)
        self.lanes = Lanes(self)
        layout.addWidget(self.lanes)
        edit = row(layout)
        self.track = QComboBox()
        self.track.currentIndexChanged.connect(self.select)
        edit.addWidget(self.track,1)
        for picker in (self.track,self.listen,self.group):
            picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            picker.setMinimumContentsLength(14)
        self.rename_btn = button(edit,'Name track…',self.rename_track)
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
        for w in (self.use_proxy,self.proxy_btn,self.export_btn,self.save_btn,self.rename_btn,self.marks,self.auto,self.reset,self.play,self.track,self.group,self.listen,self.lanes):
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
                    self.descriptions = data['descriptions']
                    if min(self.durations)<=0: return self.failed(key,p,'A track has no duration. Reopen without it.')
                    if self.snapshot and self.durations!=self.snapshot['durations']:
                        return self.failed(key,p,'Recording duration changed. Recheck the originals.')
                    self.enable(True)
                    if self.snapshot:
                        self.resume()
                    else:
                        try:
                            self.favorites = [footage.ranges(self.w.directory,item,duration)
                                              for item,duration in zip(self.items,self.durations)]
                        except Exception as exc:
                            return self.failed(key,p,'Cannot load favorites. '+str(exc))
                        self.restore()
                    self.baseline = self.layout_key()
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
                                name = badge.fontMetrics().elidedText(self.names[i],Qt.ElideMiddle,max(40,pane.width()-190))
                                badge.setText(name+' · '+frame.get('decoder','CPU')+(' · Proxy   ' if frame.get('proxy') else '   ')+timecode(round(frame['at']*1000)))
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
        self.marks.clear()
        self.marks.addItem('Track favorites')
        i,start = self.rows[index]
        for a,b in self.favorites[i]:
            self.marks.addItem(timecode(a)+' – '+timecode(b),a)
        self.lanes.update()

    def jump(self,index):
        if index>0:
            start = self.rows[self.track.currentIndex()][1]
            self.seek(start-self.origin+self.marks.itemData(index))

    def rename_track(self):
        self.pause()
        lane = self.track.currentIndex()
        i = self.rows[lane][0]
        text,ok = QInputDialog.getText(self,'Name track','Camera or recorder label',text=self.labels[i])
        if not ok: return
        text = text.strip()
        if not text or len(text)>100 or not text.isprintable():
            self.status.setText('Use 1–100 printable characters.')
            return
        self.labels[i] = text
        self.names[i] = f'{i+1:02}  {text}'
        self.track.setItemText(lane,self.names[i])
        self.listen.setItemText(lane+1,'Listen · '+self.names[i])
        if lane==0:
            k = self.group.currentIndex()
            self.group.setItemText(k,f'Group {k+1}  ·  {len(self.rows)} tracks  /  '+self.names[i])
        self.display(self.pos)

    def layout_key(self):
        return json.dumps([self.labels,self.groups,self.proxies])

    def done(self,result):
        if self.decoder and self.baseline is not None and self.baseline!=self.layout_key():
            self.pause()
            if not self.w.confirm('Discard timeline changes?',
                    'Track labels, placements or proxy links have changed. Close without saving? Choose No to return and save a revision.'):
                return
        super().done(result)

    def state(self):
        return dict(version=1,items=self.items,proxies=self.proxies,labels=self.labels,favorites=self.favorites,
                    durations=self.durations,groups=self.groups,waves=self.waves,
                    group=self.group.currentIndex(),track=self.track.currentIndex(),pos=self.pos)

    def save_project(self):
        self.pause()
        name,ok = QInputDialog.getText(self,'Save project','Project name · Each save creates a revision',
                                     text=self.project_name or Path(self.items[0]['rel']).stem)
        if not ok or not self.decoder: return
        revision = projects.save(self.w.directory,name,self.state())
        self.baseline = self.layout_key()
        self.project_name = name.strip()
        self.setWindowTitle('Berserk Studios   /   '+self.project_name+f'   /   #{revision}')
        self.status.setText(f'Saved {self.project_name} · Revision #{revision} · Reopen from Media catalog → Projects.')

    def resume(self):
        data = self.snapshot
        self.snapshot = None
        self.waves = data['waves']
        self.populate(data['groups'])
        self.group.setCurrentIndex(data['group'])
        self.track.setCurrentIndex(data['track'])
        self.seek(data['pos'])
        self.setWindowTitle('Berserk Studios   /   '+self.project_name)
        self.status.setText('Restored '+self.project_name+' · Paused and muted. Save project to keep changes.')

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
        if not qt_audio_review.install(self.w,self,self.status,'numpy','audio sync'):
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

    def generate_proxies(self):
        import qt_proxies
        self.pause()
        indices = [i for i,_ in self.rows if 'width' in self.descriptions[i]]
        if not indices:
            self.status.setText('This group has no camera tracks.')
            return
        links = qt_proxies.show(self,[self.items[i] for i in indices])
        for j,link in links.items(): self.proxies[indices[j]] = link
        if links and self.decoder:
            self.use_proxy.show()
            self.use_proxy.setChecked(True)
            self.status.setText('Proxy previews enabled. Save project to keep these links. Originals remain required.')
            self.seek(self.pos)

    def export_timeline(self):
        import qt_nle_export
        qt_nle_export.show(self)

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
        if index and not qt_audio_review.install(self.w,self,self.status,'miniaudio','audio playback',audio_review.VERSION):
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
        self.decoder.write(json.dumps(dict(positions=self.pending,proxies=self.proxies if self.use_proxy.isChecked() else [])).encode()+b'\n')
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
