"""Review watched video groups before handing one to verified ingest."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel

import berserk_brand as brand
from duplicates import size_text
import incoming_shoots
import production_templates
import qt_ingest
from qt_tools import fill,label,panel,row,selected,table


def show(w,include=False):
    if w.worker: return
    w.job('Grouping incoming shoots',
          lambda p,c:incoming_shoots.discover(w.directory,p,c,include),
          lambda result:review(w,*result,include),True)


def review(w,groups,offline,include=False):
    box,body = w.dialog('Berserk Studios   /   Incoming shoots')
    box.setObjectName('incomingShoots')
    box.resize(min(1080,w.width()-32),min(700,w.height()-36))
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(10)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(46,46,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(16)
    label(head,'Incoming shoots','title')
    head.addStretch()
    def switch():
        box.accept()
        show(w,not include)
    w.button(head,'Hide previous imports' if include else 'Include previous imports',switch)
    cards = row(body)
    for title,value in [('SHOOT GROUPS',len(groups)),('VIDEO CLIPS',sum(len(g.clips) for g in groups)),
                        ('UNDATED CLIPS',sum(len(g.clips) for g in groups if not g.clips[0].stamp)),
                        ('UNAVAILABLE FOLDERS',offline)]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,f'{value:,}','metric')
    label(body,'Groups use folder names, recorded camera and capture day. Gaps of 3 hours start a new group. Confirm uncertain dates and camera labels.')
    view = table(body,['Suggested shoot','Capture window','Camera','Clips','Size','Layout'],
                 'No matching clips. Open Watched folders and run Check now to read video metadata.')
    view.setMinimumHeight(100)
    details = label(body,'')
    files = table(body,['Source file','Recorded time','Evidence','Size','Receipt'])
    files.setMinimumHeight(80)
    foot = row(body)
    w.button(foot,'Close',box.reject)
    def manage():
        import qt_watches
        box.accept()
        qt_watches.show(w)
    w.button(foot,'Watched folders…',manage)
    foot.addStretch()
    back = w.button(foot,'Previous',lambda:draw(start-100))
    page = label(foot,'')
    forward = w.button(foot,'Next',lambda:draw(start+100))
    def configure():
        group = selected(view,rows)
        desk = qt_ingest.Center(w,group)
        box.accept()
        desk.open()
    def compare():
        import qt_cross_camera
        group = selected(view,rows)
        box.accept()
        qt_cross_camera.show(w,group,groups,offline,include)
    compare_button = w.button(foot,'Compare cameras…',compare)
    plan = w.button(foot,'Plan selected shoot…',configure,'primary')
    start = 0
    rows = []
    def select():
        i = view.currentRow()
        files.setRowCount(0)
        plan.setEnabled(0<=i<len(rows))
        compare_button.setEnabled(0<=i<len(rows) and bool(rows[i].clips[0].stamp) and rows[i].camera!='Unknown camera')
        compare_button.setToolTip('Select a group with a recorded camera and capture time.')
        details.clear()
        if not 0<=i<len(rows): return
        g = rows[i]
        layout = next(t for t in production_templates.PRESETS if t.name==g.layout)
        day = g.clips[0].stamp[:10] or 'Undated'
        path = ' / '.join((layout.folder(g.title),layout.route(day,'Video'),g.camera))
        info = 'Suggested folder   ·   '+path
        if len(g.clips)>100: info += '   ·   First 100 clips shown. Review lists every copy.'
        details.setText(info)
        details.setToolTip(str(g.root))
        fill(files,[(str(c.path.relative_to(g.root)),c.stamp or 'Undated',c.status,size_text(c.sig[2]),
                     'Recorded' if c.recorded else 'New') for c in g.clips[:100]])
        for i,c in enumerate(g.clips[:100]): files.item(i,0).setToolTip(str(c.path))
    def draw(offset):
        nonlocal start,rows
        start = offset
        rows = groups[start:start+100]
        fill(view,[(g.title,g.window,g.camera,len(g.clips),size_text(sum(c.sig[2] for c in g.clips)),g.layout)
                   for g in rows])
        back.setEnabled(start>0)
        forward.setEnabled(start+100<len(groups))
        page.setText(f'{start//100+1} / {max(1,(len(groups)+99)//100)}')
        if rows: view.selectRow(0)
        select()
    view.itemSelectionChanged.connect(select)
    draw(0)
    box.open()
