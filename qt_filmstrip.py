"""Viewport-scoped Tracks artwork with one background decode request in flight."""
from collections import OrderedDict,deque
import base64
import json
from math import log10
from PySide6.QtCore import QObject,QProcess,QTimer,QPoint,QRect,Qt
from PySide6.QtGui import QColor,QPixmap,QPainter
import multitrack as mt
import qt_media
from timeline_preview import tiles


def waveform(values):
    image = QPixmap(len(values),40)
    image.fill(QColor('#222328'))
    with QPainter(image) as g:
        g.setPen(QColor('#e2e2e5'))
        for x,v in enumerate(values):
            # Fixed scale keeps quiet recordings visible and gains comparable.
            r = max(0,round(19*(1+20*log10(max(1,v)/32768)/72)))
            g.drawLine(x,20-r,x,20+r)
    return image


class Artwork(QObject):
    def __init__(self,t):
        super().__init__(t)
        self.t = t
        self.cache = OrderedDict()
        self.pending = self.worker = None
        self.stopped = False
        self.visible = {}
        self.current = {}
        self.jobs = deque()
        self.refresh = QTimer(self,singleShot=True,interval=120)
        self.refresh.timeout.connect(self.plan)
        self.timeout = QTimer(self,singleShot=True,interval=30000)
        self.timeout.timeout.connect(self.failed)
        self.resume = QTimer(self,singleShot=True,interval=250)
        self.resume.timeout.connect(self.next_job)

    def invalidate(self,*_):
        self.visible.clear()
        self.current.clear()
        self.jobs.clear()
        if self.stopped: return
        self.refresh.stop()
        if self.t.visual.isChecked(): self.refresh.start()
        else: self.close_worker()
        self.t.update()

    def plan(self):
        t = self.t
        self.visible.clear()
        self.current.clear()
        self.jobs.clear()
        if self.stopped or not t.visual.isChecked(): return
        left = t.scroll.value()
        data = t.p.data
        for c in data['clips']:
            y = t.top(mt.TRACKS.index(c['track']))
            height = t.row_height(c['track'])
            if height<36: continue
            if y>=t.height() or y+t.row_height(c['track'])<=25: continue
            a = max(left,c['start'])
            b = min(left+t.span,c['start']+c['length'])
            x = t.x(a)
            width = t.x(b)-x-1
            if width<8: continue
            video = c['track'] in mt.VIDEO
            mix = data['mix'] if c['origin'] is not None else None
            source = json.dumps([c['item'],c['trim'],c['origin'],mix,c['gain'],video],sort_keys=True)
            pieces = self.visible[c['id']] = []
            for lo,hi,times,sampled in tiles(a-c['start'],b-c['start'],width,video,max(24,round((height-22)*16/9))):
                key = source,tuple(times),hi-lo
                pieces.append((x+lo,hi-lo,key,sampled))
                if key in self.cache:
                    self.current[key] = self.cache[key]
                    self.cache.move_to_end(key)
                else:
                    self.jobs.append((key,dict(video=video,clip=c,mix=mix,times=times,width=hi-lo)))
        self.t.update()
        self.next_job()

    def next_job(self):
        if self.stopped or self.pending is not None or not self.jobs: return
        player = self.t.p.player
        if player.audit or player.playing or player.waiting or player.dragging or player.rate:
            self.resume.start()
            return
        while self.jobs:
            key,job = self.jobs.popleft()
            if key not in self.current: break
        else: return
        self.pending = key
        if self.worker is None:
            w = self.worker = QProcess(self)
            w.setStandardErrorFile(QProcess.nullDevice())
            w.readyReadStandardOutput.connect(self.receive)
            w.errorOccurred.connect(self.failed)
            w.finished.connect(self.failed)
            w.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'timeline_preview.py')])
        if self.worker:
            self.timeout.start()
            self.worker.write(json.dumps(job).encode()+b'\n')

    def receive(self):
        if not self.worker or not self.worker.canReadLine() or self.pending is None: return
        raw = bytes(self.worker.readLine())
        image = None
        try:
            reply = json.loads(raw)
            if isinstance(reply,list): image = waveform(reply)
            elif reply:
                image = QPixmap()
                if not image.loadFromData(base64.b64decode(reply),'PNG'): image = None
        except (ValueError,TypeError):
            image = None
        self.complete(image)

    def complete(self,image):
        self.timeout.stop()
        if any(entry[2]==self.pending for pieces in self.visible.values() for entry in pieces):
            self.current[self.pending] = image
        self.cache[self.pending] = image
        self.pending = None
        while len(self.cache)>256 or sum(v.width()*v.height()*4 for v in self.cache.values() if v)>24*1024**2:
            self.cache.popitem(last=False)
        self.t.update()
        self.next_job()

    def failed(self,*_):
        if not self.worker: return
        key = self.pending
        self.close_worker()
        if key is not None:
            self.pending = key
            self.complete(None)

    def close_worker(self):
        self.timeout.stop()
        self.pending = None
        w,self.worker = self.worker,None
        if w:
            w.kill()
            w.waitForFinished(500)
            w.deleteLater()

    def shutdown(self):
        self.stopped = True
        self.refresh.stop()
        self.resume.stop()
        self.close_worker()
        self.cache.clear()
        self.current.clear()

    def paint(self,g,c,y,height,enabled):
        g.save()
        g.setOpacity(1 if enabled else .35)
        g.setRenderHint(QPainter.SmoothPixmapTransform)
        for x,w,key,sampled in self.visible.get(c['id'],()):
            rect = QRect(x,y,w,height)
            if key not in self.current:
                g.fillRect(rect,QColor('#26262a'))
            elif self.current[key] is None:
                g.fillRect(rect,QColor('#202024'))
                g.setPen(Qt.lightGray)
                g.drawText(rect,Qt.AlignCenter,'Unavailable' if w>90 else '–')
            else:
                image = self.current[key]
                if c['track'] in mt.VIDEO:
                    # Keep the original proportions even at fractional zoom.
                    size = image.size().scaled(rect.size(),Qt.KeepAspectRatioByExpanding)
                    target = QRect(QPoint(),size)
                    target.moveCenter(rect.center())
                    g.save()
                    g.setClipRect(rect,Qt.IntersectClip)
                    g.drawPixmap(target,image)
                    g.restore()
                else:
                    g.drawPixmap(rect,image)
        g.restore()
