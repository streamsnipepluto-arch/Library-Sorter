"""Isolated, cancellable batch proxy generation."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QProcess,QTimer,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox,QComboBox,QDialog,QFileDialog,QListWidget,
                               QProgressBar,QPushButton,QVBoxLayout)

import edit_proxies
import adaptive_performance as performance
import qt_media
from qt_tools import row,label


class Batch(QDialog):
    def __init__(self,parent,items):
        super().__init__(parent)
        self.items = items
        self.reports = parent.w.directory
        self.links = {}
        self.proc = None
        self.folder = None
        self.setWindowTitle('Berserk Studios   /   Editing proxies')
        self.resize(680,455)
        body = QVBoxLayout(self)
        label(body,'Generate ProRes Proxy files','title')
        label(body,'Choose a folder outside your weekly sources. MOV proxies can be larger than compressed originals. '
                   'A proxy uses the readable audio mix. Unsupported extra tracks stay in the original.','guide')
        self.profile = QComboBox()
        for title,value in [('Auto · 1280 px maximum · skip smaller clips',0),
                            ('Compact · 960 px',960),('Standard · 1280 px',1280),('Detail · 1920 px',1920)]:
            self.profile.addItem(title,value)
        body.addWidget(self.profile)
        self.mode = QComboBox()
        for mode in performance.MODES: self.mode.addItem('Batch performance · '+mode,mode)
        self.mode.setCurrentIndex(self.mode.findData(performance.load(self.reports)))
        body.addWidget(self.mode)
        self.idle = QCheckBox('Wait for 5 idle minutes and available resources')
        self.idle.setEnabled(os.name=='nt')
        self.idle.setChecked(performance.idle_enabled(self.reports))
        body.addWidget(self.idle)
        self.list = QListWidget()
        body.addWidget(self.list,1)
        self.progress = QProgressBar()
        body.addWidget(self.progress)
        self.note = label(body,'Sizes use the long edge. No upscaling. Existing verified matches are reused.')
        bar = row(body)
        self.reveal = QPushButton('Show folder')
        self.reveal.setEnabled(False)
        self.reveal.clicked.connect(lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder/edit_proxies.FOLDER))))
        bar.addWidget(self.reveal)
        bar.addStretch()
        self.now = QPushButton('Run now')
        self.now.clicked.connect(self.override_idle)
        self.now.hide()
        bar.addWidget(self.now)
        self.close_btn = QPushButton('Close')
        self.close_btn.clicked.connect(self.reject)
        bar.addWidget(self.close_btn)
        self.action = QPushButton('Choose folder and start…')
        self.action.setObjectName('primary')
        self.action.clicked.connect(self.run)
        bar.addWidget(self.action)
        self.watch = QTimer(self)
        self.watch.setSingleShot(True)
        self.watch.timeout.connect(self.timeout)
        self.reset()

    def reset(self):
        self.list.clear()
        for item in self.items:
            self.list.addItem(Path(item['rel']).name)
            self.list.item(self.list.count()-1).setToolTip(item['rel'])
        self.progress.setValue(0)

    def reject(self):
        if self.proc: self.cancel()
        else: super().reject()

    def override_idle(self):
        if self.proc:
            self.cancel_path.with_name('run-now').touch()
            self.now.hide()
            self.note.setText('Idle wait bypassed for this batch')

    def cancel(self):
        self.now.hide()
        self.cancel_path.touch(exist_ok=True)
        self.action.setEnabled(False)
        self.note.setText('Stopping. Completed proxies will be kept.')
        self.watch.start(15000)

    def run(self):
        if self.proc:
            self.cancel()
            return
        folder = QFileDialog.getExistingDirectory(self,'Choose proxy storage')
        if not folder: return
        self.folder = Path(folder)
        self.temp = TemporaryDirectory()
        self.cancel_path = Path(self.temp.name)/'cancel'
        self.reset()
        self.profile.setEnabled(False)
        self.mode.setEnabled(False)
        self.idle.setEnabled(False)
        self.now.setVisible(self.idle.isChecked())
        self.reveal.setEnabled(False)
        self.action.setText('Cancel')
        self.close_btn.setEnabled(False)
        self.note.setText('Preparing recordings…')
        self.result = 'Worker stopped. Check the destination and source drives.'
        p = self.proc = QProcess(self)
        p.setStandardErrorFile(QProcess.nullDevice())
        p.readyReadStandardOutput.connect(lambda:self.read(p))
        p.finished.connect(lambda *_:self.finish(p))
        p.errorOccurred.connect(lambda *_:self.finish(p) if p.state()==QProcess.NotRunning else None)
        self.watch.start(90000)
        p.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'edit_proxies.py')])
        p.write(json.dumps(dict(items=self.items,limit=self.profile.currentData(),
                                idle=self.idle.isChecked(),performance=self.mode.currentData(),parent=folder,reports=str(self.reports),cancel=str(self.cancel_path))).encode()+b'\n')
        p.closeWriteChannel()

    def timeout(self):
        if self.proc:
            self.result = 'Worker timed out. Check for an incomplete .partial- folder.'
            self.proc.kill()

    def read(self,p):
        while self.proc is p and p.canReadLine():
            data = json.loads(bytes(p.readLine()))
            if 'done' in data:
                self.result = data['done']
                continue
            if self.action.isEnabled(): self.watch.start(90000)
            if 'waiting' in data:
                if self.action.isEnabled(): self.note.setText(data['waiting'])
                continue
            i = data['index']
            title = Path(self.items[i]['rel']).name
            if 'phase' in data:
                part = (.85+.15*data['value']) if data['phase']=='Verifying' else .85*data['value']
                self.progress.setToolTip(data.get('load',''))
                if self.action.isEnabled(): self.note.setText(f"{data['phase']} · {i+1} / {len(self.items)} · {title}"+(' · Easing off' if data.get('load','').startswith('Easing off') else ''))
            else:
                part = 1
                self.list.item(i).setText(title+'    /    '+data['status'])
                if data['link']: self.links[i] = data['link']
            self.progress.setValue(int(100*(i+part)/len(self.items)))

    def finish(self,p):
        if self.proc is not p: return
        self.read(p)
        self.proc = None
        self.watch.stop()
        self.temp.cleanup()
        p.deleteLater()
        self.note.setText(self.result+' · '+str(self.folder/edit_proxies.FOLDER))
        self.action.setEnabled(True)
        self.action.setText('Choose folder and start…')
        self.close_btn.setEnabled(True)
        self.profile.setEnabled(True)
        self.mode.setEnabled(True)
        self.idle.setEnabled(os.name=='nt')
        self.now.hide()
        self.reveal.setEnabled((self.folder/edit_proxies.FOLDER).is_dir())


def show(parent,items):
    box = Batch(parent,items)
    try:
        box.exec()
        return box.links
    finally:
        if box.proc:
            box.cancel()
            box.proc.waitForFinished(2000)
            if box.proc:
                box.proc.kill()
                box.proc.waitForFinished(1000)
        box.deleteLater()
