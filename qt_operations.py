"""Monochrome operations dashboard. Windows sampling runs outside the UI thread."""
from datetime import datetime
import threading
import time

from PySide6.QtCore import QPointF,Qt,QTimer
from PySide6.QtGui import QColor,QPainter,QPen,QPixmap
from PySide6.QtWidgets import QWidget,QLabel,QProgressBar
import berserk_brand as brand
from duplicates import size_text
from live_transfer import duration
from operation_metrics import Monitor
from qt_tools import label,row,panel
import workload_queue as jobs


class Trace(QWidget):
    def __init__(self,key):
        super().__init__()
        self.key = key
        self.samples = ()
        self.setFixedHeight(36)
        self.setMinimumWidth(55)

    def paintEvent(self,event):
        painter = QPainter(self)
        width,height = self.width()-4,self.height()-6
        painter.setPen(QColor('#39393c'))
        for y in (3,3+height//2,height+3):
            painter.drawLine(2,y,width+2,y)
        if not self.samples: return
        points = [(stamp,values.get(self.key)) for stamp,values in self.samples]
        peak = 100 if self.key not in ('Read','Write') else max([1]+[v for _,v in points if v])
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor('#f3f3f4'),1.6))
        previous = None
        for stamp,value in points:
            age = points[-1][0]-stamp
            if age>60 or value is None:
                previous = None
                continue
            pt = QPointF(2+width*(1-age/60),3+height*(1-value/peak))
            if previous and stamp-previous[0]<2.5: painter.drawLine(previous[1],pt)
            previous = stamp,pt
        if previous:
            painter.setBrush(QColor('#ffffff'))
            painter.drawEllipse(previous[1],1.6,1.6)
        painter.end()


def history(w):
    lines = []
    for r in jobs.history(w.directory):
        date = datetime.fromtimestamp(r['started']).strftime('%Y-%m-%d   %H:%M:%S')
        elapsed = duration(max(0,r['ended']-r['started'])) if r['ended'] else '—'
        lines.append(f"{date}    /    {r['kind']}    /    {r['state']}    /    {elapsed}    /    {r['job'][:8]}")
        lines.extend([r['note'],''])
    w.report('Queue history   /   Latest 200 attempts · local time',
             '\n'.join(lines) or 'Queue attempts will appear here after you start a job.')


class Dashboard:
    def __init__(self,w,box,layout):
        self.w = w
        self.monitor = Monitor()
        header = row(layout)
        icon = QLabel()
        icon.setPixmap(QPixmap(str(brand.LOGO)).scaled(48,48,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        header.addWidget(icon)
        label(header,'Operations','title')
        header.addStretch()
        label(header,'SYSTEM    /    LAST 60 SECONDS','eyebrow').setWordWrap(False)
        self.cards = {}
        cards = row(layout)
        for key,title in [('CPU','CPU'),('GPU','GPU ENGINE'),('RAM','MEMORY'),('Disk','DISK BUSY'),
                          ('Read','DISK READ'),('Write','DISK WRITE')]:
            body = panel(cards)
            body.setContentsMargins(12,10,12,8)
            body.setSpacing(3)
            label(body,title,'eyebrow')
            value = label(body,'—','metric')
            value.setStyleSheet('font-size:18px;font-weight:600')
            value.setWordWrap(False)
            trace = Trace(key)
            body.addWidget(trace)
            self.cards[key] = value,trace
            trace.parentWidget().setToolTip('System-wide · '+(
                'Bytes per second, scaled to the visible peak.' if key in ('Read','Write')
                else 'Utilization from 0 to 100%.')+' A dash means no reading.')
        activity = row(layout)
        self.phase = label(activity,'Ready','brand')
        activity.addStretch()
        self.timing = label(activity,'')
        self.timing.setWordWrap(False)
        self.phase.setWordWrap(False)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0,1000)
        layout.addWidget(self.bar)
        self.message = label(layout,'')
        self.message.setWordWrap(False)
        self.message.setMinimumWidth(1)
        self.message.setMaximumHeight(24)
        self.timer = QTimer(box)
        self.timer.timeout.connect(self.tick)
        box.finished.connect(self.close)
        self.last = None

    def start(self):
        threading.Thread(target=self.monitor.run,name='Operations counters',daemon=True).start()
        self.timer.start(400)
        self.tick()

    def close(self,*args):
        self.timer.stop()
        self.monitor.stop.set()

    def tick(self):
        samples = self.monitor.samples
        now = time.monotonic()
        if samples and samples is not self.last:
            self.last = samples
            for key,(value,trace) in self.cards.items():
                n = samples[-1][1].get(key)
                text = '—' if n is None else (f'{n/1048576:.1f} MiB/s' if key in ('Read','Write') else f'{n:.0f}%')
                value.setText(text)
                trace.samples = samples
                trace.update()
        w = self.w
        worker = w.worker
        phase = 'Ready'
        detail = w.status.text()
        timing = []
        fraction = None
        if worker:
            timing.append('Elapsed '+duration(now-w.started))
            phase = w.task_name
            gate = worker.stop.gate
            frame = worker.meter.latest
            reading = worker.work.latest
            if worker.stop.stop.is_set() or (worker.transfer and worker.transfer.cancelled.is_set()):
                phase = 'Stopping'
            elif not w.pause.isHidden() and w.pause.text()=='Resume':
                phase = 'Paused' if (worker.transfer or worker.stop).waiting.is_set() else 'Pause requested'
            elif gate and gate.status:
                phase = 'Waiting'
                detail = gate.status
            elif frame:
                phase = frame.phase
                fraction = frame.staged/frame.total if frame.total else None
                if frame.speed and now-frame.timestamp<=8:
                    timing.append(size_text(round(frame.speed))+'/s')
                    if frame.eta is not None: timing.append('Copy ETA '+duration(frame.eta))
            elif reading:
                phase = reading.name
                fraction = reading.fraction
                eta = reading.remaining(now)
                if eta is not None: timing.append('Phase ETA '+duration(eta))
        self.bar.setVisible(fraction is not None)
        if fraction is not None:
            self.bar.setValue(round(1000*fraction))
            timing.insert(0,f'{fraction:.0%}')
        self.phase.setText(phase)
        self.timing.setText('     /     '.join(timing))
        self.message.setToolTip(detail)
        self.message.setText(self.message.fontMetrics().elidedText(detail,Qt.ElideMiddle,max(100,self.message.width())))
