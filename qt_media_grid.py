"""Virtualized, silent project media previews. Never seek either monitor."""
from collections import OrderedDict
import base64
import json

from PySide6.QtCore import Qt,QSize,QRect,QTimer,QProcess,QPersistentModelIndex
from PySide6.QtGui import QColor,QDrag,QPixmap
from PySide6.QtWidgets import QListView,QStyledItemDelegate,QStyle
import qt_media
from clip_logging import COLORS

STEPS = 100


def stamp(ms):
    seconds = ms//1000
    return f'{seconds//60}:{seconds%60:02}'


def picture(rect):
    return QRect(rect.x()+5,rect.y()+4,160,90)


class Card(QStyledItemDelegate):
    def sizeHint(self,option,index):
        return QSize(170,120)

    def paint(self,g,option,index):
        grid = self.parent()
        raw = index.data(Qt.UserRole)
        if not raw: return
        rect = option.rect
        image = picture(rect)
        selected = bool(option.state & QStyle.State_Selected)
        g.save()
        g.setClipRect(rect,Qt.IntersectClip)
        g.fillRect(rect.adjusted(2,1,-2,-1),QColor('#eeeeee' if selected else '#222225'))
        g.fillRect(image,QColor('#101011'))
        g.setPen(Qt.white)
        key = raw,None
        grid.request(index,key)
        result = grid.cache.get(key)
        hover = grid.hover
        active = hover and hover[0]==raw
        if active and result and result[1]:
            grid.request(index,hover)
            result = grid.cache.get(hover,result)
        if result:
            duration,pix,ms = result
            if pix: g.drawPixmap(image,pix)
            else: g.drawText(image,Qt.AlignCenter,'AUDIO')
            label = stamp(duration)
            if active and pix:
                label = stamp(ms)+' / '+label
                g.fillRect(image.left(),image.bottom()-2,round(160*ms/max(1,duration)),3,Qt.white)
            width = g.fontMetrics().horizontalAdvance(label)+10
            tag = QRect(image.right()-width-3,image.bottom()-24,width,18)
            g.fillRect(tag,QColor(0,0,0,205))
            g.drawText(tag,Qt.AlignCenter,label)
        else:
            g.drawText(image,Qt.AlignCenter,'Unavailable' if key in grid.cache else 'Loading…')
        label = index.siblingAtColumn(6).data()
        if label in COLORS and label!='None':
            g.fillRect(image.x(),image.y(),4,image.height(),QColor(COLORS[label]))
        count = index.siblingAtColumn(8).data()
        if count and count!='0':
            tag = QRect(image.left()+5,image.bottom()-24,40,18)
            g.fillRect(tag,QColor(0,0,0,205))
            g.drawText(tag,Qt.AlignCenter,'M '+count)
        if index.siblingAtColumn(2).data()=='Yes':
            tag = QRect(image.left()+4,image.top()+4,46,18)
            g.fillRect(tag,QColor(0,0,0,205))
            g.drawText(tag,Qt.AlignCenter,'Used')
        badge = ' '.join(filter(None,(index.siblingAtColumn(4).data(),index.siblingAtColumn(3).data())))
        if badge:
            width = g.fontMetrics().horizontalAdvance(badge)+8
            tag = QRect(image.right()-width-3,image.top()+4,width,18)
            g.fillRect(tag,QColor(0,0,0,205))
            g.drawText(tag,Qt.AlignCenter,badge)
        g.setPen(Qt.black if selected else Qt.white)
        g.drawText(QRect(image.x(),image.bottom()+2,160,22),Qt.AlignCenter,
                   g.fontMetrics().elidedText(index.data(),Qt.ElideMiddle,155))
        g.restore()


class Grid(QListView):
    def __init__(self,browser):
        super().__init__(browser)
        self.browser = browser
        self.cache = OrderedDict()
        self.jobs = OrderedDict()
        self.worker = self.pending = self.hover = None
        self.stopped = False
        self.pump = QTimer(self,singleShot=True)
        self.pump.timeout.connect(self.dispatch)
        self.timeout = QTimer(self,singleShot=True,interval=15000)
        self.timeout.timeout.connect(self.failed)
        self.setAccessibleName('Recording thumbnails')
        self.setViewMode(QListView.IconMode)
        self.setMovement(QListView.Static)
        self.setResizeMode(QListView.Adjust)
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.setItemDelegate(Card(self))
        self.setModel(browser.tree.model())
        self.setSelectionModel(browser.tree.selectionModel())
        self.setSelectionMode(QListView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setMouseTracking(True)
        self.setMinimumHeight(76)
        self.verticalScrollBar().valueChanged.connect(self.reset_hover)
        self.activated.connect(lambda i:browser.p.w.safe(lambda:browser.open(json.loads(i.data(Qt.UserRole)))))

    def startDrag(self,actions):
        rows = self.browser.tree.selectedItems()
        if len(rows)!=1: return
        drag = QDrag(self)
        drag.setMimeData(self.browser.tree.mimeData(rows))
        drag.exec(Qt.CopyAction)
        drag.deleteLater()

    def reset_hover(self,*_):
        if self.hover:
            self.jobs.pop(self.hover,None)
            self.hover = None
            self.viewport().update()

    def mouseMoveEvent(self,e):
        pos = e.position().toPoint()
        i = self.indexAt(pos)
        rect = picture(self.visualRect(i)) if i.isValid() else QRect()
        target = None
        if rect.contains(pos) and not e.buttons():
            target = (i.data(Qt.UserRole),round((pos.x()-rect.x())*STEPS/(rect.width()-1)))
        if target!=self.hover:
            self.reset_hover()
            self.hover = target
            self.viewport().update()
        super().mouseMoveEvent(e)

    def leaveEvent(self,e):
        self.reset_hover()
        super().leaveEvent(e)

    def request(self,index,key):
        if self.stopped: return
        if key in self.cache:
            self.cache.move_to_end(key)
            return
        if key==self.pending: return
        self.jobs[key] = QPersistentModelIndex(index)
        if key==self.hover: self.jobs.move_to_end(key,last=False)
        if not self.pending and not self.pump.isActive(): self.pump.start(12)

    def dispatch(self):
        if self.stopped or self.pending or not self.isVisible(): return
        p = self.browser.p
        for player in (p.player,p.source.player if p.source else None):
            if player and (player.playing or player.waiting or player.rate or player.dragging or getattr(player,'audit',False)):
                self.pump.start(200)
                return
        while self.jobs:
            key,index = self.jobs.popitem(last=False)
            if key[1] is not None and key!=self.hover: continue
            if index.isValid() and index.data(Qt.UserRole)==key[0] and self.visualRect(index).intersects(self.viewport().rect()):
                break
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
            job = dict(recording=json.loads(key[0]),fraction=.2 if key[1] is None else key[1]/STEPS)
            self.worker.write(json.dumps(job).encode()+b'\n')

    def receive(self):
        if self.sender()!=self.worker or not self.pending or not self.worker.canReadLine(): return
        result = None
        try:
            duration,data,ms = json.loads(bytes(self.worker.readLine()))
            pix = None
            if data:
                pix = QPixmap()
                if not pix.loadFromData(base64.b64decode(data),'PNG'): raise ValueError()
            result = duration,pix,ms
        except (ValueError,TypeError):
            pass
        self.finish(result)

    def finish(self,result):
        self.timeout.stop()
        if self.pending:
            self.cache[self.pending] = result
            self.pending = None
            while len(self.cache)>192: self.cache.popitem(last=False)
        self.viewport().update()
        self.pump.start(0)

    def failed(self,*_):
        if self.sender() not in (self.worker,self.timeout): return
        self.close_worker()
        self.finish(None)

    def close_worker(self):
        self.timeout.stop()
        w,self.worker = self.worker,None
        if w:
            w.kill()
            w.waitForFinished(500)
            w.deleteLater()

    def clear_jobs(self):
        self.reset_hover()
        self.jobs.clear()
        self.pump.stop()
        self.close_worker()
        self.pending = None

    def hideEvent(self,e):
        self.clear_jobs()
        super().hideEvent(e)

    def shutdown(self):
        self.stopped = True
        self.clear_jobs()
        self.cache.clear()
