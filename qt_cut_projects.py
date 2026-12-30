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
    w.button(head,"Search dialogue…",lambda:dialogue(w,box))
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


def dialogue(w,parent):
    import cut_speech
    import transcript_library as library
    import qt_rough_cut
    from PySide6.QtWidgets import QDialog,QVBoxLayout
    box = QDialog(parent)
    box.setWindowTitle('Berserk Studios   /   Transcript library')
    box.finished.connect(box.deleteLater)
    box.resize(min(1100,w.width()-32),min(670,w.height()-48))
    body = QVBoxLayout(box)
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(12)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(46,46,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(16)
    label(head,'Transcript library','title')
    head.addStretch()
    count = label(head,'','eyebrow')
    count.setWordWrap(False)
    line = row(body)
    phrase,speaker = QLineEdit(),QLineEdit()
    for field,title in ((phrase,'Find spoken words or an exact phrase'),(speaker,'Speaker')):
        field.setPlaceholderText(title)
        field.setClearButtonEnabled(True)
        field.setAccessibleName(title)
        field.returnPressed.connect(lambda:w.safe(lambda:run(0)))
    line.addWidget(phrase,3)
    line.addWidget(speaker,1)
    search = w.button(line,'Search',lambda:run(0),'primary')
    search.setDefault(True)
    view = table(body,['Dialogue','Speaker','Project','Cut','Time'],
                 'No matching transcripts. Transcribe a rough cut in Preview cut → Transcript.')
    label(body,'Search across saved cuts, including offline projects. Leave both fields blank to browse transcripts. '
               'Select a line to open the original edit at that time.','guide')
    buttons = row(body)
    w.button(buttons,'Close',box.reject)
    buttons.addStretch()
    page = 0
    hits = []
    def run(index):
        nonlocal page
        page = index
        found = library.search(w.directory,phrase.text(),speaker.text(),page*100,101)
        hits[:] = found[:100]
        fill(view,[(text,name or '—',title,f'#{number}',cut_speech.stamp(at))
                   for text,name,title,number,at,*_ in hits])
        if hits: view.selectRow(0)
        count.setText(f'PAGE {page+1}   /   {len(hits)} SHOWN')
        previous.setEnabled(page>0)
        following.setEnabled(len(found)>100)
        launch.setEnabled(bool(hits))

    def jump():
        i = view.currentRow()
        if not 0<=i<len(hits): return
        _,_,_,number,at,project,source,ident = hits[i]
        rev = next((r for r in cuts.history(w.directory) if r.project==project and r.number==number),None)
        record = library.latest(w.directory,project,source)
        if not rev or not record or record.id!=ident:
            run(page)
            raise ValueError('Results changed. Choose a line again.')
        state = cuts.load(w.directory,rev)
        editor = qt_rough_cut.show(w,box,state.bundle,state.data,state.cache,state,rev)
        editor.finished.connect(lambda *_:w.safe(lambda:run(page)))
        preview = editor.preview_cut(offline=True)
        preview.captions.click()
        preview.seek(at)
        preview.transcript.list.setCurrentRow(next(i for i,c in enumerate(record.cues) if c[0]==at))
    previous = w.button(buttons,'Previous',lambda:run(page-1))
    following = w.button(buttons,'Next',lambda:run(page+1))
    launch = w.button(buttons,'Open at time',jump,'primary')
    view.cellDoubleClicked.connect(lambda *_:w.safe(jump))
    run(0)
    box.open()
    return box
