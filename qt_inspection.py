"""Read-only linked inspection of two online catalog photos."""
import base64
import json
import math
from pathlib import Path

from PySide6.QtCore import Qt,QTimer,QProcess,QRectF
from PySide6.QtGui import QPixmap,QPainter,QColor,QPen,QShortcut
from PySide6.QtWidgets import (QLabel,QDialog,QVBoxLayout,QCheckBox,
                               QSizePolicy,QWidget,QDoubleSpinBox,QComboBox)

import qt_media
import raw_engine
from qt_tools import label,row


def unpack(value):
    pix = QPixmap()
    if not pix.loadFromData(base64.b64decode(value),'PNG'): raise ValueError('Invalid crop response.')
    return pix


def outline(pix,rect,color):
    painter = QPainter(pix)
    painter.setPen(QPen(Qt.black,3))
    painter.drawRect(rect)
    painter.setPen(QPen(QColor(color),1))
    painter.drawRect(rect)
    painter.end()


class Navigator(QLabel):
    def __init__(self,move):
        super().__init__()
        self.move = move
        self.setFixedSize(172,108)
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(Qt.CrossCursor)
        self.setToolTip('Click a point to inspect the same relative position in both photos.')

    def update_view(self,info):
        pix = unpack(info['overview']).scaled(self.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation)
        w,h = info['size']
        x,y,r,b = info['rect']
        rect = QRectF(x*pix.width()/w,y*pix.height()/h,(r-x)*pix.width()/w,(b-y)*pix.height()/h)
        outline(pix,rect.adjusted(0,0,-1,-1),'white')
        self.setPixmap(pix)

    def mousePressEvent(self,event):
        pix = self.pixmap()
        if not pix or pix.isNull(): return
        x = (event.position().x()-(self.width()-pix.width())/2)/pix.width()
        y = (event.position().y()-(self.height()-pix.height())/2)/pix.height()
        if 0<=x<=1 and 0<=y<=1: self.move(x,y)


class Histogram(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(108)
        self.setMinimumWidth(160)
        self.bins = None
        self.setToolTip('Full image · red, green and blue channels · log pixel count · 0 at left, 255 at right')

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.fillRect(self.rect(),QColor('#090909'))
        if self.bins:
            scale = (self.height()-8)/math.log1p(max(self.bins))
            painter.setCompositionMode(QPainter.CompositionMode_Plus)
            for i,color in enumerate(('#f34444','#35d046','#4476fb')):
                painter.setPen(QPen(QColor(color),1))
                last = None
                for x,count in enumerate(self.bins[i*256:(i+1)*256]):
                    pt = (round(x*(self.width()-1)/255),self.height()-3-round(math.log1p(count)*scale))
                    if last is not None: painter.drawLine(*last,*pt)
                    last = pt
        painter.end()


class Panel:
    def __init__(self,layout,item,move):
        column = QVBoxLayout()
        layout.addLayout(column,1)
        title = label(column,item.get('display','')+Path(item['rel']).name,'brand')
        title.setToolTip(item['rel'])
        title.setMaximumHeight(46)
        self.canvas = QLabel('Reading original…')
        self.canvas.setAlignment(Qt.AlignCenter)
        self.canvas.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
        self.canvas.setMinimumHeight(244)
        self.canvas.setStyleSheet('background:#060606')
        column.addWidget(self.canvas,1)
        self.stats = label(column,'')
        bar = row(column)
        self.navigator = Navigator(move)
        self.graph = Histogram()
        bar.addWidget(self.navigator)
        bar.addWidget(self.graph,1)
        self.summary = label(column,'')
        self.info = {}

    def display(self,data):
        self.info.update(data)
        pic = unpack(data['crop'])
        x,y,r,b = data['rect']
        left,top,right,bottom = data['focus']
        outline(pic,QRectF(left-x,top-y,right-left-1,bottom-top-1),'#71f5fa')
        pic.setDevicePixelRatio(self.canvas.devicePixelRatioF())
        if 'fit' in data:
            pic = unpack(data['fit'])
        self.canvas.setPixmap(pic)
        sharp = data['sharpness']
        score = 'Uncertain' if sharp is None else f'{sharp}/100'
        self.stats.setText(f"Focus {score}   ·   Crop at {x}, {y}   ·   {data['clipped']/((r-x)*(b-y)):.2%} at limit")
        if 'fit' in data:
            self.stats.setText('Full frame · Rendered RGB')
        self.navigator.update_view(self.info)
        if 'histogram' in data:
            self.graph.bins = data['histogram']
            self.graph.update()
            w,h = data['size']
            counts = '   '.join(f'{c} {n/(w*h):.2%}' for c,n in zip('RGB',data['saturated']))
            self.summary.setText(f'{w} × {h}   ·   Full frame at 255   ·   {counts}')


class Inspection(QDialog):
    def __init__(self,parent,items,*,studio=False):
        super().__init__(parent)
        self.setWindowTitle('Berserk Studios   /   Inspect originals')
        self.studio = studio
        self.resize(980,750 if studio else 700)
        self.setMinimumWidth(800)
        self.center = (.5,.5)
        self.items = items
        self.eye = None
        self.busy = self.pending = self.closed = False
        body = QVBoxLayout(self)
        top = row(body)
        label(top,'RAW studio' if studio else 'Originals   /   100%','title')
        if studio:
            self.fit = QCheckBox('Fit frame')
            self.fit.setChecked(True)
            top.addWidget(self.fit)
        top.addStretch()
        self.overlay = QCheckBox('Highlight clipping')
        self.overlay.toggled.connect(self.request)
        top.addWidget(self.overlay)
        if all(item.get('portrait',{}).get('eyes') for item in items):
            self.eye = 0
            def aim(index):
                self.eye = index
                self.request()
            qt_media.button(top,'Left eye',lambda:aim(0))
            qt_media.button(top,'Right eye',lambda:aim(1))
        qt_media.button(top,'Center',lambda:self.move_to(.5,.5))
        qt_media.button(top,'Close' if studio else 'Back to stack',self.accept)
        if studio:
            tools = row(body)
            label(tools,'Left preview')
            self.ev = QDoubleSpinBox()
            self.ev.setRange(-2,3)
            self.ev.setSingleStep(.25)
            self.ev.setSuffix(' EV')
            self.ev.setKeyboardTracking(False)
            tools.addWidget(self.ev)
            self.balance = QComboBox()
            self.balance.addItems(raw_engine.BALANCES)
            tools.addWidget(self.balance)
            self.recover = QCheckBox('Reconstruct highlights')
            tools.addWidget(self.recover)
            def reset():
                self.ev.setValue(0)
                self.balance.setCurrentIndex(0)
                self.recover.setChecked(False)
                self.request()
            qt_media.button(tools,'Reset',reset)
            self.debounce = QTimer(self)
            self.debounce.setSingleShot(True)
            self.debounce.timeout.connect(self.request)
            for signal in (self.ev.valueChanged,self.balance.currentIndexChanged,self.recover.toggled):
                signal.connect(lambda *_:self.debounce.start(300))
            self.overlay.setEnabled(False)
            def toggle():
                self.overlay.setEnabled(not self.fit.isChecked())
                self.request()
            self.fit.toggled.connect(toggle)
            prefix = 'As shot · ' if items[0]['rel']==items[1]['rel'] else 'JPEG · '
            self.items = items = [dict(items[0],display='RAW · '),dict(items[1],display=prefix)]
        self.status = label(body,'Reading originals…','guide')
        pair = row(body)
        body.setStretchFactor(pair,1)
        self.panels = [Panel(pair,item,self.move_to) for item in items]
        if studio:
            label(body,'Preview only. Uncheck Fit frame for linked 100% crops and clipping. '
                       'Highlight reconstruction estimates missing color. Originals and sidecars stay unchanged.')
        else: label(body,'Click either overview to aim both crops. Arrow keys pan. Cyan outlines the focus sample. '
                   'Magenta marks crop pixels where any decoded RGB channel reaches 255. '
                   'Histograms show full-frame counts on a log scale. RAW photos use a rendered preview.')
        for key,dx,dy in [('Left',-1,0),('Right',1,0),('Up',0,-1),('Down',0,1)]:
            QShortcut(key,self,activated=lambda a=dx,b=dy:self.pan(a,b))
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda:self.fail('Reading the originals timed out.'))
        self.proc = QProcess(self)
        self.proc.setStandardErrorFile(QProcess.nullDevice())
        self.proc.readyReadStandardOutput.connect(self.receive)
        self.proc.errorOccurred.connect(lambda _:self.fail('Decoder unavailable. Check the optional media tools.'))
        self.proc.finished.connect(lambda *_:self.fail('Decoder stopped. Check the files and available memory.'))
        self.finished.connect(self.stop)
        self.proc.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'original_inspection.py')])
        self.request()

    def move_to(self,x,y):
        self.eye = None
        self.center = (max(0,min(1,x)),max(0,min(1,y)))
        self.request()

    def pan(self,dx,dy):
        if not self.panels[0].info: return
        w,h = self.panels[0].info['size']
        self.move_to(self.center[0]+dx*64/w,self.center[1]+dy*64/h)

    def request(self):
        if self.closed: return
        if self.busy:
            self.pending = True
            return
        self.busy = True
        self.status.setText('Reading original pixels…')
        payload = dict(center=self.center,overlay=self.overlay.isChecked())
        if self.eye is not None:
            payload['centers'] = [item['portrait']['eyes'][self.eye] for item in self.items]
            self.center = payload['centers'][0]
        if self.studio:
            self.debounce.stop()
            payload.update(raw=dict(ev=self.ev.value(),balance=self.balance.currentText(),recover=self.recover.isChecked()),
                           fit=self.fit.isChecked())
        if not self.panels[0].info:
            payload['items'] = [dict(uid=r['uid'],rel=r['rel'],sig=json.loads(r['signature'])) for r in self.items]
        self.proc.write(json.dumps(payload).encode()+b'\n')
        self.timer.start(90000 if self.studio else 30000)

    def receive(self):
        if self.closed or not self.proc.canReadLine(): return
        self.timer.stop()
        try:
            reply = json.loads(bytes(self.proc.readLine()))
            if 'error' in reply:
                self.fail(reply['error'])
                return
            for panel,data in zip(self.panels,reply['images']): panel.display(data)
        except (ValueError,KeyError,TypeError):
            self.fail('Unreadable image response.')
            return
        self.busy = False
        self.status.setText(self.panels[0].info.get('balance','') if self.studio else
                            'Eye locations estimated independently · Click either overview to resume linked navigation.' if self.eye is not None else
                            'Linked by relative position · Focus estimates use original pixels before highlighting.')
        if self.pending:
            self.pending = False
            self.request()

    def fail(self,message):
        if self.closed: return
        self.stop()
        self.status.setText(message)
        for panel in self.panels:
            panel.canvas.setText('Original unavailable')
            panel.navigator.clear()
            panel.graph.bins = None
            panel.graph.update()
            panel.summary.clear()
            panel.stats.clear()

    def stop(self):
        if self.closed: return
        self.closed = True
        self.busy = False
        self.timer.stop()
        if self.proc.state()!=QProcess.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(1500)
