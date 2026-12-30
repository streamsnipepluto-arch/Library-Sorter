"""Search local rough cuts and reopen or restore an immutable revision."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel,QLineEdit

import berserk_brand as brand
import cut_projects as cuts
from qt_tools import label,row,table,fill


def show(w):
    import qt_rough_cut
    box,body = w.dialog('Berserk Studios   /   Rough cut projects')
    box.setObjectName('cutProjects')
    box.resize(min(1060,w.width()-32),min(720,w.height()-40))
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(10)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(46,46,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(16)
    label(head,'Rough cut projects','title')
    head.addStretch()
    count = label(head,'','eyebrow')
    count.setWordWrap(False)
    search = QLineEdit()
    search.setPlaceholderText('Search project name or ID')
    search.setClearButtonEnabled(True)
    body.addWidget(search)
    projects = table(body,['Project','ID','Latest','Shots','To review','Saved'],
                     'Open Compare angles → Rough cut and save your first project.')
    label(body,'Revision history','brand')
    revisions = table(body,['Revision','Based on','Shots','To review','Saved'],'Choose a project above.')
    label(body,'Open any revision to continue editing. Restore creates a new revision and keeps the entire history. Reconnect the original media before exporting.','guide')
    actions = row(body)
    w.button(actions,'Close',box.reject)
    actions.addStretch()
    rows,visible,versions = [],[],[]
    def open_cut(restore=False):
        i = revisions.currentRow()
        if not 0<=i<len(versions): return
        rev = versions[i]
        state = cuts.load(w.directory,rev)
        if restore:
            if not w.confirm('Restore rough cut?',f'Copy revision {rev.number} of {rev.name} into a new revision? All later edits will remain available.'): return
            rev = cuts.save(w.directory,rev.name,state,rev)
            refresh(rev.project)
        editor = qt_rough_cut.show(w,box,state.bundle,state.data,state.cache,state,rev)
        editor.finished.connect(lambda *_:refresh(rev.project))
    restore = w.button(actions,'Restore as new revision…',lambda:open_cut(True))
    launch = w.button(actions,'Open revision',open_cut,'primary')
    def update():
        i = revisions.currentRow()
        launch.setEnabled(0<=i<len(versions))
        restore.setEnabled(0<i<len(versions))
    def select():
        i = projects.currentRow()
        versions.clear()
        if 0<=i<len(visible): versions.extend(r for r in rows if r.project==visible[i].project)
        fill(revisions,[(f'#{r.number}'+('   ·   Latest' if not j else ''),
                         f'#{r.parent}' if r.parent else 'Original',r.shots,r.pending,r.created)
                        for j,r in enumerate(versions)])
        if versions: revisions.selectRow(0)
        update()
    def filter_rows(project=None):
        query = search.text().strip().casefold()
        latest = {}
        for r in rows: latest.setdefault(r.project,r)
        visible[:] = [r for r in latest.values() if query in (r.name+' '+r.project).casefold()]
        count.setText(f'{len(latest)} PROJECTS    /    {len(rows)} REVISIONS')
        projects.blockSignals(True)
        fill(projects,[(r.name,r.project[:8],f'#{r.number}',r.shots,r.pending,r.created) for r in visible])
        if visible: projects.selectRow(next((i for i,r in enumerate(visible) if r.project==project),0))
        projects.blockSignals(False)
        select()
    def refresh(project=None):
        rows[:] = cuts.history(w.directory)
        filter_rows(project)
    projects.itemSelectionChanged.connect(select)
    revisions.itemSelectionChanged.connect(update)
    search.textChanged.connect(lambda:filter_rows())
    refresh()
    box.open()
