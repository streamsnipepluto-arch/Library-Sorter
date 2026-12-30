"""Read-only card coverage review. No erase or format action."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QComboBox

import berserk_brand as brand
from duplicates import size_text
from qt_tools import label,row,panel,table,fill,field


def show(center,report):
    box = QDialog(center)
    box.setWindowTitle('Berserk Studios   /   Card readiness')
    box.resize(center.size())
    layout = QVBoxLayout(box)
    top = row(layout)
    label(top,'').setPixmap(QPixmap(str(brand.LOGO)).scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    label(top,'Two copies verified per file' if report.covered else 'Keep the card · review required','title')
    top.addStretch()
    if not report.covered:
        center.window.button(top,'Preview repairs…',box.accept,'primary').setAutoDefault(False)
    label(top,report.checked,'eyebrow')
    cards = row(layout)
    verified = sum(f.status=='Verified' for f in report.findings)
    for title,value in [('CARDS',len(report.roots)),('VERIFIED FILES',verified),
                        ('REVIEW ITEMS',len(report.findings)-verified)]:
        part = panel(cards)
        label(part,title,'eyebrow')
        label(part,f'{value:,}','metric')
    label(layout,'Verification requires two SHA-256 matches on separate reported disks away from the cards. '
                 'This is a snapshot. Check your physical drives and rerun after changes.' if report.covered else
                 'Preview repairs checks all unresolved entries across pages and filters. Reconnect missing drives first. '
                 'Handle unrecognized files and protected folders separately. Then check again.','guide')
    controls = row(layout)
    mode = QComboBox()
    mode.addItems(['Needs review','All entries','Verified'])
    if report.covered: mode.setCurrentIndex(1)
    controls.addWidget(mode)
    search = field(controls,'Filter by path or status')
    counter = label(controls,'')
    view = table(layout,['Card path','Status','Size'],'No matching entries')
    details = QPlainTextEdit()
    details.setReadOnly(True)
    details.setMaximumHeight(145)
    layout.addWidget(details)
    bottom = row(layout)
    label(bottom,'Reports / '+report.filename)
    back = center.window.button(bottom,'Previous',lambda:render(-1))
    next_page = center.window.button(bottom,'Next',lambda:render(1))
    center.window.button(bottom,'Back to ingest',box.accept)
    page = 0
    visible = []

    def select():
        i = view.currentRow()
        if 0<=i<len(visible):
            item = visible[i]
            details.setPlainText('\n'.join([item.path,item.status,*item.evidence,item.digest]))

    def render(step=0):
        nonlocal page,visible
        query = search.text().casefold()
        selected = mode.currentIndex()
        rows = [f for f in report.findings if (selected==1 or (f.status=='Verified')==(selected==2))
                and query in (f.path+' '+f.status).casefold()]
        page = max(0,min(page+step,(len(rows)-1)//100)) if step else 0
        visible = rows[page*100:page*100+100]
        counter.setText(f'{len(rows):,} entries · Page {page+1}')
        back.setEnabled(page>0)
        next_page.setEnabled((page+1)*100<len(rows))
        details.clear()
        fill(view,[(f.path,f.status,size_text(f.size) if f.status not in
                    ('Cannot inventory','No readable files') else '—') for f in visible])
        if visible: view.selectRow(0)

    view.itemSelectionChanged.connect(select)
    search.textChanged.connect(lambda:render())
    mode.currentIndexChanged.connect(lambda:render())
    render()
    result = box.exec()
    box.deleteLater()
    return result==QDialog.Accepted and not report.covered
