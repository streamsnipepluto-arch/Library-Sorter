"""Explicit copy-only Qt drag and clipboard handoffs to an editor chosen by the user."""
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QMimeData,QUrl,Qt
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (QApplication,QDialog,QFileDialog,QInputDialog,QPlainTextEdit,
                               QPushButton,QVBoxLayout,QCheckBox)

import editor_handoff as engine
import production_templates as layouts
from qt_tools import row,combo,label,table,fill,size_text


class DragButton(QPushButton):
    origin = None

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton: self.origin = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self.origin is None or not event.buttons() & Qt.LeftButton: return
        if (self.origin-event.position().toPoint()).manhattanLength()<QApplication.startDragDistance(): return
        self.origin = None
        self.setDown(False)
        self.window().send(True)


class Review(QDialog):
    def __init__(self,w,items,parent=None):
        super().__init__(parent or w)
        self.w = w
        self.sources = list(dict.fromkeys(engine.Source.catalog(item) for item in items))
        self.plan = None
        self.setWindowTitle('Berserk Studios   /   Editor handoff')
        self.resize(920,650)
        body = QVBoxLayout(self)
        top = row(body)
        label(top,'Editor handoff','title')
        top.addStretch()
        self.editor = combo(top,list(engine.PROFILES))
        self.guide = label(body,'','guide')
        controls = row(body)
        w.button(controls,'Add files…',self.add)
        w.button(controls,'Remove from list',self.remove)
        controls.addStretch()
        self.count = label(controls,'')
        self.view = table(body,['Selected file','Size'],'Add media or project files. Only the files listed here will be sent.')
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(118)
        body.addWidget(self.details)
        layout = row(body)
        self.pattern = label(layout,'')
        layout.addStretch()
        w.button(layout,'Save layout…',self.save)
        self.ack = QCheckBox('I reviewed the warnings and will keep linked files in place.')
        body.addWidget(self.ack)
        self.status = label(body,'','guide')
        footer = row(body)
        w.button(footer,'Close',self.accept)
        footer.addStretch()
        self.check = w.button(footer,'Check files',self.prepare,'primary')
        self.copy = w.button(footer,'Copy paths',lambda:self.send(False))
        self.drag = DragButton('Drag to editor')
        self.drag.setObjectName('primary')
        footer.addWidget(self.drag)
        self.drag.clicked.connect(lambda:self.status.setText('Hold the mouse button and drag onto an open editor.'))
        self.ack.toggled.connect(self.enable)
        self.editor.currentIndexChanged.connect(self.reset)
        for b in self.findChildren(QPushButton): b.setAutoDefault(False)
        self.reset()

    def add(self):
        formats = engine.PROFILES[self.editor.currentText()].formats
        pattern = ' '.join('*.'+ext for ext in sorted(formats))
        paths,_ = QFileDialog.getOpenFileNames(self,'Choose originals or projects','',f'Editor files ({pattern})')
        if not paths: return
        entries = [engine.Source.file(Path(p)) for p in paths]
        self.sources = list(dict.fromkeys(self.sources+entries))
        self.reset()

    def remove(self):
        index = self.view.currentRow()
        if index<0: raise ValueError('Select a file to remove from this list.')
        del self.sources[index]
        self.reset()

    def save(self):
        layout = engine.PROFILES[self.editor.currentText()].layout
        name,ok = QInputDialog.getText(self,'Save production layout','Template name',text=layout.name)
        if not ok: return
        layouts.change(self.w.directory,None,replace(layout,name=name))
        self.status.setText('Saved for Organize shoot and Camera import. No folders created.')

    def reset(self):
        self.plan = None
        profile = engine.PROFILES[self.editor.currentText()]
        self.guide.setText(profile.guide)
        self.pattern.setText('Folder template · '+profile.layout.folder('Shoot name')+' / '+profile.layout.media)
        self.pattern.setToolTip('\n'.join(profile.layout.extras))
        self.count.setText(f"{len(self.sources)} file{'s' if len(self.sources)!=1 else ''} · "
                           f"{size_text(sum(s.sig[2] for s in self.sources))}")
        fill(self.view,[(s.uid[-8:]+' · '+s.rel,size_text(s.sig[2])) for s in self.sources])
        self.details.setPlainText('Reusable folder layout\n'+'\n'.join(profile.layout.extras))
        self.status.setText('Check files first. Library Sorter leaves originals in place. Only drop into a trusted editor.')
        self.ack.setChecked(False)
        self.ack.hide()
        self.check.setEnabled(bool(self.sources))
        self.enable()

    def enable(self):
        ready = bool(self.plan and (self.ack.isHidden() or self.ack.isChecked()))
        self.drag.setEnabled(ready)
        self.copy.setEnabled(ready)

    def prepare(self):
        self.reset()
        try: plan = engine.inspect(self.w.directory,self.editor.currentText(),self.sources)
        except (OSError,ValueError) as exc:
            self.status.setText(str(exc))
            return
        self.plan = plan
        fill(self.view,[(path,size_text(s.sig[2])) for path,s in zip(plan.paths,self.sources)])
        lines = list(plan.notes)
        lines.extend('Related · '+str(path) for path,_ in plan.related)
        self.details.setPlainText('\n'.join(lines) or 'No adjacent companions or known links detected. Dynamic links may be invisible.')
        self.ack.setVisible(bool(lines))
        self.status.setText('Only selected files are sent. Related files stay in place. Editor format support varies.')
        self.enable()

    def send(self,drag):
        if not self.plan or not self.drag.isEnabled(): return
        try: paths = engine.verify(self.w.directory,self.plan,self.sources)
        except Exception as exc:
            self.reset()
            self.status.setText(str(exc))
            return
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
        if drag:
            operation = QDrag(self.drag)
            operation.setMimeData(data)
            result = operation.exec(Qt.CopyAction)
            operation.deleteLater()
            self.status.setText('Drop accepted. Verify the import in your editor.' if result==Qt.CopyAction
                                else 'Drop cancelled or unsupported. Try Copy paths.')
        else:
            data.setText('\n'.join(map(str,paths)))
            QApplication.clipboard().setMimeData(data)
            self.status.setText('Paths and file references copied. Use a compatible import dialog or editor.')


def open_review(w,items=(),parent=None):
    box = Review(w,items,parent)
    try: box.exec()
    finally: box.deleteLater()
