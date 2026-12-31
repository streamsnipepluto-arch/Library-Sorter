"""Search local rough cuts and reopen or restore an immutable revision."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel,QLineEdit

import berserk_brand as brand
import cut_projects as cuts
from qt_tools import label,row,table,fill


def show(w):
    import qt_rough_cut,qt_content_calendar,qt_projects,qt_incoming,qt_ingest
    import transcript_library as library
    import rough_cut
    from dataclasses import replace
    from cut_speech import stamp
    from qt_tools import panel
    from PySide6.QtWidgets import QVBoxLayout
    box,body = w.dialog('Berserk Studios   /   Cinematic production studio')
    box.setObjectName('cutProjects')
    box.resize(min(1160,w.width()-32),min(740,w.height()-40))
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(10)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(50,50,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    title = QVBoxLayout()
    head.addLayout(title)
    label(title,'BERSERK STUDIOS    /    LIBRARY SORTER','eyebrow')
    label(title,'Cinematic production studio','title').setWordWrap(False)
    head.addStretch()
    count = label(head,'','eyebrow')
    count.setWordWrap(False)
    w.button(head,'Close',box.reject)
    tools = row(body)
    def leave(action):
        if w.worker: raise ValueError('Finish the current operation first.')
        box.accept()
        action(w)
    w.button(tools,'Ingest center',lambda:leave(qt_ingest.show))
    w.button(tools,'Incoming shoots…',lambda:leave(qt_incoming.show))
    w.button(tools,'Timelines and backups',lambda:leave(qt_projects.launch))
    tools.addStretch()
    w.button(tools,'Search dialogue…',lambda:dialogue(w,box))
    w.button(tools,'Content calendar…',lambda:qt_content_calendar.show(w,box))
    middle = row(body)
    body.setStretchFactor(middle,1)
    left = QVBoxLayout()
    middle.addLayout(left,6)
    search = QLineEdit()
    search.setPlaceholderText('Find a rough cut by name or ID')
    search.setClearButtonEnabled(True)
    left.addWidget(search)
    projects = table(left,['Rough cut','ID','Latest','Shots'],
                     'Open Incoming shoots → Compare cameras → Align timeline → Compare angles → Rough cut. Save your first revision to start.')
    label(left,'Revision history','brand')
    revisions = table(left,['Revision','Based on','Review','Saved'],'Choose a rough cut.')
    right = panel(middle,7)
    name = label(right,'','brand')
    name.setWordWrap(False)
    stats = label(right,'','sub')
    strip = qt_rough_cut.Strip([])
    right.addWidget(strip)
    position = label(right,'','sub')
    info = label(right,'','guide')
    from PySide6.QtWidgets import QListWidget
    from bisect import bisect_right
    cue_title = label(right,'DIALOGUE    /    DOUBLE-CLICK TO PREVIEW','eyebrow')
    cues = QListWidget()
    cues.setObjectName('studioDialogue')
    cues.setStyleSheet('QListWidget::item {padding:6px;} QListWidget::item:selected {background:#434348;color:white;}')
    right.addWidget(cues,1)
    times = []
    def seek(item):
        at = item.data(Qt.UserRole)
        pick(max(0,bisect_right(strip.starts,strip.parts[0].start+at)-1))
        cues.setCurrentItem(item)
        open_cut('transcript',at)
    cues.itemActivated.connect(lambda item:w.safe(lambda:seek(item)))
    note = label(right,'','brand')
    actions = row(right)
    launch = w.button(actions,'Open revision',lambda:open_cut(),'primary')
    preview = w.button(actions,'Visual timeline',lambda:open_cut('preview'))
    transcript = w.button(actions,'Transcript',lambda:open_cut('transcript'))
    finish = row(right)
    edit = w.button(finish,'Edit by text…',lambda:dialog(False))
    shorts = w.button(finish,'Create shorts…',lambda:dialog(True))
    def sequence():
        import qt_nonlinear
        return qt_nonlinear.show(w,box,current(),note)
    nonlinear = w.button(finish,'Sequence editor',sequence,'primary')
    finish.addStretch()
    footer = row(body)
    restore = w.button(footer,'Restore as new revision…',lambda:open_cut('restore'))
    label(footer,'Restore keeps later revisions. Preview a short for music, effects, grading and MP4 export.','sub')
    rows,visible,versions = [],[],[]

    def current():
        i = revisions.currentRow()
        return versions[i] if 0<=i<len(versions) else None

    def pick(index):
        strip.active = index
        strip.update()
        if times: cues.setCurrentRow(max(0,bisect_right(times,strip.starts[index]-strip.starts[0])-1))
        part = strip.parts[index]
        camera = strip.names[part.clip.track] if part.clip else part.reason
        position.setText(stamp(part.start-strip.parts[0].start)+'    /    '+camera+'    ·    '+part.reason)

    strip.pick = pick
    def read(rev):
        state = cuts.load(w.directory,rev)
        parts = library.assembly(state)
        seq = library.Sequence(state.bundle,parts)
        source = library.key(seq.rows,state.mix)
        return state,parts,seq,source,library.latest(w.directory,rev.project,source)

    def update():
        rev = current()
        for btn in (launch,preview,transcript,nonlinear,edit,shorts,restore): btn.setEnabled(False)
        strip.parts = []
        strip.hide()
        cues.clear()
        times.clear()
        cue_title.setText('DIALOGUE')
        name.setToolTip('')
        position.clear()
        stats.clear()
        info.clear()
        name.setText('Choose a rough cut' if rows else 'Start a production')
        note.setText('Clear the search or select a revision.' if rows else
                     'Use Ingest center to copy media or Incoming shoots to review indexed recordings.')
        if not rev: return
        title = f'{rev.name}    /    Revision {rev.number}'
        name.setToolTip(title)
        name.setText(name.fontMetrics().elidedText(title,Qt.ElideMiddle,400))
        try:
            state,parts,seq,source,record = read(rev)
        except Exception as ex:
            note.setText('Cannot open this revision. '+str(ex))
            return
        strip.names = state.data.names
        strip.parts = parts
        strip.starts = [p.start for p in parts]
        strip.cuts = rough_cut.shots(parts)
        strip.show()
        if record and record.cues:
            cue_title.setText('DIALOGUE    /    DOUBLE-CLICK TO PREVIEW')
            for start,_,text in record.cues:
                times.append(start)
                cues.addItem(stamp(start)+'     '+text)
                item = cues.item(cues.count()-1)
                item.setData(Qt.UserRole,start)
                item.setToolTip(text)
        pick(state.selected)
        stats.setText(f'{stamp(seq.duration)}    /    {rev.shots} shots    /    {state.fps} fps    /    {rev.pending} to review')
        ready = bool(record and record.cues)
        audio = 'Master mix' if state.mix else 'Camera audio'
        lines = f'{len(record.cues)} lines' if ready else 'No dialogue'
        gaps = sum(p.end-p.start for p in parts if not p.clip)
        info.setText(f'{audio}    ·    {lines}    ·    {stamp(gaps)} without picture'+
                     (f'    ·    {record.missing} missing audio' if record and record.missing else ''))
        note.setText('Review undecided shots in Open revision.' if rev.pending else
                     'Check picture and audio gaps before export.' if gaps or (record and record.missing) else
                     'Edit dialogue or create short drafts.' if ready else
                     'Open Transcript to transcribe this cut and enable shorts.')
        for btn in (launch,preview,transcript,nonlinear): btn.setEnabled(True)
        for btn in (edit,shorts): btn.setEnabled(ready)
        restore.setEnabled(revisions.currentRow()>0)

    def dialog(create):
        import qt_dialogue_edit
        rev = current()
        if not rev: return
        _,_,_,source,record = read(rev)
        if not record or not record.cues:
            update()
            return
        qt_dialogue_edit.saved_editor(w,box,rev,source,record,create)

    def open_cut(mode='edit',at=None):
        rev = current()
        if not rev: return
        state = cuts.load(w.directory,rev)
        if mode=='restore':
            if not w.confirm('Restore rough cut?',f'Copy revision {rev.number} of {rev.name} into a new revision? All later edits will remain available.'): return
            rev = cuts.save(w.directory,rev.name,state,rev)
            refresh(rev.project)
        else:
            state = replace(state,selected=strip.active)
        editor = qt_rough_cut.show(w,box,state.bundle,state.data,state.cache,state,rev)
        latest = versions[0].number
        def back(*_):
            refresh(rev.project,rev.number,latest)
        editor.finished.connect(back)
        if mode in ('preview','transcript'):
            player = editor.preview_cut()
            if player and mode=='transcript':
                player.captions.click()
                if at is not None: player.seek(at)

    def select(number=None,latest=None):
        i = projects.currentRow()
        versions.clear()
        if 0<=i<len(visible): versions.extend(r for r in rows if r.project==visible[i].project)
        revisions.blockSignals(True)
        fill(revisions,[(f'#{r.number}'+('   ·   Latest' if not j else ''),
                         f'#{r.parent}' if r.parent else 'Original',r.pending,r.created)
                        for j,r in enumerate(versions)])
        if versions:
            index = next((i for i,r in enumerate(versions) if r.number==number),0)
            revisions.selectRow(index if latest==versions[0].number else 0)
        revisions.blockSignals(False)
        update()

    def filter_rows(project=None,number=None,previous=None):
        query = search.text().strip().casefold()
        latest = {}
        for r in rows: latest.setdefault(r.project,r)
        visible[:] = [r for r in latest.values() if query in (r.name+' '+r.project).casefold()]
        count.setText(f'{len(visible)} CUTS    /    {len(rows)} TOTAL REVISIONS')
        projects.blockSignals(True)
        projects.filtered = bool(rows and not visible)
        fill(projects,[(r.name,r.project[:8],f'#{r.number}',r.shots) for r in visible])
        if visible: projects.selectRow(next((i for i,r in enumerate(visible) if r.project==project),0))
        projects.blockSignals(False)
        select(number,previous)

    def refresh(*args):
        rows[:] = cuts.history(w.directory)
        filter_rows(*args)
    projects.itemSelectionChanged.connect(select)
    revisions.itemSelectionChanged.connect(update)
    search.textChanged.connect(lambda:filter_rows())
    refresh()
    box.open()
    return box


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
