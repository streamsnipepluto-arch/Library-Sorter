"""Berserk Studios multitrack editor, scoped to a fixed sequence version."""
import qt_layer_live as live
from pathlib import Path
import tempfile
from uuid import uuid4
from PySide6.QtCore import Qt,QUrl,QPoint,QRect
from PySide6.QtGui import QImage,QColor,QPainter,QPixmap,QDesktopServices,QShortcut
from PySide6.QtWidgets import (QDialog,QLabel,QVBoxLayout,QComboBox,QSpinBox,QMessageBox,
                               QWidget,QSizePolicy,QFileDialog,QInputDialog,QSlider,QScrollBar,QCheckBox)
import berserk_brand as brand
import cut_mix
import multitrack as mt
import qt_media
from qt_filmstrip import Artwork
from qt_track_workspace import Workspace
from qt_cut_playback import clock
from qt_tools import row,label


class ScrubPreview(QWidget):
    """Label the last decoded thumbnail with its own frame number. Never retain a decoder surface."""
    def __init__(self,p):
        super().__init__(p)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedSize(180,128)
        self.index = None
        self.picture = None
        self.hide()

    def target(self,index):
        if self.isHidden(): self.picture = None
        self.index = index
        p = self.parentWidget()
        slider = p.slider
        x = round(index*slider.width()/max(1,p.player.last))
        pos = slider.mapTo(p,QPoint(x,0))
        self.move(max(0,min(p.width()-self.width(),pos.x()-90)),max(0,pos.y()-134))
        self.show()
        self.raise_()
        self.update()

    def preview(self,index,width,layers):
        if self.isHidden(): return
        if layers and not isinstance(layers[0][0],QImage):
            # The native viewer owns the textures. Capture only its displayed frame.
            view = self.parentWidget().monitor
            if getattr(view,'audit_index',None)!=index: return
            self.picture = QPixmap.fromImage(view.grabFramebuffer()).scaled(
                176,99,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        else:
            self.picture = QPixmap(176,99)
            with QPainter(self.picture) as g: live.draw(g,self.picture.rect(),layers,width)
        self.picture_index = index
        self.update()

    def paintEvent(self,event):
        with QPainter(self) as g:
            g.fillRect(self.rect(),QColor('#101010'))
            g.setPen(Qt.white)
            g.drawRect(self.rect().adjusted(0,0,-1,-1))
            if self.picture is None: g.drawText(QRect(2,2,176,99),Qt.AlignCenter,'Seeking…')
            else: g.drawPixmap((180-self.picture.width())//2,2,self.picture)
            shown = self.index if self.picture is None else self.picture_index
            g.drawText(QRect(2,101,176,25),Qt.AlignCenter,f'Frame {shown+1}')


class Playhead(QSlider):
    def __init__(self,p):
        super().__init__(Qt.Horizontal,p)
        self.p = p
        self.scrubbing = False

    def move_head(self,event,finish=False):
        x = min(1,max(0,(event.position().x()-4)/max(1,self.width()-9)))
        self.p.player.scrub(round(self.maximum()*x),finish)

    def mousePressEvent(self,event):
        if event.button()!=Qt.LeftButton: return super().mousePressEvent(event)
        self.scrubbing = True
        self.move_head(event)

    def mouseMoveEvent(self,event):
        if self.scrubbing: self.move_head(event)
        else: super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        if self.scrubbing and event.button()==Qt.LeftButton:
            self.scrubbing = False
            self.move_head(event,True)
        else: super().mouseReleaseEvent(event)


class Tracks(QWidget):
    left = 153
    step = 21
    def __init__(self,p):
        super().__init__(p)
        self.p = p
        self.drag = self.ghost = None
        self.setAcceptDrops(True)
        self.drop_target = None
        self.setMouseTracking(True)
        self.span = p.duration
        self.previous = p.slider.value()
        self.scroll = QScrollBar(Qt.Horizontal)
        self.scroll.setAccessibleName('Timeline window')
        self.scroll.setRange(0,0)
        self.scroll.valueChanged.connect(self.update)
        self.scale = QLabel('1.0×')
        self.snap = QCheckBox('Snap')
        self.snap.setChecked(True)
        self.snap.setToolTip('Snap within 8 pixels of a cut or playhead. Hold Shift to bypass.')
        self.scrubbing = False
        self.visual = QCheckBox('Previews')
        self.visual.setChecked(True)
        self.visual.setToolTip('Source filmstrips and stereo peaks from −72 dBFS to full scale. Turn off for compact tracks.')
        self.vertical = QScrollBar(Qt.Vertical)
        self.vertical.setAccessibleName('Scroll track lanes')
        self.vertical.setSingleStep(self.step)
        self.art = Artwork(self)
        self.snapshot = None
        self.occupied = set()
        self.heights = {}
        self.resizing = None
        self.setMinimumHeight(132)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        self.visual.toggled.connect(self.toggle_previews)
        self.vertical.valueChanged.connect(self.art.invalidate)
        self.scroll.valueChanged.connect(self.art.invalidate)
        self.reflow()
        self.setToolTip('Drag below a track name to resize. Double-click to reset. Drag the ruler to scrub. Click L to lock edits. H hides video. M mutes audio. S solos audio. Drag clips to move.')
        self.setAccessibleName('Four video and eight audio tracks')

    def toggle_previews(self,*_):
        self.art.cache.clear()
        self.reflow()

    def row_height(self,t):
        if not self.visual.isChecked(): return self.step
        if t in self.heights: return self.heights[t]
        if t not in self.occupied: return self.step
        return 66 if t in mt.VIDEO else 56

    def top(self,j):
        return 25-self.vertical.value()+sum(self.row_height(t) for t in mt.TRACKS[:j])

    def dragEnterEvent(self,e):
        if self.p.browser.payload(e):
            e.setDropAction(Qt.CopyAction)
            e.accept()

    def dragMoveEvent(self,e):
        x,y = e.position().toPoint().toTuple()
        j = self.lane(y)
        self.drop_target = None
        if self.left<=x<self.width() and 0<=j<len(mt.TRACKS):
            action = 'overwrite' if e.modifiers() & Qt.ShiftModifier else 'insert'
            frame = round(self.ms(x)*30/1000)
            if frame*1000//30>self.p.duration: frame -= 1
            self.drop_target = j,frame,action
            e.setDropAction(Qt.CopyAction)
            e.accept()
        else: e.ignore()
        self.update()

    def dragLeaveEvent(self,e):
        self.drop_target = None
        self.update()

    def dropEvent(self,e):
        item = self.p.browser.payload(e)
        self.dragMoveEvent(e)
        target = self.drop_target
        self.dragLeaveEvent(e)
        if not item or not target:
            e.ignore()
            return
        j,frame,action = target
        self.p.w.safe(lambda:self.p.browser.place(item,mt.TRACKS[j],frame,action))

    def lane(self,y):
        if y<25: return -1
        return next((i for i in range(12) if y<self.top(i+1)),12)

    def reflow(self):
        self.snapshot = self.p.data
        self.occupied = {c['track'] for c in self.snapshot['clips']}
        total = sum(self.row_height(t) for t in mt.TRACKS)
        limit = max(1,self.height()-25)
        self.vertical.setRange(0,max(0,total-limit))
        self.vertical.setPageStep(limit)
        self.vertical.setVisible(total>limit)
        self.art.invalidate()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.reflow()

    def span_px(self):
        return max(1,self.width()-self.left)

    def x(self,t):
        return self.left+round((t-self.scroll.value())*self.span_px()/self.span)

    def ms(self,x):
        if x>=self.width()-1 and self.scroll.value()+self.span==self.p.duration:
            return self.p.duration-1
        value = self.scroll.value()+round((x-self.left)*self.span/self.span_px())
        return max(0,min(self.p.duration-1,value))

    def zoom(self,factor,anchor=None):
        if self.drag or self.scrubbing: return
        if anchor is None:
            anchor = self.p.slider.value()
            if not self.scroll.value()<=anchor<self.scroll.value()+self.span:
                anchor = self.scroll.value()+self.span//2
        ratio = (anchor-self.scroll.value())/self.span
        duration = self.p.duration
        self.span = min(duration,max(200,round(self.span/factor))) if factor else duration
        self.scroll.setRange(0,duration-self.span)
        self.scroll.setPageStep(self.span)
        self.scroll.setSingleStep(max(1,self.span//10))
        self.scroll.setValue(round(anchor-ratio*self.span))
        self.scale.setText(f'{duration/self.span:.1f}×')
        self.art.invalidate()
        self.update()

    def wheelEvent(self,e):
        x = e.position().x()
        dy = e.angleDelta().y()
        if x<self.left and self.vertical.maximum() and dy:
            self.vertical.setValue(self.vertical.value()-round(dy*self.step/120))
            return
        if x<self.left or not dy: return e.ignore()
        if e.modifiers() & Qt.ShiftModifier:
            self.scroll.setValue(self.scroll.value()-round(dy*self.span/600))
        else:
            self.zoom(2 if dy>0 else .5,self.ms(x))
        e.accept()

    def follow(self,at):
        if at!=self.previous and not self.drag and not self.scrubbing and not self.scroll.value()<=at<self.scroll.value()+self.span:
            self.scroll.setValue(at-self.span//2)
        self.previous = at
        self.update()

    def hit(self,x,i):
        at = self.ms(x)
        for c in self.p.data['clips']:
            if c['track']!=mt.TRACKS[i] or not c['start']<=at<c['start']+c['length']: continue
            a,b = self.x(c['start']),self.x(c['start']+c['length'])
            if b-a>=16:
                if x-a<=6: return c,'head'
                if b-x<=6: return c,'tail'
            return c,None
        return None,None

    def grip(self,x,y):
        if x>=self.left or y<25 or not self.visual.isChecked(): return None
        for i,t in enumerate(mt.TRACKS):
            if abs(y-self.top(i+1))<=3: return t

    def mouseDoubleClickEvent(self,e):
        t = self.grip(*e.position().toTuple())
        if t and e.button()==Qt.LeftButton:
            self.resizing = None
            self.heights.pop(t,None)
            self.reflow()
            return
        super().mouseDoubleClickEvent(e)

    def resize_lane(self,y):
        t,origin,height = self.resizing
        self.heights[t] = max(self.step,min(200,round(height+y-origin)))
        self.reflow()

    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton: return
        p = self.p
        x,y = e.position().toTuple()
        grip = self.grip(x,y)
        if grip:
            self.resizing = grip,y,self.row_height(grip)
            return
        i = self.lane(y)
        if i<0:
            if x<self.left: return
            self.scrubbing = True
            p.player.scrub(self.ms(x))
            return
        if i>=len(mt.TRACKS): return
        t = mt.TRACKS[i]
        if x<self.left:
            if x<42: p.track.setCurrentText(t)
            elif x<108 or t in mt.AUDIO:
                action = 'locked' if x<75 else 'muted' if x<108 else 'solo'
                p.w.safe(lambda:p.change(action,track=t))
            return
        c,edge = self.hit(x,i)
        p.selected = c['id'] if c else None
        if not c: p.slider.setValue(self.ms(x))
        p.sync()
        p.track.setCurrentText(t)
        if c:
            points = {0,p.duration,p.slider.value()}
            for other in p.data['clips']:
                if other['id'] not in (c['id'],c['link']):
                    points.update((other['start'],other['start']+other['length']))
            self.mode = p.tool.currentData()
            if self.mode in ('slip','slide'): edge = None
            if self.mode in ('roll','ripple'):
                if edge: p.side.setCurrentIndex(int(edge=='tail'))
                else: edge = p.side.currentData()
            self.drag = (c,edge,x,i,points)

    def proposal(self,e):
        c,edge,x,i,points = self.drag
        xx,yy = e.position().toTuple()
        j = self.lane(yy)
        if not 0<=j<12 or not self.left<=xx<self.width(): return
        if edge or self.mode: j = i
        if i==j and abs(xx-x)<3: return
        a,n = c['start'],c['length']
        original = a+n if edge=='tail' else a
        raw = original+round((xx-x)*self.span/self.span_px())
        if self.mode=='slip':
            delta = round((raw-a)*30/1000)
            shift = self.p.frame_shift(c['trim'],delta)
            return a,a+n,i,None,shift
        lo,hi = 0,self.p.duration-n
        if edge=='head': lo,hi = max(0,a-c.get('head',0)),a+n-34
        if edge=='tail': lo,hi = a+34,min(self.p.duration,a+n+c.get('tail',0))
        if self.mode=='ripple':
            if edge=='tail': hi = a+n+c.get('tail',0)
            else: lo = a-c.get('head',0)
        if lo>hi: return
        value = min(hi,max(lo,raw))
        guide = None
        if self.snap.isChecked() and not e.modifiers() & Qt.ShiftModifier:
            candidates = [(abs(pt-off-value),pt-off,pt) for pt in points
                          for off in ((0,) if edge else (0,n)) if lo<=pt-off<=hi]
            if candidates:
                distance,target,pt = min(candidates)
                if distance*self.span_px()<=8*self.span:
                    value,guide = target,pt
        if (edge or self.mode) and guide is None and lo<value<hi:
            value = min(hi,max(lo,(round(value*30/1000)*1000+29)//30))
        delta = value-original
        if edge=='head' and self.mode=='ripple': return a,a+n-delta,j,guide,delta
        if edge=='head': return value,a+n,j,guide,delta
        if edge=='tail': return a,value,j,guide,delta
        return value,value+n,j,guide,delta

    def mouseMoveEvent(self,e):
        if self.resizing: return self.resize_lane(e.position().y())
        if self.scrubbing: return self.p.player.scrub(self.ms(e.position().x()))
        if self.drag:
            self.ghost = self.proposal(e)
            self.update()
            return
        x,y = e.position().toTuple()
        i = self.lane(y)
        if self.grip(x,y): return self.setCursor(Qt.SizeVerCursor)
        edge = x>=self.left and 0<=i<12 and self.hit(x,i)[1]
        self.setCursor(Qt.SizeHorCursor if edge else Qt.ArrowCursor)

    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton: return
        if self.resizing:
            self.resize_lane(e.position().y())
            self.resizing = None
            return
        if self.scrubbing:
            self.scrubbing = False
            self.p.player.scrub(self.ms(e.position().x()),True)
            return
        if not self.drag: return
        c,edge,*_ = self.drag
        result = self.proposal(e)
        self.drag = self.ghost = None
        self.update()
        if not result or self.p.selected!=c['id'] or mt.find(self.p.data,c['id']) is not c: return
        start,end,j,_,delta = result
        if self.mode:
            self.p.w.safe(lambda:self.p.change(self.mode,edge=edge or 'tail',delta=delta))
        elif edge:
            self.p.w.safe(lambda:self.p.change('trim',edge=edge,at=start if edge=='head' else end))
        else:
            self.p.w.safe(lambda:self.p.change('move',track=mt.TRACKS[j],start=start))

    def paintEvent(self,event):
        p = self.p
        g = QPainter(self)
        try:
            g.fillRect(self.rect(),QColor('#111113'))
            g.setPen(QColor('#c5c5ca'))
            ticks = max(1,self.span_px()//125)
            for i in range(ticks):
                at = self.scroll.value()+self.span*i//ticks
                g.drawText(self.x(at),16,clock(at))
            g.setClipRect(0,25,self.width(),self.height()-25)
            for j,t in enumerate(mt.TRACKS):
                y = self.top(j)
                g.fillRect(0,y,self.width(),self.row_height(t)-1,QColor('#202022' if j%2 else '#19191b'))
                g.setPen(QColor('white'))
                g.drawText(9,y+15,t)
                if self.visual.isChecked():
                    g.fillRect(8,self.top(j+1)-3,22,2,QColor('#69696e'))
                for x,k,s in [(42,'locked','L'),(75,'muted','H' if t in mt.VIDEO else 'M'),(108,'solo','S')]:
                    if k=='solo' and t in mt.VIDEO: continue
                    on = t in p.data[k]
                    if on: g.fillRect(x,y,30,19,QColor('white'))
                    g.setPen(QColor('#111111' if on else '#bebec3'))
                    g.drawText(x+10,y+15,s)
            g.setClipRect(self.left,25,self.span_px(),self.height()-25)
            for c in p.data['clips']:
                t = c['track']
                y = self.top(mt.TRACKS.index(t))
                height = self.row_height(t)
                if y>=self.height() or y+height<=25: continue
                a,b = self.x(c['start']),self.x(c['start']+c['length'])
                if b<=self.left or a>=self.width(): continue
                x = max(self.left,a)
                w = max(1,min(b,self.width())-x-1)
                active = p.selected==c['id']
                color = '#f1f1f1' if active else '#373739' if not mt.enabled(p.data,t) else '#626269' if t in mt.VIDEO else '#494950'
                g.fillRect(x,y,w,height-2,QColor(color))
                if height>=36:
                    g.fillRect(x,y+19,w,height-22,QColor('#18181b'))
                    self.art.paint(g,c,y+19,height-22,mt.enabled(p.data,t))
                if b-a>=16:
                    for line in (a+3,b-5):
                        if self.left<=line<self.width():
                            g.fillRect(line,y+4,2,11,QColor('#222222' if active else '#dddddd'))
                if w>26:
                    g.setPen(QColor('black' if active else 'white'))
                    caption = ('=  ' if c['link'] else '')+name(c)
                    pieces = self.art.visible.get(c['id'],())
                    if pieces and pieces[0][-1]: caption = 'Sampled · '+caption
                    g.drawText(x+8,y+15,g.fontMetrics().elidedText(caption,Qt.ElideMiddle,w-16))
            g.setClipRect(self.left,0,self.span_px(),self.height())
            pos = self.x(p.slider.value())
            if self.left<=pos<self.width(): g.fillRect(pos,19,2,self.height(),QColor('white'))
            if self.ghost:
                start,end,j,guide,delta = self.ghost
                x = max(self.left,self.x(start))
                w = min(self.width(),self.x(end))-x
                g.setPen(Qt.white)
                if w>0:
                    g.save()
                    g.setClipRect(self.left,25,self.span_px(),self.height()-25)
                    g.drawRect(x,self.top(j),w-1,self.row_height(mt.TRACKS[j])-3)
                    g.restore()
                if guide is not None and self.left<=self.x(guide)<=self.width():
                    g.fillRect(min(self.width()-2,self.x(guide)),0,2,self.height(),QColor('white'))
                g.fillRect(self.left,0,self.span_px(),22,QColor('#111113'))
                detail = clock(start)+'   →   '+clock(end)+'     '+str(end-start)+' ms'
                if self.mode=='slip': detail = 'Source in   '+str(self.drag[0]['trim']+delta)+' ms'
                if self.mode: detail = f'{self.mode.title()}   {delta:+d} ms     '+detail
                g.drawText(self.left+4,16,detail+('    SNAP' if guide is not None else ''))
            if self.drop_target:
                j,frame,action = self.drop_target
                track = mt.TRACKS[j]
                ms = frame*1000//30
                g.fillRect(self.left,self.top(j),self.span_px(),self.row_height(track),QColor(255,255,255,40))
                g.fillRect(min(self.width()-2,self.x(ms)),22,2,self.height(),QColor('white'))
                g.fillRect(self.left,0,self.span_px(),22,QColor('#111113'))
                g.setPen(Qt.white)
                g.drawText(self.left+5,16,f'{action.title()}   ·   {track}   /   {clock(ms)}')
        finally: g.end()


def name(c):
    if c.get('take_name'): return c['take_name']
    return Path(c['item']['rel']).name if c['item'] else 'Master mix'


class Layers(QDialog):
    def __init__(self,parent,rev,version,base):
        super().__init__(parent)
        w = self.w = parent.w
        self.store = mt.Store(w.directory,rev,version)
        self.base = base
        self.latest = self.version = self.store.latest()
        self.model = mt.Layers(self.store.read(self.latest) if self.latest else base)
        self.saved = self.data
        self.duration = self.data['duration']
        self.selected = None
        self.preview_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.setWindowTitle(f'Berserk Studios   /   {rev.name}   /   Sequence V{version}')
        self.resize(min(w.width()-30,1190),min(w.height()-40,825))
        body = QVBoxLayout(self)
        top = row(body)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(43,43,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        top.addWidget(logo)
        label(top,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
        label(top,'Track editor','title').setWordWrap(False)
        top.addStretch()
        self.badge = label(top,'','eyebrow')
        self.source = None
        w.button(top,'Open source…',self.open_source)
        w.button(top,'History',self.load)
        w.button(top,'Save layers',self.save,'primary')
        w.button(top,'Close',self.reject)
        self.workspace = desk = Workspace(self,body,top)
        self.transport_body = desk.upper
        self.gpu_profile = w.gpu.profile() if hasattr(w,'gpu') else {}
        self.monitor = live.monitor(self.gpu_profile.get('software',False))
        self.monitor.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.viewers = row(desk.screen)
        program = QWidget()
        program_layout = QVBoxLayout(program)
        program_layout.setContentsMargins(0,0,0,0)
        self.program_title = label(program_layout,'PROGRAM   /   TIMELINE','eyebrow')
        self.program_title.setWordWrap(False)
        self.program_title.hide()
        self.monitor.setAccessibleName('Program monitor')
        program_layout.addWidget(self.monitor,1)
        self.viewers.addWidget(program,1)
        from PySide6.QtWidgets import QTabWidget
        from qt_media_bins import Browser
        self.tabs = QTabWidget()
        pane = QVBoxLayout(desk.inspector)
        pane.setContentsMargins(0,0,0,0)
        pane.addWidget(self.tabs)
        inspector = QWidget()
        self.browser = Browser(self,parent)
        self.tabs.addTab(inspector,'Inspector')
        self.tabs.addTab(self.browser,'Project media')
        from qt_selects import SelectsPanel
        self.selects = SelectsPanel(self)
        self.tabs.addTab(self.selects,'Selects')
        self.tabs.setCornerWidget(desk.inspector.button)
        props = QVBoxLayout(inspector)
        desk.inspector.setObjectName('panel')
        heading = row(props)
        label(heading,"INSPECTOR","eyebrow").setWordWrap(False)
        self.title = label(heading,'','brand')
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        heading.setStretch(1,1)
        self.title.setWordWrap(False)
        place = row(props)
        self.track = QComboBox()
        self.track.addItems(mt.TRACKS)
        self.track.setCurrentText('V2')
        place.addWidget(self.track)
        def spin(line,title,lo,hi):
            label(line,title).setWordWrap(False)
            field = QSpinBox()
            field.setAccessibleName(title)
            field.setRange(lo,hi)
            line.addWidget(field)
            return field
        self.at = spin(place,'Start ms',0,self.duration-1)
        w.button(place,'Move',lambda:self.change('move',track=self.track.currentText(),start=self.at.value()))
        style = row(props)
        self.opacity = spin(style,'Opacity %',0,100)
        self.size_box = spin(style,'Size %',1,100)
        self.gain = spin(style,'dB',-60,12)
        loc = row(props)
        self.xx = spin(loc,'X %',0,100)
        self.yy = spin(loc,'Y %',0,100)
        w.button(loc,'Apply',self.apply_style,'primary')
        edits = row(props)
        self.link = w.button(edits,'Link',self.pair)
        w.button(edits,'Split',lambda:self.change('split',at=self.slider.value()))
        w.button(edits,'Remove',lambda:self.change('remove'))
        line = row(desk.upper)
        self.time = label(line,'','brand')
        self.time.setWordWrap(False)
        self.slider = Playhead(self)
        self.slider.setRange(0,self.duration-1)
        self.slider.setAccessibleName('Layer playhead')
        self.slider.setStyleSheet('QSlider::groove:horizontal {height:3px;background:#333;} QSlider::sub-page:horizontal {background:white;} QSlider::handle:horizontal {background:white;width:9px;margin:-4px 0;}')
        line.addWidget(self.slider,1)
        self.player = live.Player(self,line)
        self.thumbnail = ScrubPreview(self)
        self.slider.setToolTip('Drag to scrub · J reverse · K stop · L forward · Repeat for 2× or 4× · Home / End')
        w.button(line,'Preview 5 s',lambda:self.output(True))
        self.tracks = Tracks(self)
        tools = row(desk.lower)
        label(tools,'TIMELINE','eyebrow').setWordWrap(False)
        for title,factor in [('−',.5),('+',2),('Fit',0)]:
            button = w.button(tools,title,lambda f=factor:self.tracks.zoom(f))
            button.setAccessibleName({.5:'Zoom out',2:'Zoom in',0:'Fit timeline'}[factor])
        tools.addWidget(self.tracks.scale)
        tools.addWidget(self.tracks.scroll,1)
        tools.addWidget(self.tracks.visual)
        tools.addWidget(self.tracks.snap)
        self.trim_in = w.button(tools,'Trim in',lambda:self.trim_at('head'))
        self.trim_out = w.button(tools,'Trim out',lambda:self.trim_at('tail'))
        self.trim_in.setToolTip('Start the selection at the playhead frame')
        self.trim_out.setToolTip('Keep the playhead frame and cut after it')
        tools.addWidget(desk.timeline.button)
        lanes = row(desk.lower)
        lanes.addWidget(self.tracks,1)
        lanes.addWidget(self.tracks.vertical)
        bar = row(desk.lower)
        self.undo = w.button(bar,'Undo',self.replay)
        self.redo = w.button(bar,'Redo',lambda:self.replay(True))
        w.button(bar,'Add media…',self.add)
        self.tool = QComboBox()
        self.tool.setAccessibleName('Timeline editing tool')
        for title,mode in [('Move / trim',''),('Ripple','ripple'),('Roll','roll'),('Slip','slip'),('Slide','slide')]:
            self.tool.addItem(title,mode)
        bar.addWidget(self.tool)
        self.side = QComboBox()
        self.side.setAccessibleName('Edit edge')
        self.side.addItem('In','head')
        self.side.addItem('Out','tail')
        self.side.setCurrentIndex(1)
        bar.addWidget(self.side)
        self.earlier = w.button(bar,'−1 frame',lambda:self.nudge(-1))
        self.later = w.button(bar,'+1 frame',lambda:self.nudge(1))
        self.ripple_delete = w.button(bar,'Ripple delete',lambda:self.change('ripple_delete'))
        self.ripple_delete.setToolTip('Remove the selection and shift later clips on every track. Undo restores them.')
        bar.addStretch()
        w.button(bar,'Export MP4…',lambda:self.output(False),'primary')
        self.note = label(body,'Drag below a track name to resize · Double-click to reset · Wheel to zoom · Shift + wheel to pan · J / K / L to search','sub')
        self.tool.currentIndexChanged.connect(self.tool_changed)
        self.slider.valueChanged.connect(self.player.seek)
        for key,fn in [('Ctrl+Z',self.replay),('Ctrl+Y',lambda:self.replay(True)),('Ctrl+S',self.save)]:
            QShortcut(key,self).activated.connect(lambda f=fn:w.safe(f))
        desk.restore()
        self.finished.connect(self.shutdown)
        self.finished.connect(self.deleteLater)
        self.sync()

    @property
    def data(self): return self.model.data

    def source_panel(self):
        if self.source is None:
            from qt_source_monitor import Source
            self.source = Source(self)
            self.viewers.insertWidget(0,self.source,1)
        return self.source

    def open_source(self):
        self.source_panel().choose()

    def shutdown(self):
        if self.source is not None: self.source.player.shutdown()
        self.browser.grid.shutdown()
        self.workspace.save()
        self.tracks.art.shutdown()
        self.player.shutdown()
        self.preview_dir.cleanup()

    def position(self):
        self.time.setText(clock(self.slider.value())+'   /   '+clock(self.duration))
        self.tracks.follow(self.slider.value())

    def trim_at(self,edge):
        self.player.pause()
        frame = self.player.current+(edge=='tail')
        at = min(self.duration,(frame*1000+29)//30)
        mode = self.tool.currentData()
        if mode in ('roll','ripple'):
            clip = mt.find(self.data,self.selected)
            boundary = clip['start']+(clip['length'] if edge=='tail' else 0)
            self.change(mode,edge=edge,delta=at-boundary)
        else:
            self.change('trim',edge=edge,at=at)

    @staticmethod
    def frame_shift(anchor,frames):
        # Repeated nudges follow the 30 fps grid without accumulating rounding error.
        if not frames: return 0
        index = round(anchor*30/1000)
        return ((index+frames)*1000+29)//30-anchor

    def tool_changed(self,*_):
        mode = self.tool.currentData()
        self.side.setEnabled(mode in ('ripple','roll'))
        chosen = bool(mt.find(self.data,self.selected))
        for button in (self.earlier,self.later): button.setEnabled(chosen and bool(mode))
        self.ripple_delete.setEnabled(chosen)
        self.trim_in.setEnabled(chosen and mode not in ('slip','slide'))
        self.trim_out.setEnabled(self.trim_in.isEnabled())
        self.note.setText({
            '':'Drag below a track name to resize · Double-click to reset · Wheel to zoom · Shift + wheel to pan',
            'ripple':'Drag an edge or nudge In / Out. Later clips on every track shift with the cut.',
            'roll':'Drag a shared cut or nudge In / Out. Both clips need to touch.',
            'slip':'Drag right for later source frames or left for earlier ones. The timeline position stays fixed.',
            'slide':'Drag a clip between two touching neighbors. Its source frames and length stay fixed.'
        }[mode])

    def nudge(self,direction):
        mode = self.tool.currentData()
        clip = mt.find(self.data,self.selected)
        if not mode or not clip: return
        edge = self.side.currentData()
        anchor = clip['start']
        if mode=='slip' or (mode=='ripple' and edge=='head'): anchor = clip['trim']
        elif mode!='slide' and edge=='tail': anchor += clip['length']
        self.change(mode,edge=edge,delta=self.frame_shift(anchor,direction))

    def sync(self):
        if self.browser.snapshot is not self.data: self.browser.populate()
        if self.tracks.snapshot is not self.data: self.tracks.reflow()
        if self.duration!=self.data['duration']:
            self.player.pause()
            fitted = self.tracks.span==self.duration
            self.duration = self.data['duration']
            self.player.last = (self.duration*30-1)//1000
            self.at.setMaximum(self.duration-1)
            blocked = self.slider.blockSignals(True)
            self.slider.setMaximum(self.duration-1)
            self.slider.blockSignals(blocked)
            self.tracks.zoom(0 if fitted else 1)
        self.tool_changed()
        c = mt.find(self.data,self.selected)
        self.badge.setText(f'LAYERS {self.version}'+('   ·   UNSAVED' if self.data!=self.saved else ''))
        self.title.setText(self.title.fontMetrics().elidedText(name(c),Qt.ElideMiddle,320) if c else 'Select a clip')

        self.undo.setEnabled(bool(self.model.undo))
        self.redo.setEnabled(bool(self.model.redo))
        self.link.setText('Unlink' if c and c['link'] else 'Link')
        for field,k in [(self.at,'start'),(self.xx,'x'),(self.yy,'y'),(self.opacity,'opacity'),(self.size_box,'size'),(self.gain,'gain')]:
            if c: field.setValue(c[k])
            field.setEnabled(bool(c and (k=='start' or (k=='gain')==(c['track'] in mt.AUDIO))))
        if c: self.track.setCurrentText(c['track'])
        self.player.seek()

    def change(self,action,**kw):
        self.model.change(action,self.selected,**kw)
        if action=='add': self.selected = kw['clips'][0]['id']
        self.sync()

    def replay(self,redo=False):
        self.model.replay(redo)
        self.sync()

    def apply_style(self):
        self.change('style',opacity=self.opacity.value(),size=self.size_box.value(),
                    x=self.xx.value(),y=self.yy.value(),gain=self.gain.value())

    def pair(self):
        self.player.pause()
        c = mt.find(self.data,self.selected)
        if not c: raise ValueError('Choose a clip.')
        if c['link']: return self.change('link')
        options = {o['track']+'   '+name(o):o['id'] for o in self.data['clips'] if not o['link'] and
                   o['track'][0]!=c['track'][0] and (o['start'],o['length'])==(c['start'],c['length'])}
        if not options: raise ValueError('Align an unlinked audio and video clip with equal start and length.')
        key,ok = QInputDialog.getItem(self,'Link','Partner',list(options),0,False)
        if ok: self.change('link',other=options[key])

    def add(self):
        self.player.pause()
        from qt_shorts import worker
        path,_ = QFileDialog.getOpenFileName(self,'Select local recording','','Media (*.mp4 *.mov *.mkv *.avi *.wav)')
        if not path: return
        item = cut_mix.source(Path(path))
        info = worker(self,dict(probe=item),'Checking media…','layer_render.py')
        if not info: return
        t = self.track.currentText()
        at = self.slider.value()
        if not info['video' if t in mt.VIDEO else 'audio']: raise ValueError('Choose a compatible track.')
        if info['length']<34: raise ValueError('No usable media duration.')
        trim,ok = QInputDialog.getInt(self,'Place media','Source in (ms)',0,0,info['length']-34)
        if not ok: return
        limit = min(info['length']-trim,self.duration-at)
        if limit<34: raise ValueError('Move the playhead earlier.')
        length,ok = QInputDialog.getInt(self,'Place media','Duration (ms)',limit,34,limit)
        if not ok: return
        added = mt.clip(t,at,length,item,trim)
        # Only the probe for a new recording supplies trustworthy extra handles.
        if trim: added['head'] = trim
        if trim+length<info['length']: added['tail'] = info['length']-trim-length
        self.change('add',clips=[added])

    def save(self):
        self.version = self.latest = self.store.save(self.data,self.version,self.latest)
        self.saved = self.data
        self.sync()
        self.note.setText('Layer version saved locally.')

    def load(self):
        self.player.pause()
        n,ok = QInputDialog.getInt(self,'Layer history','Version (0 opens the source sequence)',self.version,0,self.latest)
        if not ok or (self.saved!=self.data and not self.w.confirm('Load layers?','Discard unsaved layer changes?')): return
        self.model = mt.Layers(self.store.read(n) if n else self.base)
        self.version,self.saved,self.selected = n,self.data,None
        self.sync()

    def reject(self):
        self.player.pause()
        if self.saved!=self.data:
            choice = QMessageBox.question(self,'Unsaved layers','Save a new layer version?',
                QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
            if choice==QMessageBox.Cancel: return
            if choice==QMessageBox.Save:
                self.w.safe(self.save)
                if self.saved!=self.data: return
        super().reject()

    def output(self,preview):
        self.player.pause()
        from qt_shorts import worker
        import short_render,sorter
        req = dict(data=self.data)
        if preview:
            req['preview'] = self.slider.value()
            path = Path(self.preview_dir.name)/(uuid4().hex+'.mp4')
        else:
            choice,_ = QFileDialog.getSaveFileName(self,'Export layers','Layers.mp4','MP4 (*.mp4)',options=QFileDialog.DontConfirmOverwrite)
            if not choice: return
            path = Path(choice if choice.lower().endswith('.mp4') else choice+'.mp4')
            sorter.ensure(path.parent)
            if path.exists(): raise ValueError('Choose a new file name.')
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp)/'render.mp4'
            result = worker(self,dict(req,staged=str(staged)),'Rendering tracks…','layer_render.py')
            if not result: return
            short_render.publish(staged,path)
        if preview and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            raise ValueError('No MP4 player available.')
        self.note.setText(('Preview opened' if preview else 'Exported '+path.name)+
                          (' · Audio clipped. Reduce levels.' if result['peaks'] else ''))


def show(p,rev):
    p.pause()
    if p.saved!=p.model.items:
        if not p.w.confirm('Save sequence?','Save a sequence version before opening its track editor?'): return
        p.save()
    base = mt.initial(p.seq.rows,p.mix)
    # Retain the known source limits of shots trimmed in the sequence editor.
    bounds = {row['start']:(a,p.model.base[i][2]-b)
              for row,(i,a,b) in zip(p.seq.rows,p.model.items,strict=True)}
    for clip in base['clips']:
        head,tail = bounds[clip['start']]
        if head and clip['trim']>=head: clip['head'] = head
        if tail: clip['tail'] = tail
    box = Layers(p,rev,p.version,base)
    box.open()
    return box
