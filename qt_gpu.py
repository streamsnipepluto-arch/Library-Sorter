"""Asynchronous diagnostics for Tracks. Store an opt-in preference, never stale probe results."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import gpu_benchmark as bench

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


def label(key):
    mode,drawing = key.split(':')
    return LABELS[mode]+(' + software' if drawing=='software' else ' + OpenGL')


class Diagnostics(QObject):
    changed = Signal()

    def __init__(self,window):
        super().__init__(window)
        self.marker = window.directory/'playback-hardware-auto'
        self.enabled = self.marker.is_file() or os.getenv('LIBRARY_SORTER_GPU_AUTO')=='1'
        self.results = {}
        self.measurements = {}
        self.testing = False
        self.temp = None
        self.stamp = None
        self.process = None
        self.queue = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout)

    def startup(self):
        if self.enabled and not manual() and not self.stamp and not self.process: self.start()

    def winner(self):
        if self.process or not self.stamp: return None
        return next(iter(bench.rank(self.measurements)),None)

    def profile(self):
        if not self.enabled or manual(): return {}
        return bench.profile(self.winner() or 'cpu:software')

    def active(self):
        if manual(): return 'Manual override'
        p = self.profile()
        if not p: return 'Standard'
        if self.process: return 'Checking · CPU until ready'
        if not self.stamp: return 'Checks pending · CPU only'
        if not self.winner(): return 'CPU safety mode · no verified benchmark'
        return LABELS[p['mode']]+(' + software drawing' if p['software'] else ' + OpenGL')

    def configure(self,enabled):
        if enabled:
            if manual() or self.process or not self.stamp or not self.winner():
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
        self.measurements = {}
        self.testing = False
        self.temp = None
        self.stamp = None
        self.queue = list(NAMES)
        self.advance()

    def advance(self):
        if not self.queue and not self.testing and not manual():
            self.testing = True
            self.queue = bench.candidates(self.results)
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
            if self.testing:
                # Hidden AppData fails the production reader's parent checks.
                try:
                    self.temp = tempfile.TemporaryDirectory(prefix='Berserk-Playback-',
                        dir=Path.home() if os.name=='nt' else None,ignore_cleanup_errors=True)
                except OSError: return self.complete(worker,-1,None,'Temporary folder unavailable')
                args = [str(ROOT/'gpu_benchmark.py'),name,self.temp.name]
                self.timer.start(60000)
            else:
                args = [str(ROOT/'gpu_probe.py'),name]
                self.timer.start(45000 if name in ('mapped','texture') else 15000)
            self.changed.emit()
            worker.start(str(PYTHON),['-I','-B',*args])
            return
        if not self.testing and not manual(): return self.advance()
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
        if self.testing:
            result = dict(status='Failed',detail=reason or 'Benchmark stopped early')
            if status==QProcess.NormalExit and not reason and code in (2,3,4):
                result['detail'] = {2:'Check preview packages and H.264 encoder',
                                    3:'Sample folder failed local file checks',
                                    4:'Viewer setup failed'}[code]
            if status==QProcess.NormalExit and code==0 and not reason:
                try:
                    trials = json.loads(bytes(worker.readAllStandardOutput()).splitlines()[-1])
                    result = bench.summarize(self.current,trials)
                except (KeyError,IndexError,TypeError,ValueError,OverflowError) as exc:
                    result['detail'] = str(exc)[:70] if type(exc) is ValueError else 'Invalid measurements'
            self.measurements[self.current] = result
            self.cleanup()
        elif status==QProcess.NormalExit and not reason:
            result = parse(self.current,code,bytes(worker.readAllStandardOutput()))
        else:
            result = dict(status='Failed',detail=reason or 'Probe exited unexpectedly.')
        if not self.testing: self.results[self.current] = result
        worker.deleteLater()
        self.advance()

    def cleanup(self):
        if self.temp:
            self.temp.cleanup()
            self.temp = None

    def stop(self):
        self.timer.stop()
        worker,self.process = self.process,None
        self.queue.clear()
        if worker:
            worker.kill()
            worker.waitForFinished(1000)
            worker.deleteLater()
            self.cleanup()
            self.measurements.clear()
            self.results.clear()
            self.stamp = None
            self.changed.emit()

    def report(self):
        return dict(version=brand.VERSION,checked_utc=self.stamp,checks=self.results,
                    recommendation=self.winner().split(':')[0] if self.winner() else None,
                    selected_profile=self.winner(),benchmarks=self.measurements,
                    workload='1080p H.264 / 2 layers / 540p preview / 3 x 60 frames at 30 fps',
                    ranking=bench.rank(self.measurements) if self.stamp else [],
                    next_editor=self.active(),automatic=self.enabled)


def show(window):
    d = window.gpu
    box = QDialog(window)
    box.setWindowTitle('Berserk Studios  /  GPU diagnostics')
    box.resize(780,540)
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
    text(body,'brand').setText('TRACKS   /   540p   ·   2 layers   ·   3 trials per profile')
    comparison = text(body)
    body.addStretch()
    advice = text(body)
    text(body).setText('Keep the sample visible. Automatic mode repeats tests at startup and applies to new Tracks editors. Confirm with Tracks → Benchmark on your footage.')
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
        choice = d.winner()
        lines = []
        for k in bench.rank(d.measurements):
            r = d.measurements[k]
            lines.append(f"{label(k)}    /    {r['fps']:.2f} fps    ·    {r['missed_frames']} missed    ·    P95 {r['p95_gap_ms']} ms    ·    Worst {r['worst_gap_ms']} ms    ·    Start {r['first_paint_ms']} ms")
        lines.extend(label(k)+'    /    '+r['detail'] for k,r in d.measurements.items() if 'detail' in r)
        comparison.setText('\n'.join(lines) or 'The test compares missed frames, stalls, frame spacing and startup time.')
        msg = 'Run checks to compare compatible playback paths.'
        if d.process and d.testing:
            msg = f'Benchmark {len(d.measurements)+1} of {len(d.measurements)+1+len(d.queue)}   /   '+label(d.current)
        elif d.process: msg = 'Testing '+NAMES[d.current]+'…'
        elif choice: msg = 'Recommended   /   '+label(choice)
        elif d.stamp and not choose(d.results): msg = 'CPU reference failed. Set up media preview tools and retry.'
        elif d.stamp: msg = 'No verified benchmark. Automatic selection unavailable.'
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
