"""Versioned edit decisions and sequential editor interchange."""
from bisect import bisect_right
from pathlib import Path

from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QColor,QPainter,QPixmap,QShortcut
from PySide6.QtWidgets import QComboBox,QDialog,QFileDialog,QLabel,QSpinBox,QVBoxLayout,QWidget,QInputDialog,QMessageBox

import berserk_brand as brand
import camera_angles
import nle_export
import rough_cut
import cut_projects as projects
from qt_shoot_alignment import elapsed,stamp
from qt_tools import label,row,table,fill

PAGE = 100


class Strip(QWidget):
    def __init__(self,names):
        super().__init__()
        self.names = names
        self.parts = []
        self.active = -1
        self.setFixedHeight(56)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self,event):
        if not self.parts: return
        t = self.parts[0].start+event.position().x()/self.width()*(self.parts[-1].end-self.parts[0].start)
        self.pick(max(0,bisect_right(self.starts,t)-1))

    def paintEvent(self,event):
        if not self.parts: return
        p = QPainter(self)
        try:
            first = self.parts[0].start
            scale = self.width()/(self.parts[-1].end-first)
            p.fillRect(self.rect(),QColor('#171719'))
            for shot in self.cuts:
                x,width = (shot.start-first)*scale,(shot.end-shot.start)*scale
                shade = 240 if shot.clip and not shot.clip.track else 160 if shot.clip else 42
                p.fillRect(QRectF(x,5,max(1,width-2),32),QColor(shade,shade,shade))
                text = self.names[shot.clip.track] if shot.clip else shot.reason
                p.setPen(QColor('#111111' if shot.clip else '#efefef'))
                if width>46: p.drawText(round(x)+7,26,p.fontMetrics().elidedText(text,Qt.ElideRight,int(width)-15))
            if self.active>=0:
                part = self.parts[self.active]
                p.fillRect(QRectF((part.start-first)*scale,41,max(2,(part.end-part.start)*scale),4),QColor('#ffffff'))
        finally: p.end()


def show(w,parent,bundle,data,cache,state=None,revision=None):
    from qt_camera_angles import background
    import qt_audio_review,qt_media
    windows = list(camera_angles.windows(data,include_all=True))
    if not windows: raise ValueError('No footage with known durations.')
    edits = dict(state.edits) if state else {}
    dirty = False
    class Editor(QDialog):
        def reject(self):
            if dirty:
                answer = QMessageBox.question(self,'Unsaved rough cut','Save your changes before closing?',
                          QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
                if answer==QMessageBox.Cancel: return
                if answer==QMessageBox.Save:
                    w.safe(store)
                    if dirty: return
            super().reject()
    box = Editor(parent)
    box.setWindowTitle('Berserk Studios   /   Rough cut assembly')
    box.setObjectName('roughCut')
    box.finished.connect(box.deleteLater)
    box.resize(min(1150,w.width()-32),min(755,w.height()-36))
    body = QVBoxLayout(box)
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(10)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(46,46,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(16)
    label(head,'Rough cut assembly','title')
    head.addStretch()
    label(head,data.basis,'eyebrow').setWordWrap(False)
    project_line = row(body)
    badge = label(project_line,'','brand')
    def status():
        text = f'{revision.name}    /    Revision {revision.number}' if revision else 'New project'
        badge.setText(text+('    ·    Unsaved changes' if dirty else ''))
    def modified():
        nonlocal dirty
        dirty = True
        status()
    def store(copy=False):
        nonlocal revision,dirty
        name = revision.name if revision else bundle.title
        if copy or not revision:
            name,ok = QInputDialog.getText(box,'Save rough cut','Project name',text=name+(' copy' if copy else ''))
            if not ok: return
        snapshot = projects.State(bundle,data,cache,edits,minimum.value(),rate.currentText(),
                                  target.currentData(),strip.active,mix)
        revision = projects.save(w.directory,name,snapshot,None if copy else revision)
        dirty = False
        status()
        copy_button.setEnabled(True)
    project_line.addStretch()
    copy_button = w.button(project_line,'Save as new project…',lambda:store(True))
    copy_button.setEnabled(revision is not None)
    w.button(project_line,'Save revision',store,'primary')
    shortcut = QShortcut('Ctrl+S',box)
    shortcut.activated.connect(lambda:w.safe(store))
    status()
    controls = row(body)
    label(controls,'Minimum shot')
    minimum = QSpinBox()
    minimum.setRange(0,30)
    minimum.setSuffix(' s')
    minimum.setValue(state.minimum if state else 3)
    controls.addWidget(minimum)
    mix = state.mix if state else None
    def change_mix(value):
        nonlocal mix
        if value!=mix:
            mix = value
            audio.setText('Edit mix…' if mix else 'Master audio…')
            modified()
    def transcript_revision():
        if not revision or dirty:
            if not w.confirm('Save rough cut?', 'Save a revision to link the transcript to this exact edit and audio mix?'):
                return None
            store()
            if not revision or dirty: return None
        return revision

    def preview(offline=False):
        import qt_cut_playback
        for package in (() if offline else ('av','Pillow')):
            if not qt_audio_review.install(w,box,note,package,'cut playback',qt_media.PACKAGES[package]): return
        child = qt_cut_playback.Preview(w,box,bundle,strip.parts,strip.active,mix,change_mix)
        child.transcript.bind(revision,transcript_revision)
        if not offline:
            import qt_visual_timeline
            def apply_changes(changes,index):
                for start,value in changes.items():
                    if value is False: edits.pop(start,None)
                    else: edits[start] = value
                strip.active = index
                modified()
                rebuild()
                return strip.parts
            def commit(index):
                display(index)
                store()
                if not dirty: child.transcript.bind(revision,transcript_revision)
                return None if dirty else revision.number
            qt_visual_timeline.attach(child,bundle,windows,strip.parts,edits,apply_changes,commit)
        child.open()
        return child
    box.preview_cut = preview
    w.button(controls,'Preview cut…',preview).setToolTip('Open the visual timeline and playback monitor')
    def mixer():
        child = preview()
        if child:
            child.mix_tools.show()
            if not mix: child.choose()
    audio = w.button(controls,'Edit mix…' if mix else 'Master audio…',mixer)
    controls.addStretch()
    prev = w.button(controls,'Previous',lambda:display((page-1)*PAGE))
    count = label(controls,'')
    following = w.button(controls,'Next',lambda:display((page+1)*PAGE))
    def jump():
        display(next((i for i in pending if i>strip.active),pending[0]))
    review = w.button(controls,'Next review',jump)
    summary = label(body,'','brand')
    strip = Strip(data.names)
    body.addWidget(strip)
    view = table(body,['Camera','Timeline in','Duration','Source in','Decision','Recording'])
    view.setMinimumHeight(110)
    line = row(body)
    choice = QComboBox()
    choice.setMinimumContentsLength(25)
    choice.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    line.addWidget(choice,1)
    def change(reset=False):
        i = strip.active
        if i<0: return
        if reset: edits.pop(windows[i].start,None)
        else: edits[windows[i].start] = choice.currentData()
        modified()
        rebuild()
    apply = w.button(line,'Apply choice',change)
    reset = w.button(line,'Reset window',lambda:change(True))
    note = label(body,'','guide')
    warning = 'Unknown lengths excluded. ' if any(c.end==c.start for c in data.clips) else ''
    label(body,warning+'Manual choices and source boundaries can shorten shots. XML uses camera audio. Export your mix separately in Preview. Export includes local paths. Save revisions locally with Ctrl+S.')
    actions = row(body)
    w.button(actions,'Back to projects' if state else 'Back to angles',box.reject)
    actions.addStretch()
    target = QComboBox()
    target.addItem('Premiere / Resolve XML','.xml')
    target.addItem('Final Cut Pro FCPXML','.fcpxml')
    actions.addWidget(target)
    rate = QComboBox()
    rate.addItems(list(nle_export.RATES))
    rate.setCurrentText(state.fps if state else '30')
    if state: target.setCurrentIndex(target.findData(state.suffix))
    actions.addWidget(rate)
    label(actions,'fps').setWordWrap(False)
    def export():
        for name in ('av','Pillow'):
            if not qt_audio_review.install(w,box,note,name,'rough cut',qt_media.PACKAGES[name]): return
        suffix = target.currentData()
        path,_ = QFileDialog.getSaveFileName(box,'Export a new timeline','Rough-cut'+suffix,
                     f'Timeline (*{suffix})',options=QFileDialog.DontConfirmOverwrite)
        if not path: return
        if not path.lower().endswith(suffix): path += suffix
        speed = nle_export.RATES[rate.currentText()]
        parts = strip.parts
        result = background(box,lambda p,c:rough_cut.prepare(bundle,parts,speed,suffix,p,c))
        if result is None: return
        try: rough_cut.write(Path(path),result)
        except FileExistsError:
            note.setText('File already exists. Choose a new name.')
            return
        note.setText('Exported · '+path)
    save = w.button(actions,'Export rough cut…',export,'primary')
    page = 0
    pending = []
    def select():
        if view.currentRow()<0: return
        i = page*PAGE+view.currentRow()
        strip.active = i
        strip.update()
        part = strip.parts[i]
        choice.clear()
        for clip in windows[i].clips:
            choice.addItem(data.names[clip.track]+'   /   '+clip.path.name,clip)
            choice.setItemData(choice.count()-1,str(clip.path),Qt.ToolTipRole)
            if part.clip==clip: choice.setCurrentIndex(choice.count()-1)
        choice.addItem('Leave gap',None)
        if not part.clip: choice.setCurrentIndex(-1 if part.reason=='Review' else choice.count()-1)
        apply.setEnabled(bool(windows[i].clips) and choice.currentIndex()>=0)
        reset.setEnabled(part.start in edits)
        note.setText(stamp(part.start)+'    /    '+(str(part.clip.path) if part.clip else
                     'Choose a recording or leave a gap.' if part.reason=='Review' else 'Empty time preserved.'))
    def display(index):
        nonlocal page
        page = index//PAGE
        visible = strip.parts[page*PAGE:(page+1)*PAGE]
        prev.setEnabled(page>0)
        following.setEnabled((page+1)*PAGE<len(windows))
        count.setText(f'{page+1} / {(len(windows)+PAGE-1)//PAGE}')
        view.blockSignals(True)
        fill(view,[(data.names[p.clip.track] if p.clip else '—',elapsed(p.start-windows[0].start),
                    elapsed(p.end-p.start),elapsed(p.start-p.clip.start) if p.clip else '—',
                    p.reason,p.clip.path.name if p.clip else '—') for p in visible])
        view.selectRow(index%PAGE)
        view.blockSignals(False)
        select()
    def rebuild():
        nonlocal pending
        strip.parts = rough_cut.assemble(windows,cache,edits,minimum.value()*1000)
        strip.starts = [p.start for p in strip.parts]
        strip.cuts = rough_cut.shots(strip.parts)
        pending = [i for i,p in enumerate(strip.parts) if p.reason=='Review']
        shots = sum(bool(p.clip) for p in strip.cuts)
        gaps = sum(p.end-p.start for p in strip.parts if p.reason.endswith(('Gap','gap')))
        summary.setText(f'{bundle.title}    /    {shots} shots    /    {elapsed(windows[-1].end-windows[0].start)} total    /    {elapsed(gaps)} gaps    /    {len(pending)} to review')
        review.setEnabled(bool(pending))
        save.setEnabled(not pending and bool(shots))
        display(max(0,strip.active))
    strip.pick = display
    choice.currentIndexChanged.connect(lambda i:apply.setEnabled(i>=0))
    view.itemSelectionChanged.connect(select)
    if state: strip.active = state.selected
    minimum.valueChanged.connect(modified)
    rate.currentIndexChanged.connect(modified)
    target.currentIndexChanged.connect(modified)
    minimum.valueChanged.connect(rebuild)
    rebuild()
    box.open()
    return box
