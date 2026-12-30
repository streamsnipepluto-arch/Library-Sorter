"""Interactive incoming shoot timeline. No media reads or edits."""
from datetime import datetime,timedelta

from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QColor,QPainter,QPixmap
from PySide6.QtWidgets import QComboBox,QDialog,QLabel,QScrollArea,QVBoxLayout,QWidget

import berserk_brand as brand
import shoot_alignment as engine
from qt_tools import fill,label,row,table

PAGE = 100


def stamp(ms,short=False):
    dt = datetime(1970,1,1)+timedelta(milliseconds=ms)
    return dt.strftime('%H:%M:%S') if short else dt.strftime('%Y-%m-%d  %H:%M:%S.%f')[:-3]


def elapsed(ms):
    minutes,rest = divmod(ms,60000)
    return f'{minutes:02}:{rest//1000:02}'+(f'.{rest%1000:03}' if rest%1000 else '')


class Tracks(QWidget):
    def __init__(self,data):
        super().__init__()
        self.data = data
        self.selected = None
        self.setMinimumHeight(76+40*len(data.names))
        self.setCursor(Qt.PointingHandCursor)
        self.fit()

    def fit(self):
        self.first = self.data.clips[0].start
        self.last = max(self.first+1,max(c.end for c in self.data.clips))
        self.update()

    def focus(self):
        if self.selected is None: return
        self.fit()
        a,b = self.selected.start,self.selected.end
        pad = max(1000,(b-a)//2)
        self.first,self.last = max(self.first,a-pad),min(self.last,b+pad)
        self.update()

    def left(self): return min(196,self.width()//3)

    def mousePressEvent(self,event):
        x,y = event.position().x(),event.position().y()
        if not self.left()<=x<=self.width()-16: return
        unit = (self.last-self.first)/max(1,self.width()-16-self.left())
        t = self.first+(x-self.left())*unit
        track = int((y-66)//40)
        if 0<=track<len(self.data.names):
            close = [c for c in self.data.clips if c.track==track and c.start-3*unit<=t<=c.end+3*unit]
            if close:
                self.pick(min(close,key=lambda c:(not c.start<=t<c.end,abs(t-c.start))))
                return
        for span in self.data.intervals:
            if span.start<=t<span.end:
                self.pick(span)
                return

    def paintEvent(self,event):
        p = QPainter(self)
        try:
            p.fillRect(self.rect(),QColor('#161617'))
            left,width = self.left(),self.width()-16-self.left()
            if width<1: return
            def x(t): return left+width*(t-self.first)/(self.last-self.first)
            def bar(item,y,h,shade):
                if item.end<self.first or item.start>self.last: return
                a,b = max(left,x(item.start)),min(left+width,x(item.end))
                p.fillRect(QRectF(min(a,left+width-2),y,max(2,b-a-1),h),QColor(shade))
            p.setPen(QColor('#ccccd1'))
            p.drawText(14,22,self.data.basis)
            p.drawText(14,52,'COVERAGE')
            for i in range(5):
                t = self.first+(self.last-self.first)*i/4
                pos = round(x(t))
                p.fillRect(pos,30,1,self.height()-36,QColor('#343437'))
                text = stamp(t,True) if self.last-self.first>=5000 else stamp(t)[-9:]
                p.drawText(pos-round(p.fontMetrics().horizontalAdvance(text)*i/4),22,text)
            colors = {'Gap':'#080809','Single':'#66666e','Overlap':'#ffffff','Uncertain':'#35353b'}
            for span in self.data.intervals:
                bar(span,39,13,colors[span.kind])
                if span.kind=='Gap' and self.first<=span.start and span.end<=self.last and x(span.end)-x(span.start)>35:
                    p.drawText(round((x(span.start)+x(span.end))/2)-12,51,'GAP')
            for i,name in enumerate(self.data.names):
                y = 68+40*i
                p.setPen(QColor('#eeeeef'))
                p.drawText(14,y+16,p.fontMetrics().elidedText(name,Qt.ElideRight,left-22))
                p.fillRect(left,y,width,22,QColor('#29292d'))
            for c in self.data.clips:
                y = 68+40*c.track
                bar(c,y,22,'#f8f8fa' if c.track==0 else '#b6b6bf')
                if c.start==c.end:
                    bar(c,y-4,30,'#ffffff')
                elif self.first<=c.start and c.end<=self.last and x(c.end)-x(c.start)>78:
                    p.setPen(QColor('#151517'))
                    p.drawText(round(x(c.start))+5,y+16,p.fontMetrics().elidedText(c.path.name,Qt.ElideMiddle,int(x(c.end)-x(c.start))-10))
            if self.selected:
                c = self.selected
                y,h = (65+40*c.track,28) if isinstance(c,engine.Clip) else (35,self.height()-40)
                p.setPen(QColor('#ffffff'))
                p.setBrush(QColor(255,255,255,30))
                p.drawRect(QRectF(x(c.start),y,max(2,x(c.end)-x(c.start)),h))
        finally: p.end()


def show(w,parent,bundle,plan):
    data = engine.align(bundle)
    box = QDialog(parent)
    box.setObjectName('shootAlignment')
    box.setWindowTitle('Berserk Studios   /   Multi-camera timeline')
    box.finished.connect(box.deleteLater)
    box.resize(min(1140,w.width()-24),min(760,w.height()-35))
    body = QVBoxLayout(box)
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(10)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(46,46,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(18)
    label(head,'Multi-camera timeline','title')
    head.addStretch()
    label(head,f'{len(data.names)} CAMERAS    /    {len(data.clips)} CLIPS','eyebrow').setWordWrap(False)
    label(body,bundle.title+'    /    '+stamp(data.clips[0].start)+'    /    '+data.basis,'brand')
    totals = row(body)
    for kind in ('Overlap','Single','Gap','Uncertain'):
        label(totals,kind.upper()+'    '+elapsed(data.duration(kind)),'brand')
    chart = Tracks(data)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(chart)
    scroll.setMinimumHeight(130)
    scroll.setMaximumHeight(min(288,chart.minimumHeight()+4))
    body.addWidget(scroll,2)
    unknown = sum(c.start==c.end for c in data.clips)
    label(body,'White shows multiple cameras, gray shows one. Click a clip or the coverage strip.'+
          (f'  {unknown} unknown durations. Ticks mark starts. Later totals are lower bounds.' if unknown else
           '  Times use minutes and seconds. Check recording clocks before ingest.'))
    controls = row(body)
    mode = QComboBox()
    mode.addItems(['Coverage','Overlap','Gap','Single','Uncertain','Clips'])
    controls.addWidget(mode)
    previous = w.button(controls,'Previous',lambda:display(page-1))
    counter = label(controls,'')
    following = w.button(controls,'Next',lambda:display(page+1))
    controls.addStretch()
    focus = w.button(controls,'Zoom to selection',chart.focus)
    w.button(controls,'Fit all',chart.fit)
    view = table(body,['Cameras','Start','End','Duration','Coverage'],'No intervals in this view.')
    view.setMinimumHeight(110)
    detail = label(body,'','guide')
    detail.setMaximumHeight(60)
    page,items,visible = 0,[],[]
    def describe(item):
        if isinstance(item,engine.Clip):
            return (item.path.name,stamp(item.start),stamp(item.end) if item.end>item.start else 'Unknown',
                    elapsed(item.end-item.start) if item.end>item.start else '—',data.names[item.track])
        return (', '.join(data.names[i] for i in item.cameras) or '—',stamp(item.start),stamp(item.end),
                elapsed(item.end-item.start),item.kind)
    def select():
        i = view.currentRow()
        item = visible[i] if 0<=i<len(visible) else None
        chart.selected = item
        focus.setEnabled(item is not None)
        if item and (item.start<chart.first or item.end>chart.last): chart.fit()
        chart.update()
        if isinstance(item,engine.Clip):
            text = f'Correction {item.adjustment/1000:+.3f} s    /    {item.path}'
            scroll.ensureVisible(0,80+item.track*40)
        elif item:
            text = {'Gap':'No selected camera recorded during this interval.',
                    'Uncertain':'Unknown clip lengths prevent a complete coverage count.',
                    'Overlap':'At least two cameras recorded together.',
                    'Single':'One camera recorded during this interval.'}[item.kind]
        else: text = 'Choose Clips to review individual recordings and applied corrections.'
        detail.setText(text)
        detail.setToolTip(text)
    def display(number,index=0):
        nonlocal page,visible
        page = number
        visible = items[page*PAGE:(page+1)*PAGE]
        counter.setText(f'{len(items)} results   /   {page+1} of {max(1,(len(items)+PAGE-1)//PAGE)}')
        previous.setEnabled(page>0)
        following.setEnabled((page+1)*PAGE<len(items))
        view.blockSignals(True)
        view.setHorizontalHeaderLabels(['Clip','Start','End','Duration','Camera'] if mode.currentText()=='Clips'
                                       else ['Cameras','Start','End','Duration','Coverage'])
        fill(view,[describe(item) for item in visible])
        if visible: view.selectRow(index)
        view.blockSignals(False)
        select()
    def populate(target=None):
        nonlocal items
        name = mode.currentText()
        items = data.clips if name=='Clips' else data.intervals if name=='Coverage' else [
            i for i in data.intervals if i.kind==name]
        display(*divmod(items.index(target) if target else 0,PAGE))
    def pick(item):
        mode.blockSignals(True)
        mode.setCurrentText('Clips' if isinstance(item,engine.Clip) else 'Coverage')
        mode.blockSignals(False)
        populate(item)
    chart.pick = pick
    view.itemSelectionChanged.connect(select)
    mode.currentIndexChanged.connect(lambda:populate())
    if not data.intervals: mode.setCurrentText('Clips')
    populate()
    actions = row(body)
    w.button(actions,'Back to comparison',box.reject)
    cache = {}
    def angles():
        import qt_camera_angles
        qt_camera_angles.show(w,box,bundle,data,chart.selected,cache)
    w.button(actions,'Compare angles…',angles).setEnabled(any(x.kind=='Overlap' for x in data.intervals))
    actions.addStretch()
    label(actions,'All selected groups enter the plan.').setWordWrap(False)
    def proceed():
        box.accept()
        plan()
    w.button(actions,'Plan combined shoot…',proceed,'primary')
    box.open()
