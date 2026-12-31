"""Asynchronous diagnostics for Tracks. Store an opt-in preference, never stale probe results."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys

from PySide6.QtCore import QObject,QProcess,QTimer,Signal,Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QFileDialog,QMessageBox
import berserk_brand as brand

NAMES = dict(cpu='CPU reference',gl='OpenGL viewer',cuda='CUDA decoder',
             d3d11va='Direct3D 11',mapped='CUDA mapped',texture='Native textures')
LABELS = dict(texture='Native textures',mapped='CUDA mapped',cuda='CUDA decoder',
              d3d11va='Direct3D 11',cpu='CPU')
ROOT = Path(__file__).resolve().parent
PYTHON = Path(sys.executable)
if PYTHON.name.lower()=='pythonw.exe': PYTHON = PYTHON.with_name('python.exe')


def manual():
    return any(os.getenv('LIBRARY_SORTER_'+k) for k in ('TRANSFER','DECODE','SOFTWARE'))


def choose(results):
    def ok(key): return results.get(key,{}).get('status')=='Passed'
    if not ok('cpu'): return None
    if ok('gl') and ok('texture'): return 'texture'
    return next(key for key in ('mapped','cuda','d3d11va','cpu') if ok(key))


def parse(name,code,output):
    try:
        obj = json.loads(output.decode('utf8').splitlines()[-1])
        if (obj['probe']!=name or not isinstance(obj['detail'],str) or
                type(obj['passed']) is not bool or code!=int(not obj['passed'])):
            raise ValueError()
        return dict(status='Passed' if obj['passed'] else 'Failed',detail=obj['detail'][:190])
    except (IndexError,KeyError,TypeError,ValueError):
        return dict(status='Failed',detail='Missing or invalid probe result.')


class Diagnostics(QObject):
    changed = Signal()

    def __init__(self,window):
        super().__init__(window)
        self.marker = window.directory/'playback-hardware-auto'
        self.enabled = self.marker.is_file() or os.getenv('LIBRARY_SORTER_GPU_AUTO')=='1'
        self.results = {}
        self.stamp = None
        self.process = None
        self.queue = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout)

    def startup(self):
        if self.enabled and not manual() and not self.stamp and not self.process: self.start()

    def profile(self):
        if not self.enabled or manual(): return {}
        choice = choose(self.results) if not self.process and self.stamp else None
        if not choice:
            # Never open an unverified hardware path while probing or after a failed reference.
            return dict(mode='cpu',decode='cpu',software=True)
        return dict(mode=choice,decode='cuda' if choice in ('mapped','texture') else choice,
                    software=self.results.get('gl',{}).get('status')!='Passed')

    def active(self):
        if manual(): return 'Manual override'
        p = self.profile()
        if not p: return 'Standard'
        if self.process: return 'Checking · CPU until ready'
        if not self.stamp: return 'Checks pending · CPU only'
        if not choose(self.results): return 'No verified path · check media tools'
        return LABELS[p['mode']]+(' + software drawing' if p['software'] else ' + OpenGL')

    def configure(self,enabled):
        if enabled:
            if manual() or self.process or not self.stamp or not choose(self.results):
                raise ValueError('Run diagnostics without manual overrides first.')
            if not self.marker.exists():
                with self.marker.open('x',encoding='ascii') as f: f.write('auto\n')
        elif self.marker.is_file():
            self.marker.unlink()
        self.enabled = enabled
        self.changed.emit()

    def start(self):
        if self.process: return
        self.results = {}
        self.stamp = None
        self.queue = list(NAMES)
        self.advance()

    def advance(self):
        while self.queue:
            name = self.queue.pop(0)
            skip = None
            if name=='d3d11va' and os.name!='nt': skip = 'Windows only'
            if name in ('texture','mapped') and not (Path(sys.prefix)/'playback-cuda').is_dir():
                skip = 'Optional packages absent · see Playback-CUDA.cmd'
            if name=='texture' and self.results['gl']['status']!='Passed':
                skip = 'Requires a working OpenGL viewer'
            if skip:
                self.results[name] = dict(status='Skipped',detail=skip)
                continue
            self.current = name
            worker = self.process = QProcess(self)
            worker.setStandardErrorFile(QProcess.nullDevice())
            worker.finished.connect(lambda code,status,w=worker:self.complete(w,code,status))
            worker.errorOccurred.connect(lambda error,w=worker:self.failed(w,error))
            self.timer.start(45000 if name in ('mapped','texture') else 15000)
            self.changed.emit()
            worker.start(str(PYTHON),['-I','-B',str(ROOT/'gpu_probe.py'),name])
            return
        self.stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        self.changed.emit()

    def failed(self,worker,error):
        if error==QProcess.FailedToStart: self.complete(worker,-1,None,'Could not start the probe.')

    def timeout(self):
        worker = self.process
        if worker:
            self.process = None
            worker.kill()
            worker.waitForFinished(1000)
            self.process = worker
            self.complete(worker,-1,None,'Timed out · isolated check stopped.')

    def complete(self,worker,code,status,reason=None):
        if self.process is not worker: return
        self.timer.stop()
        self.process = None
        if status==QProcess.NormalExit and not reason:
            result = parse(self.current,code,bytes(worker.readAllStandardOutput()))
        else:
            result = dict(status='Failed',detail=reason or 'Probe exited unexpectedly.')
        self.results[self.current] = result
        worker.deleteLater()
        self.advance()

    def stop(self):
        self.timer.stop()
        worker,self.process = self.process,None
        self.queue.clear()
        if worker:
            worker.kill()
            worker.waitForFinished(1000)
            worker.deleteLater()
            self.results.clear()
            self.stamp = None
            self.changed.emit()

    def report(self):
        return dict(version=brand.VERSION,checked_utc=self.stamp,checks=self.results,
                    recommendation=choose(self.results) if self.stamp else None,
                    next_editor=self.active(),automatic=self.enabled)


def show(window):
    d = window.gpu
    box = QDialog(window)
    box.setWindowTitle('Berserk Studios  /  GPU diagnostics')
    box.resize(710,475)
    body = QVBoxLayout(box)
    body.setContentsMargins(24,22,24,22)
    body.setSpacing(14)
    head = QHBoxLayout()
    body.addLayout(head)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaledToHeight(46))
    head.addWidget(logo)
    def text(layout,kind='sub'):
        label = QLabel()
        label.setObjectName(kind)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        return label
    text(head,'title').setText('GPU diagnostics')
    head.addStretch()
    text(head,'brand').setText('PLAYBACK   /   '+brand.VERSION)
    active = text(body,'brand')
    grid = QGridLayout()
    grid.setColumnStretch(2,1)
    grid.setVerticalSpacing(13)
    body.addLayout(grid)
    rows = {}
    for i,(key,title) in enumerate(NAMES.items()):
        parts = [QLabel(title),QLabel(),QLabel()]
        for j,node in enumerate(parts):
            node.setTextFormat(Qt.PlainText)
            node.setWordWrap(j==2)
            grid.addWidget(node,i,j)
        rows[key] = parts[1:]
    body.addStretch()
    advice = text(body)
    text(body).setText('Checks use a synthetic H.264 clip. Test windows may appear briefly. Automatic mode repeats checks at startup and applies to newly opened Tracks editors.')
    buttons = QHBoxLayout()
    body.addLayout(buttons)
    run = window.button(buttons,'Run checks',lambda:d.stop() if d.process else d.start())
    enable = window.button(buttons,'Use automatic',lambda:d.configure(True),'primary')
    reset = window.button(buttons,'Use standard',lambda:d.configure(False))
    def save():
        path,_ = QFileDialog.getSaveFileName(box,'Save GPU report','Playback-GPU.json','JSON (*.json)')
        if not path: return
        try:
            with open(path,'x',encoding='utf8') as f: json.dump(d.report(),f,indent=2)
        except FileExistsError:
            QMessageBox.warning(box,'File exists','Choose a new report name.')
    export = window.button(buttons,'Save report…',save)
    window.button(buttons,'Close',box.accept)
    def refresh():
        active.setText('Next editor   /   '+d.active())
        for key,(status,detail) in rows.items():
            r = d.results.get(key,{})
            status.setText(r.get('status','Running' if d.process and key==d.current else '—'))
            detail.setText(r.get('detail',''))
        run.setText('Cancel checks' if d.process else 'Run checks')
        choice = choose(d.results) if d.stamp else None
        msg = 'Run checks to find a compatible playback path.'
        if d.process: msg = 'Testing '+NAMES[d.current]+'…'
        elif choice: msg = 'Recommended   /   '+LABELS[choice]+'   ·   Confirm actual footage with Tracks → Benchmark.'
        elif d.stamp: msg = 'CPU reference failed. Set up media preview tools and retry.'
        if manual(): msg += '   Manual settings take priority. Launch Start.cmd from a clean shell for automatic mode.'
        advice.setText(msg)
        enable.setEnabled(bool(choice) and not manual() and not d.marker.is_file())
        reset.setEnabled(d.enabled and not manual())
        export.setEnabled(bool(d.stamp))
    d.changed.connect(refresh)
    refresh()
    try: box.exec()
    finally:
        d.changed.disconnect(refresh)
        box.deleteLater()
