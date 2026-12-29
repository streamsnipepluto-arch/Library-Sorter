"""Read-only Qt filmstrip. Keep only the current strip and one large preview."""
from datetime import datetime
import json
from importlib import metadata
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import Qt,QProcess,QTimer,QByteArray
from PySide6.QtGui import QPixmap,QShortcut
from PySide6.QtWidgets import (QDialog,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,
    QSlider,QSizePolicy,QFrame)

import berserk_brand as brand
import creative
import duplicates
import import_sessions
import pipelines

PACKAGES = {'av':'16.1.0','Pillow':'12.2.0','pillow-heif':'1.3.0'}
ROOT = Path(__file__).resolve().parent
PYTHON = Path(sys.executable)
if PYTHON.name.lower()=='pythonw.exe': PYTHON = PYTHON.with_name('python.exe')
STRIP = 7


def installed():
    try: return all(metadata.version(k)==v for k,v in PACKAGES.items())
    except metadata.PackageNotFoundError: return False


def prepare(rows,install,progress,cancel):
    if install:
        if sys.prefix==sys.base_prefix: raise ValueError('Open Library Sorter with Start.cmd to install preview tools privately.')
        progress('Installing media preview tools…')
        result = subprocess.run([str(PYTHON),'-I','-m','pip','install','--disable-pip-version-check',
            '--only-binary=:all:',*(k+'=='+v for k,v in PACKAGES.items())],capture_output=True,
            timeout=300,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode or not installed():
            raise ValueError('Media tools could not install. Check your connection and Python version.')
    progress('Ordering media by capture time…')
    ordered = []
    for r in rows:
        duplicates.checkpoint(cancel)
        if creative.MEDIA.get(r.src.suffix[1:].lower()) not in ('05_Media/01_Photography','05_Media/02_Videography'):
            continue
        capture = r.still or r.media
        when = datetime.max
        if pipelines.shooting_day(capture)!='Undated':
            when = datetime.fromisoformat(capture.date).replace(tzinfo=None)
        ordered.append((when,str(r.src).casefold(),r))
    ordered.sort(key=lambda entry:entry[:2])
    return [entry[2] for entry in ordered]


def browse(window,rows,selected):
    def open_browser(items):
        if not items:
            window.status.setText('No photos or video in this preview filter.')
            return
        index = next((i for i,r in enumerate(items) if r is selected),0)
        box = Browser(window,items,index)
        try: box.exec()
        finally:
            box.stop()
            box.deleteLater()
    install = not installed()
    if install and not window.confirm('Install media preview tools?',
            'Download PyAV, Pillow and pillow-heif from PyPI into the private app environment? '
            'Preview decoding runs locally. Cancel to keep using the file list.'): return
    window.job('Preparing filmstrip',lambda p,c:prepare(rows,install,p,c),open_browser)


def text(layout,value,kind='sub'):
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setText(value)
    label.setObjectName(kind)
    label.setWordWrap(True)
    layout.addWidget(label)
    return label


def line(layout):
    bar = QHBoxLayout()
    layout.addLayout(bar)
    return bar


def button(layout,name,fn):
    b = QPushButton(name)
    b.setAutoDefault(False)
    b.clicked.connect(lambda _:fn())
    layout.addWidget(b)
    return b


class Browser(QDialog):
    def __init__(self,parent,rows,index=0):
        super().__init__(parent)
        self.rows = rows
        self.index = -1
        self.block = -1
        self.busy = None
        self.large = None
        self.pix = None
        self.pending = []
        self.closed = False
        self.setWindowTitle('Berserk Studios   /   Visual media browser')
        self.resize(min(parent.width()-30,1260),min(parent.height()-30,850))
        self.setMinimumSize(800,520)
        body = QVBoxLayout(self)
        top = line(body)
        logo = text(top,'')
        logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(40,40,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        text(top,'Media browser','title')
        top.addStretch()
        self.count = text(top,'')
        button(top,'Close',self.accept)
        middle = line(body)
        body.setStretchFactor(middle,1)
        self.canvas = text(middle,'')
        self.canvas.setAlignment(Qt.AlignCenter)
        self.canvas.setStyleSheet('background:#050505;border:1px solid #262626;border-radius:8px')
        self.canvas.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        middle.setStretchFactor(self.canvas,1)
        side = QFrame()
        side.setObjectName('panel')
        side.setFixedWidth(270)
        middle.addWidget(side)
        details = QVBoxLayout(side)
        details.setSpacing(8)
        self.name = text(details,'','brand')
        text(details,'CAPTURE','eyebrow')
        self.capture = text(details,'')
        text(details,'DEVICE','eyebrow')
        self.camera = text(details,'')
        text(details,'FILE','eyebrow')
        self.info = text(details,'')
        self.resolution = text(details,'')
        text(details,'PLANNED ACTION','eyebrow')
        self.action = text(details,'')
        details.addStretch()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0,1000)
        self.slider.setStyleSheet('QSlider::groove:horizontal{height:4px;background:#393939;}'
                                  'QSlider::sub-page:horizontal{background:white;}'
                                  'QSlider::handle:horizontal{background:white;width:12px;margin:-5px 0;border-radius:5px;}')
        self.slider.setAccessibleName('Video frame position')
        body.addWidget(self.slider)
        self.slider.valueChanged.connect(self.scrub)
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.request)
        strip = line(body)
        self.back = button(strip,'‹',lambda:self.select(self.index-1))
        self.tiles = []
        self.labels = []
        for j in range(STRIP):
            item = QVBoxLayout()
            strip.addLayout(item,1)
            tile = button(item,'',lambda n=j:self.select(self.block+n))
            tile.setFixedHeight(91)
            tile.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            caption = text(item,'','eyebrow')
            caption.setAlignment(Qt.AlignCenter)
            caption.setWordWrap(False)
            caption.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            self.labels.append(caption)
            tile.setStyleSheet('QPushButton {padding:3px;border:2px solid #292929;}'
                               'QPushButton:checked {border:2px solid white;background:#333;}'
                               'QPushButton:disabled {border:none;background:transparent;}')
            tile.setCheckable(True)
            self.tiles.append(tile)
        self.forward = button(strip,'›',lambda:self.select(self.index+1))
        text(body,'←  →   Browse by recorded local time   ·   Undated last   ·   Silent frame previews   ·   Read only','eyebrow')
        for key,delta in [('Left',-1),('Right',1)]:
            QShortcut(key,self,activated=lambda d=delta:self.select(self.index+d))
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.expire)
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.receive)
        self.proc.readyReadStandardError.connect(self.proc.readAllStandardError)
        self.proc.finished.connect(self.exited)
        self.proc.errorOccurred.connect(self.failed)
        self.select(index)

    def select(self,index):
        if not 0<=index<len(self.rows): return
        self.index = index
        self.back.setEnabled(index>0)
        self.forward.setEnabled(index+1<len(self.rows))
        self.count.setText(f'{index+1:,} / {len(self.rows):,}')
        block = index//STRIP*STRIP
        if self.block!=block:
            self.block = block
            self.pending = []
            for j,b in enumerate(self.tiles):
                i = block+j
                b.setEnabled(i<len(self.rows))
                b.setIcon(QPixmap())
                b.setText('')
                self.labels[j].setText('')
                b.setToolTip('')
                if i<len(self.rows):
                    path = self.rows[i].src
                    b.setText(path.suffix[1:].upper())
                    b.setToolTip(path.name)
                    r = self.rows[i]
                    capture = r.still or r.media
                    stamp = capture.date[11:19] if pipelines.shooting_day(capture)!='Undated' else 'Undated'
                    self.labels[j].setText(path.suffix[1:].upper()+' · '+stamp)
                    self.pending.append(i)
        for j,b in enumerate(self.tiles): b.setChecked(j==index-block)
        r = self.rows[index]
        name = r.src.name
        self.name.setText(name if len(name)<54 else name[:24]+'…'+name[-25:])
        self.name.setToolTip(str(r.src))
        media = r.media
        self.capture.setText(' · '.join(filter(None,(media.date,media.source,media.status,media.alternative))) if media else 'Unknown')
        camera = ' · '.join(import_sessions.device(r))
        self.camera.setText(camera if len(camera)<100 else camera[:96]+'…')
        self.camera.setToolTip(camera)
        self.info.setText(f'{r.src.suffix[1:].upper()}  /  {duplicates.size_text(r.sig[2])}')
        self.resolution.clear()
        self.action.setText(f'{r.operation or "Manual"} · {r.status} · '+('Checked' if r.checked else 'Unchecked'))
        self.action.setToolTip(str(r.dst) if r.folder else r.reason)
        self.slider.hide()
        self.slider.blockSignals(True)
        self.slider.setValue(0)
        self.slider.blockSignals(False)
        self.debounce.stop()
        self.request()

    def scrub(self):
        self.large = None
        self.debounce.start(150)

    def request(self):
        self.pix = None
        self.canvas.setText('Loading frame…')
        self.large = (self.index,False,self.slider.value())
        self.pump()

    def pump(self):
        if self.closed or self.busy or not (self.large or self.pending): return
        self.busy = self.large or (self.pending.pop(0),True,0)
        self.large = None
        index,thumb,position = self.busy
        r = self.rows[index]
        payload = dict(path=str(r.src),uid=r.volume,sig=r.sig,thumb=thumb,fraction=position/1000)
        if self.proc.state()==QProcess.NotRunning:
            self.proc.start(str(PYTHON),['-I','-B',str(ROOT/'media_decoder.py')])
        self.proc.write(json.dumps(payload).encode()+b'\n')
        self.timeout.start(12000)

    def receive(self):
        if not self.proc.canReadLine() or not self.busy or self.closed: return
        try: result = json.loads(bytes(self.proc.readLine()))
        except ValueError: result = {'error':'Unreadable frame'}
        self.complete(result)

    def complete(self,result):
        self.timeout.stop()
        i,thumb,position = self.busy
        self.busy = None
        pic = QPixmap()
        valid = 'data' in result and pic.loadFromData(QByteArray.fromBase64(result['data'].encode()),'JPEG')
        if thumb and self.block<=i<self.block+STRIP and valid:
            self.thumbnail(i,pic)
        if not thumb and i==self.index and position==self.slider.value():
            if valid:
                self.pix = pic
                self.fit()
                self.thumbnail(i,pic)
                if i in self.pending: self.pending.remove(i)
                size = f"{result['width']} × {result['height']}"
                if result['duration']>0:
                    self.slider.show()
                    size += f"  ·  {result['at']:.1f} / {result['duration']:.1f} s"
                self.resolution.setText(size)
            else:
                self.resolution.clear()
                self.canvas.setText(result.get('error','Frame unavailable'))
                tile = self.tiles[i-self.block]
                tile.setIcon(QPixmap())
                tile.setText(self.rows[i].src.suffix[1:].upper())
        QTimer.singleShot(0,self.pump)

    def thumbnail(self,i,pic):
        from PySide6.QtGui import QIcon
        from PySide6.QtCore import QSize
        tile = self.tiles[i-self.block]
        tile.setText('')
        tile.setIcon(QIcon(pic.scaled(160,84,Qt.KeepAspectRatio,Qt.SmoothTransformation)))
        tile.setIconSize(QSize(max(60,tile.width()-10),80))

    def fit(self):
        if self.pix:
            self.canvas.setPixmap(self.pix.scaled(self.canvas.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'canvas'): self.fit()

    def expire(self):
        self.proc.kill()

    def failed(self,error):
        if error==QProcess.FailedToStart: self.exited()

    def exited(self):
        if not self.closed and self.busy:
            self.complete({'error':'Decoder stopped or timed out. Metadata only.'})

    def stop(self):
        self.closed = True
        self.debounce.stop()
        self.timeout.stop()
        if self.proc.state()!=QProcess.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(1000)
