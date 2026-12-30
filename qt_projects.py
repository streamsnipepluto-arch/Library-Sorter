"""Berserk Studios unified production dashboard."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QPlainTextEdit,QVBoxLayout,QLineEdit,QLabel,
                               QTabBar,QHeaderView,QAbstractItemView)
import berserk_brand as brand
import media_cache
import production_dashboard as dashboard
import production_projects as projects
import qt_media
import qt_production_backups
import qt_recovery_media
import qt_production_archive as packages
from qt_tools import row,label,combo,table,fill,panel


def launch(w,selection=None,query='',mode='All revisions',tab=0):
    w.job('Loading production dashboard',lambda p,c:dashboard.snapshot(w.directory,p,c),
          lambda entries:show(w,entries,selection,query,mode,tab),True)


def show(w,entries=None,selection=None,query='',mode='All revisions',tab=0):
    from qt_multicam import Production
    if entries is None: entries = dashboard.snapshot(w.directory)
    box = QDialog(w)
    box.setWindowTitle('Berserk Studios   /   Production dashboard')
    box.resize(min(1200,w.width()-20),min(770,w.height()-20))
    layout = QVBoxLayout(box)
    layout.setSpacing(7)
    layout.setContentsMargins(18,14,18,14)
    header = row(layout)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(50,50,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    header.addWidget(logo)
    title = QVBoxLayout()
    header.addLayout(title)
    label(title,'BERSERK STUDIOS   /   LIBRARY SORTER','eyebrow')
    label(title,'Production dashboard','title')
    header.addStretch()
    import qt_cut_projects
    w.button(header,'Rough cuts…',lambda:(box.accept(),qt_cut_projects.show(w)))
    w.button(header,'Media cache',lambda:(box.accept(),w.media_cache()))
    w.button(header,'Refresh',lambda:refresh())
    w.button(header,'Close',box.reject)
    metrics = row(layout)
    for text,value in [('SAVED REVISIONS',len(entries)),
                       ('MEDIA ISSUES',sum(r.blocked for r in entries)),
                       ('PROXY ISSUES',sum(bool(r.unavailable) for r in entries)),
                       ('BACKUP GAPS',sum(r.gap or bool(r.backup_issues) for r in entries))]:
        card = panel(metrics)
        card.setContentsMargins(14,8,14,8)
        card.setSpacing(2)
        label(card,text,'eyebrow')
        label(card,f'{value:,}','metric')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Find a project, revision, track or path')
    search.setClearButtonEnabled(True)
    search.setText(query)
    bar.addWidget(search,1)
    filters = combo(bar,['All revisions','Needs attention','Media issues','Proxy issues','Backup gaps','No media check'])
    filters.setCurrentText(mode)
    count = label(bar,'','sub')
    count.setWordWrap(False)
    listing = table(layout,['Production','Revision','Originals','Proxies','Backups','Media check','Saved'],
                    'Save a project in Production timeline to see it here.')
    listing.setMinimumHeight(126)
    listing.verticalHeader().setDefaultSectionSize(31)
    layout.setStretchFactor(listing,3)
    listing.horizontalHeader().setMinimumSectionSize(66)
    listing.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    listing.setObjectName('revisions')
    strip = row(layout)
    tabs = QTabBar()
    for text in ('Recordings','Proxies','Backups'): tabs.addTab(text)
    tabs.setCurrentIndex(tab)
    tabs.setStyleSheet('QTabBar::tab {border:none;padding:7px 16px;color:#b7b7bc;} QTabBar::tab:selected {color:white;border-bottom:2px solid white;}')
    strip.addWidget(tabs)
    strip.addStretch()
    label(strip,'Refresh checks links only.','sub').setWordWrap(False)
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    detail.setStyleSheet('padding:6px;')
    layout.addWidget(detail,2)
    visible = []

    def current():
        index = listing.currentRow()
        return visible[index] if 0<=index<len(visible) else None

    def inspect():
        entry = current()
        valid = bool(entry and not entry.error)
        check.setEnabled(valid)
        backups.setEnabled(valid)
        archive.setEnabled(valid and not entry.blocked)
        open_btn.setEnabled(valid and not entry.blocked)
        protect.setEnabled(valid and bool(entry.linked))
        protect.setText('Protect proxies' if valid and entry.released else 'Release proxies…')
        if not entry:
            detail.setPlainText('No matching revisions. Clear filters or use Save project in Production timeline.')
        elif entry.error:
            detail.setPlainText('Cannot read this revision. Try an earlier revision.\n'+entry.error)
        else:
            lines = (entry.media,entry.proxies,entry.backups)[tabs.currentIndex()]
            detail.setPlainText(f'{entry.name}   /   #{entry.id}   ·   {entry.date}\n'+'\n'.join(lines))

    def filter_rows():
        previous = current()
        keep = previous.id if previous else selection
        visible[:] = [r for r in entries if r.matches(search.text(),filters.currentText())]
        listing.blockSignals(True)
        listing.filtered = bool(entries and not visible)
        fill(listing,[r.cells() for r in visible])
        if visible:
            index = next((i for i,r in enumerate(visible) if r.id==keep),0)
            listing.setCurrentCell(index,0)
        listing.blockSignals(False)
        count.setText(f'{len(visible)} shown')
        inspect()

    def refresh():
        entry = current()
        box.accept()
        launch(w,entry.id if entry else None,search.text(),filters.currentText(),tabs.currentIndex())

    def resume():
        if not open_btn.isEnabled(): return
        entry = current()
        data = projects.load(w.directory,entry.id)
        missing = projects.unavailable(data)
        if missing:
            detail.setPlainText('Reconnect originals and refresh.\n'+'\n'.join(missing))
            return
        if not qt_media.installed():
            detail.setPlainText('Use Browse footage to install the media preview tools first.')
            return
        viewer = Production(w,data['items'],snapshot=data,name=entry.name)
        try: viewer.exec()
        finally:
            viewer.shutdown()
            viewer.deleteLater()
            refresh()

    def toggle():
        entry = current()
        data = projects.load(w.directory,entry.id)
        free = media_cache.released(w.directory,entry.id,data)
        if not free and not w.confirm('Release proxy protection?',
                f'{entry.name} #{entry.id} will no longer prevent proxy cleanup. Other revisions keep their protection. '
                'Check external editor projects first. No files will move.'): return
        media_cache.set_released(w.directory,entry.id,not free)
        refresh()

    actions = row(layout)
    check = w.button(actions,'Check and recover…',lambda:qt_recovery_media.start(w,box,current().id))
    protect = w.button(actions,'Release proxies…',toggle)
    backups = w.button(actions,'Backups…',lambda:qt_production_backups.start(w,box,current().id))
    archive = w.button(actions,'Archive revision…',lambda:packages.create(w,box,current().id))
    actions.addStretch()
    open_btn = w.button(actions,'Open revision',resume,'primary')
    tools = row(layout)
    label(tools,'For current disk coverage, open Backups → Verify all.','sub').setWordWrap(False)
    tools.addStretch()
    w.button(tools,'Verify archive…',lambda:packages.open_package(w,box,False))
    w.button(tools,'Restore archive…',lambda:packages.open_package(w,box,True))
    search.textChanged.connect(filter_rows)
    filters.currentIndexChanged.connect(filter_rows)
    listing.currentCellChanged.connect(inspect)
    listing.itemDoubleClicked.connect(lambda:w.safe(resume))
    tabs.currentChanged.connect(inspect)
    try:
        filter_rows()
        box.exec()
    finally: box.deleteLater()
