"""Pairwise capture evidence and explicit multi-camera selection."""
from dataclasses import replace
import camera_clock
from datetime import datetime,timedelta

from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QColor,QPainter,QPixmap
from PySide6.QtWidgets import QLabel,QWidget

import berserk_brand as brand
import cross_camera as cross
import qt_ingest
from qt_tools import fill,label,row,table


class Tracks(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(128)
        self.lines = []

    def compare(self,reference,match):
        utc = match.clock=='UTC'
        self.lines = [(reference.camera,cross.spans(cross.times(reference),utc)),
                      (match.group.camera,cross.spans(cross.times(match.group),utc,match.correction))]
        self.clock = 'UTC' if utc else 'Recorded local times'
        self.update()

    def paintEvent(self,event):
        if not self.lines: return
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(),QColor('#181819'))
            x0,x1 = min(210,self.width()//3),self.width()-18
            first = min(values[0][0] for _,values in self.lines)
            last = max(first+1,max(b for _,values in self.lines for a,b in values))
            scale = (x1-x0)/(last-first)
            painter.setPen(QColor('#bdbdc4'))
            painter.drawText(14,23,self.clock)
            for i in range(5):
                value = first+(last-first)*i/4
                x = x0+(x1-x0)*i/4
                painter.fillRect(QRectF(x,32,1,80),QColor('#39393d'))
                text = (datetime(1970,1,1)+timedelta(seconds=value)).strftime('%H:%M:%S')
                painter.drawText(round(x-painter.fontMetrics().horizontalAdvance(text)*i/4),23,text)
            for i,(name,values) in enumerate(self.lines):
                y = 42+i*40
                color = QColor('#fafafa' if not i else '#aaaab2')
                painter.setPen(color)
                painter.drawText(14,y+15,painter.fontMetrics().elidedText(name,Qt.ElideRight,x0-26))
                painter.fillRect(QRectF(x0,y,x1-x0,20),QColor('#2b2b2f'))
                for a,b in values:
                    painter.fillRect(QRectF(min(x1-2,x0+(a-first)*scale),y,max(2,(b-a)*scale),20),color)
        finally: painter.end()


def show(w,reference,groups,offline,include,overrides=None):
    def compute(p,c):
        settings = camera_clock.load(w.directory)
        settings.update(overrides or {})
        return cross.matches(reference,groups,c,settings)
    w.job('Comparing camera times',compute,
          lambda result:review(w,reference,result,groups,offline,include,overrides),True)


def review(w,reference,matches,groups,offline=0,include=False,overrides=None):
    box,body = w.dialog('Berserk Studios   /   Cross-camera review')
    box.setObjectName('crossCamera')
    box.resize(min(1080,w.width()-32),min(690,w.height()-36))
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(12)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(46,46,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(16)
    label(head,'Cross-camera review','title')
    head.addStretch()
    label(head,f'{len(matches)} CANDIDATES','eyebrow').setWordWrap(False)
    label(body,reference.title+'    /    '+reference.camera+'    /    '+reference.window+
          f'    /    {len(reference.clips)} clips','brand')
    label(body,'The reference group is included. Check each additional camera you want in this project. Matching times can also occur at unrelated shoots.')
    view = table(body,['Camera','Shoot','Clips','Timing evidence','Clock','Folder'],
                 'No matching cameras. Try a different group with a known model and capture date.')
    view.setMinimumHeight(100)
    fill(view,[(m.group.camera,m.group.title,len(m.group.clips),m.evidence,m.clock+(' '+cross.describe(m.correction) if m.correction else ''),
                'Name matches' if m.common_name else 'Check path') for m in matches])
    for i,m in enumerate(matches):
        cell = view.item(i,0)
        cell.setCheckState(Qt.Unchecked)
        cell.setToolTip(str(m.group.root))
    detail = label(body,'')
    tracks = Tracks()
    body.addWidget(tracks)
    tracks.setVisible(bool(matches))
    label(body,'Bars include clock corrections. A tick can mean duration is unavailable. Verify local clocks and adjust offsets during preview. All clips in each checked group are included.','guide')
    actions = row(body)
    def back():
        import qt_incoming
        box.accept()
        qt_incoming.review(w,groups,offline,include)
    w.button(actions,'Back to shoots',back)
    def calibrate():
        import qt_calibration
        qt_calibration.show(w,reference,groups,offline,include,overrides)
        box.accept()
    w.button(actions,'Calibrate clocks…',calibrate)
    actions.addStretch()
    summary = label(actions,'')
    summary.setWordWrap(False)
    def chosen():
        return [m.group for i,m in enumerate(matches) if view.item(i,0).checkState()==Qt.Checked]
    def selection():
        bundle = cross.bundle(reference,chosen())
        offsets = tuple(m.correction for i,m in enumerate(matches) if view.item(i,0).checkState()==Qt.Checked)
        return replace(bundle,corrections=(0,*offsets))
    def plan():
        desk = qt_ingest.Center(w,selection())
        box.accept()
        desk.open()
    def timeline():
        import qt_shoot_alignment
        qt_shoot_alignment.show(w,box,selection(),plan)
    align = w.button(actions,'Align timeline…',timeline)
    button = w.button(actions,'Plan combined shoot…',plan,'primary')
    def update():
        items = chosen()
        summary.setText(f'{1+len(items)} cameras   /   {len(reference.clips)+sum(len(g.clips) for g in items)} clips')
        button.setEnabled(bool(items))
        align.setEnabled(bool(items))
    def select():
        i = view.currentRow()
        if not 0<=i<len(matches): return
        m = matches[i]
        tracks.compare(reference,m)
        detail.setText(m.group.camera+'   ·   '+m.group.window+'   ·   '+str(m.group.root))
    view.itemChanged.connect(update)
    view.itemSelectionChanged.connect(select)
    if matches: view.selectRow(0)
    update()
    box.open()
