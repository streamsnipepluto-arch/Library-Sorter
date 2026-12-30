"""Manual review of local angle recommendations before editing."""
from base64 import b64decode
from threading import Event

from PySide6.QtCore import Qt,QThread,Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog,QFileDialog,QLabel,QVBoxLayout,QHeaderView

import berserk_brand as brand
import camera_angles as angles
import duplicates
from qt_shoot_alignment import stamp,elapsed
from qt_tools import fill,label,row,table


class Analysis(QThread):
    message = Signal(str)

    def __init__(self,task):
        super().__init__()
        self.task = task
        self.stop = Event()
        self.result = self.error = None

    def run(self):
        try: self.result = self.task(self.message.emit,self.stop)
        except duplicates.Cancelled: pass
        except Exception as exc: self.error = str(exc)


def run(parent,bundle,batch,previews):
    return background(parent,lambda p,c:angles.analyze(bundle,batch,p,c,previews))


def background(parent,task):
    worker = Analysis(task)
    class Progress(QDialog):
        def reject(self):
            worker.stop.set()
            status.setText('Stopping analysis…')
    box = Progress(parent)
    box.setWindowTitle('Berserk Studios   /   Checking footage')
    body = QVBoxLayout(box)
    status = label(body,'Checking local footage…')
    box.setMinimumWidth(360)
    from PySide6.QtWidgets import QPushButton
    cancel = QPushButton('Stop')
    cancel.clicked.connect(box.reject)
    body.addWidget(cancel)
    worker.message.connect(status.setText)
    worker.finished.connect(box.accept)
    worker.start()
    try: box.exec()
    finally:
        if worker.isRunning(): worker.stop.set()
        worker.wait()
        box.deleteLater()
    if worker.error: raise ValueError(worker.error)
    return None if worker.stop.is_set() else worker.result


def show(w,parent,bundle,data,selected,cache):
    import qt_media,qt_audio_review
    windows = list(angles.windows(data))
    if not windows: raise ValueError('No overlapping recordings with known durations.')
    start = selected.start if selected else windows[0].start
    index = next((i for i,x in enumerate(windows) if x.end>start),0)
    page = index//angles.PAGE
    box = QDialog(parent)
    box.setObjectName('angleReview')
    box.setWindowTitle('Berserk Studios   /   Camera angle selection')
    box.finished.connect(box.deleteLater)
    box.resize(min(1120,w.width()-32),min(770,w.height()-30))
    body = QVBoxLayout(box)
    body.setContentsMargins(18,14,18,14)
    body.setSpacing(10)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(14)
    label(head,'Camera angle selection','title')
    head.addStretch()
    label(head,data.basis,'eyebrow').setWordWrap(False)
    controls = row(body)
    previous = w.button(controls,'Previous',lambda:display(page-1))
    count = label(controls,'')
    following = w.button(controls,'Next',lambda:display(page+1))
    controls.addStretch()
    def analyze(remaining=False):
        targets = [x for x in windows if x.start not in cache] if remaining else batch
        if remaining and not w.confirm('Analyze remaining angles?',
                f'Read {len(targets)} overlap windows locally? Large shoots can take several minutes. You can stop the scan. Only the current page retains new thumbnails.'): return
        for name in ('av','Pillow'):
            if not qt_audio_review.install(w,box,info,name,'angle review',qt_media.PACKAGES[name]): return
        results = run(box,bundle,targets,{x.start for x in batch})
        if not results: return
        for r in results:
            old = cache.get(r.window.start)
            if old and old.override is not None and 'error' not in r.rows[old.override]:
                r.override = old.override
            cache[r.window.start] = r
        display(page,view.currentRow())
    rest = w.button(controls,'Analyze remaining…',lambda:analyze(True))
    analyze_button = w.button(controls,'Analyze page',analyze,'primary')
    view = table(body,['Suggested angle','Start','Duration','Decision','Evidence'])
    view.setMinimumHeight(105)
    info = label(body,'','brand')
    scores = table(body,['Camera','Score','Detail','Exposure','Stability','Audio','Frame'])
    scores.setMinimumHeight(145)
    scores.verticalHeader().setDefaultSectionSize(70)
    scores.horizontalHeader().setSectionResizeMode(6,QHeaderView.Fixed)
    scores.setColumnWidth(6,138)
    note = label(body,'','guide')
    note.setMaximumHeight(58)
    actions = row(body)
    w.button(actions,'Back to timeline',box.reject)
    def assemble():
        import qt_rough_cut
        qt_rough_cut.show(w,box,bundle,data,cache)
    w.button(actions,'Rough cut…',assemble,'primary')
    actions.addStretch()
    batch = []
    def current():
        i = view.currentRow()
        return cache.get(batch[i].start) if 0<=i<len(batch) else None
    def choose(reset=False):
        r = current()
        if not r: return
        i = scores.currentRow()
        if not reset and (i<0 or 'error' in r.rows[i]): return
        r.override = None if reset else i
        display(page,view.currentRow())
    use = w.button(actions,'Use selected angle',choose)
    reset = w.button(actions,'Reset choice',lambda:choose(True))
    def export():
        path,_ = QFileDialog.getSaveFileName(box,'Export analyzed windows with local file paths',
                                            'Camera-angles.json','JSON (*.json)')
        if path:
            angles.export(path,[cache[k] for k in sorted(cache)],data.names,data.basis)
            note.setText(f'Saved {len(cache)} analyzed windows with local paths · {path}')
    save = w.button(actions,'Export analyzed…',export)
    def inspect():
        r,i = current(),scores.currentRow()
        use.setEnabled(bool(r and i>=0 and 'error' not in r.rows[i]))
        reset.setEnabled(bool(r and r.override is not None))
        if r and i>=0:
            clip = r.window.clips[i]
            message = r.rows[i].get('error',f'Source in {elapsed(r.window.start-clip.start)}')
            text = f'{message}    /    {clip.path}'
        else: text = 'Analysis reads local samples only. Picks never change ingest or edit your files.'
        note.setText(text)
        note.setToolTip(text)
    def details():
        r = current()
        scores.blockSignals(True)
        metrics = ('score','detail','exposure','steady','audio')
        fill(scores,[(data.names[c.track],*(v.get(k) if v.get(k) is not None else '—' for k in metrics),'')
                     for c,v in zip(r.window.clips,r.rows)] if r else [])
        if r:
            audio = all(v.get('audio') is not None for v in r.rows)
            info.setText(('Visual + audio' if audio else 'Visual only')+
                         '    /    Higher scores are better. Subject movement can lower stability.')
            for i,v in enumerate(r.rows):
                if 'preview' in v:
                    pix = QPixmap()
                    pix.loadFromData(b64decode(v['preview']))
                    frame = QLabel()
                    frame.setAlignment(Qt.AlignCenter)
                    frame.setPixmap(pix.scaled(128,66,Qt.KeepAspectRatio,Qt.SmoothTransformation))
                    scores.setCellWidget(i,6,frame)
            if not any('preview' in v for v in r.rows):
                info.setText('Select a row for details. Reanalyze this page for available frame previews.')
            scores.selectRow(r.choice if r.choice is not None else 0)
        else: info.setText('Analyze this page to compare picture and sound near the middle of each overlap window.')
        scores.blockSignals(False)
        inspect()
    def describe(x):
        r = cache.get(x.start)
        def name(i): return data.names[x.clips[i].track] if i is not None else 'Review'
        return (name(r.suggested) if r else '—',stamp(x.start),elapsed(x.end-x.start),
                'Manual · '+name(r.override) if r and r.override is not None else
                'Suggested' if r and r.suggested is not None else 'Review' if r else 'Pending',
                r.reason if r else f'{len(x.clips)} clips')
    def display(number,selected_row=0):
        nonlocal page,batch
        page = number
        batch = windows[page*angles.PAGE:(page+1)*angles.PAGE]
        previous.setEnabled(page>0)
        following.setEnabled((page+1)*angles.PAGE<len(windows))
        count.setText(f'Page {page+1} of {(len(windows)+angles.PAGE-1)//angles.PAGE}    /    {len(cache)} of {len(windows)} analyzed')
        save.setEnabled(bool(cache))
        rest.setEnabled(len(cache)<len(windows))
        analyze_button.setText('Reanalyze page' if batch[0].start in cache else 'Analyze page')
        view.blockSignals(True)
        fill(view,[describe(x) for x in batch])
        view.selectRow(max(0,selected_row))
        view.blockSignals(False)
        details()
    scores.itemSelectionChanged.connect(inspect)
    view.itemSelectionChanged.connect(details)
    display(page,index%angles.PAGE)
    box.open()
