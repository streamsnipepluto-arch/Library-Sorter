"""Qt filmstrip with local ratings and a pinned comparison frame."""
from datetime import datetime
import json
from importlib import metadata
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import Qt,QProcess,QTimer,QByteArray
from PySide6.QtGui import QPixmap,QShortcut
from PySide6.QtWidgets import (QDialog,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,
    QSlider,QSizePolicy,QFrame,QComboBox,QAbstractItemView)

import berserk_brand as brand
import creative
import duplicates
import import_sessions
import pipelines
import media_ratings as ratings

PACKAGES = {'av':'16.1.0','Pillow':'12.2.0','pillow-heif':'1.3.0'}
ROOT = Path(__file__).resolve().parent
PYTHON = Path(sys.executable)
if PYTHON.name.lower()=='pythonw.exe': PYTHON = PYTHON.with_name('python.exe')
STRIP = 7


def installed():
    try: return all(metadata.version(k)==v for k,v in PACKAGES.items())
    except metadata.PackageNotFoundError: return False


def install_raw(progress):
    import raw_engine
    install_optional(progress,'RAW','rawpy=='+raw_engine.VERSION)


def install_optional(progress,name,package):
    if sys.prefix==sys.base_prefix:
        raise ValueError(f'Use Start.cmd to install {name} tools in the private app environment.')
    progress(f'Installing {name} tools…')
    result = subprocess.run([str(PYTHON),'-I','-m','pip','install','--disable-pip-version-check',
        '--only-binary=:all:',package],capture_output=True,
        timeout=300,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode: raise ValueError(f'{name} installation failed. Check your connection and Python version.')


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
    def prepare_browser(p,c):
        items = prepare(rows,install,p,c)
        return items,ratings.load(window.directory,items)
    def open_browser(result):
        items,marks = result
        if not items:
            window.status.setText('No photos or video in this preview filter.')
            return
        index = next((i for i,r in enumerate(items) if r is selected),0)
        box = Browser(window,items,index,marks)
        try: box.exec()
        finally:
            box.stop()
            box.deleteLater()
        if box.shoot_requested:
            window.organize_shoot(items)
        elif box.quarantine_rows:
            batch = box.quarantine_rows
            window.job('Checking rejected files',lambda p,c:ratings.prepare(window.directory,batch),
                       lambda choices:confirm_move(window,batch,choices))
    install = not installed()
    if install and not window.confirm('Install media preview tools?',
            'Download PyAV, Pillow and pillow-heif from PyPI into the private app environment? '
            'Preview decoding runs locally. Cancel to keep using the file list.'): return
    window.job('Preparing filmstrip',prepare_browser,open_browser)


def confirm_move(window,batch,choices):
    message = (f'Move {len(batch)} rejected file(s) to the local bin? This can break links and frees no space. '
               'Restore in Cleanup. Refresh your preview after moving.\n\n')
    if window.review_text('Review rejected files',message+'\n'.join(str(c.path) for c in choices),'Move to bin'):
        window.staged = None
        window.job('Moving to bin',lambda p,c:ratings.move(window.directory,batch,choices,p),window.bin_done)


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
    def __init__(self,parent,rows,index=0,marks=None):
        super().__init__(parent)
        self.rows = rows
        self.directory = parent.directory
        self.marks = ratings.load(self.directory,rows) if marks is None else marks
        self.quarantine_rows = None
        self.shoot_requested = False
        self.reference = None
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
        self.compare_button = button(top,'Compare  C',self.compare)
        self.compare_button.setEnabled(len(rows)>1)
        QShortcut('C',self,activated=lambda:self.compare())
        button(top,'Review ratings',self.review)
        button(top,'Close',self.accept)
        self.pinned = text(body,'')
        self.pinned.hide()
        middle = line(body)
        body.setStretchFactor(middle,1)
        self.left = text(middle,'')
        self.left.setAlignment(Qt.AlignCenter)
        self.left.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        middle.setStretchFactor(self.left,1)
        self.left.hide()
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
        def organize():
            self.shoot_requested = True
            self.accept()
        button(details,'Organize shoot…',organize)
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
        controls = line(body)
        self.stars = []
        for n in range(6):
            fn = lambda v=n:self.mark(stars=v)
            QShortcut(str(n),self,activated=fn)
            b = button(controls,'☆' if n else 'Clear  0',fn)
            if n:
                b.setAccessibleName(f'{n} stars')
                b.setToolTip(f'{n} stars  ({n})')
                b.setStyleSheet('font-size:19px;padding:2px 6px')
                self.stars.append(b)
        controls.addStretch()
        self.flag = text(controls,'')
        for key,value in [('P','Pick'),('X','Reject'),('U','')]:
            fn = lambda v=value:self.mark(flag=v)
            QShortcut(key,self,activated=fn)
            button(controls,(value or 'Unflag')+'  '+key,fn)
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
        text(body,'← → Browse   ·   1–5 Rate   ·   0 Clear stars   ·   Flags leave transfer checks unchanged, even for rejects.','eyebrow')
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

    def mark(self,**change):
        i = self.index
        def write():
            self.marks[i] = ratings.save(self.directory,self.rows[i],**change)
            self.refresh_marks()
        self.parent().safe(write)

    def refresh_marks(self):
        stars,flag = self.marks.get(self.index,ratings.EMPTY)
        for n,b in enumerate(self.stars,1):
            b.setText('★' if stars>=n else '☆')
        self.flag.setText(flag or 'Unflagged')
        for j,label in enumerate(self.labels):
            n,f = self.marks.get(self.block+j,ratings.EMPTY)
            label.setText('  '.join(filter(None,(f,f'{n} ★' if n else ''))) or label.property('stamp') or '')

    def compare(self):
        if self.reference:
            self.reference = None
            self.left.clear()
            self.left.hide()
            self.pinned.hide()
            self.compare_button.setText('Compare  C')
        elif self.pix and len(self.rows)>1:
            self.reference = self.pix
            path = self.rows[self.index].src
            self.pinned.setText('Left · '+path.name[:32]+'    /    Rate the right preview')
            self.pinned.setToolTip(str(path))
            self.pinned.show()
            self.left.show()
            self.compare_button.setText('End comparison  C')
            self.select(self.index+1 if self.index+1<len(self.rows) else self.index-1)
        QTimer.singleShot(0,self.fit)

    def review(self):
        from qt_tools import table,fill,chosen
        box = QDialog(self)
        box.setWindowTitle('Berserk Studios   /   Review ratings')
        box.resize(min(920,self.width()),min(600,self.height()))
        layout = QVBoxLayout(box)
        bar = line(layout)
        flags = QComboBox()
        flags.addItems(['Rejects','Picks','Unflagged','All media'])
        minimum = QComboBox()
        minimum.addItems(['Any rating']+[f'{n} ★ and up' for n in range(1,6)])
        bar.addWidget(flags)
        bar.addWidget(minimum)
        bar.addStretch()
        count = text(bar,'')
        prev = button(bar,'Previous',lambda:refresh(page-1))
        nxt = button(bar,'Next',lambda:refresh(page+1))
        view = table(layout,['Preview path','Stars','Flag'],'No matching media in this preview.')
        view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        text(layout,'Select rejects in one folder to review a move to the local bin. Flags do not change transfer checks.')
        footer = line(layout)
        show = button(footer,'Show in browser',lambda:self.select(indices[view.currentRow()]))
        show.clicked.connect(box.accept)
        footer.addStretch()
        def request():
            self.quarantine_rows = tuple(self.rows[i] for i in chosen(view,indices))
            box.accept()
        move = button(footer,'Review quarantine…',request)
        button(footer,'Back',box.reject)
        page,indices = 0,[]
        def enable():
            selected = view.selectionModel().selectedRows()
            show.setEnabled(len(selected)==1)
            move.setEnabled(bool(selected) and flags.currentIndex()==0)
        def refresh(number=0):
            nonlocal page,indices
            page = number
            wanted = ('Reject','Pick','',None)[flags.currentIndex()]
            limit = minimum.currentIndex()
            matches = []
            for i in range(len(self.rows)):
                n,f = self.marks.get(i,ratings.EMPTY)
                if n>=limit and (wanted is None or f==wanted): matches.append(i)
            indices = matches[page*200:page*200+200]
            fill(view,[(self.rows[i].src,*self.marks.get(i,ratings.EMPTY)) for i in indices])
            prev.setEnabled(page>0)
            nxt.setEnabled((page+1)*200<len(matches))
            count.setText(f'{len(matches):,} matches · Page {page+1}')
            enable()
        view.itemSelectionChanged.connect(enable)
        for combo in (flags,minimum): combo.currentIndexChanged.connect(lambda _:refresh())
        refresh()
        box.exec()
        box.deleteLater()
        if self.quarantine_rows: self.accept()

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
                self.labels[j].setProperty('stamp','')
                b.setToolTip('')
                if i<len(self.rows):
                    path = self.rows[i].src
                    b.setText(path.suffix[1:].upper())
                    b.setToolTip(path.name)
                    r = self.rows[i]
                    capture = r.still or r.media
                    stamp = capture.date[11:19] if pipelines.shooting_day(capture)!='Undated' else 'Undated'
                    self.labels[j].setProperty('stamp',path.suffix[1:].upper()+' · '+stamp)
                    self.pending.append(i)
        for j,b in enumerate(self.tiles): b.setChecked(j==index-block)
        self.refresh_marks()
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
        if self.reference:
            self.left.setPixmap(self.reference.scaled(self.left.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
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
