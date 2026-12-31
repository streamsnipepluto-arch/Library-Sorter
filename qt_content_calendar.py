"""Week-at-a-time local publishing preparation for delivered shorts."""
import json
from pathlib import Path
from PySide6.QtCore import QDate,QTime,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox,QDateEdit,QFileDialog,QLineEdit,QPlainTextEdit,QTimeEdit)
from qt_speakers import dialog
from qt_tools import fill,label,row,table
import content_calendar as calendar


def show(w,parent=None,receipt=None):
    box,body,head = dialog(parent or w,'Content calendar')
    box.resize(min(w.width()-40,1110),min(w.height()-40,780))
    def templates():
        import qt_brand_kit,brand_kit
        return qt_brand_kit.show(w,box,title.text(),lambda:note.setText('Active template · '+brand_kit.active(w.directory).name))
    w.button(head,'Brand kit…',templates)
    summary = label(head,'','eyebrow')
    summary.setWordWrap(False)
    label(body,'Plan two shorts per day in local time. Export prepares files for manual publishing. Nothing is posted.','guide')
    controls = row(body)
    start = QDateEdit(QDate.currentDate())
    start.setCalendarPopup(True)
    start.setDisplayFormat('dd MMM yyyy')
    w.button(controls,'← Week',lambda:start.setDate(start.date().addDays(-7)))
    controls.addWidget(start)
    w.button(controls,'Week →',lambda:start.setDate(start.date().addDays(7)))
    controls.addStretch()
    label(controls,'Daily slots')
    def clock(value):
        field = QTimeEdit(QTime.fromString(value,'HH:mm'))
        field.setDisplayFormat('HH:mm')
        controls.addWidget(field)
        return field
    times = [clock(t) for t in calendar.SLOTS]
    def add():
        path = receipt
        if not path:
            path = QFileDialog.getOpenFileName(box,'Select batch receipt','','Deliveries.csv (Deliveries.csv)')[0]
        if not path: return
        count = calendar.schedule(w.directory,Path(path),start.date().toPython(),
                                  [t.time().toString('HH:mm') for t in times])
        refresh()
        note.setText(f'Added {count} drafts starting on the selected date. Existing entries kept. Later dates may be on the next page.')
    w.button(controls,'Add this batch' if receipt else 'Import batch…',add,'primary')
    view = table(body,['Short','Local date','Time','Platforms','Status','Checks'])
    detail = label(body,'','guide')
    line = row(body)
    title = QLineEdit()
    title.setPlaceholderText('Post title')
    line.addWidget(title,1)
    day = QDateEdit()
    day.setCalendarPopup(True)
    day.setDisplayFormat('dd MMM yyyy')
    line.addWidget(day)
    time = QTimeEdit()
    time.setDisplayFormat('HH:mm')
    line.addWidget(time)
    state = QComboBox()
    state.addItems(calendar.STATES)
    line.addWidget(state)
    description = QPlainTextEdit()
    description.setPlaceholderText('Description, links and hashtags for this short')
    description.setMaximumHeight(82)
    body.addWidget(description)
    note = label(body,'Select a short to review its files, then save any changes before switching rows.','sub')
    actions = row(body)
    posts = []
    def current(): return posts[view.currentRow()]
    def select():
        active = 0<=view.currentRow()<len(posts)
        for widget in (title,description,day,time,state,save,remove,folder,generate,covers): widget.setEnabled(active)
        if not active:
            title.clear()
            description.clear()
            detail.setText('No posts in these seven days. Import a batch or choose a different date.')
            return
        note.setText('Save changes before switching rows. Only saved Ready posts appear in the export.')
        p = current()
        title.setText(p['title'])
        description.setPlainText(p['description'])
        day.setDate(QDate.fromString(p['slot'][:10],'yyyy-MM-dd'))
        time.setTime(QTime.fromString(p['slot'][11:],'HH:mm'))
        state.setCurrentText(p['state'])
        details = [' / '.join(a['targets'])+' · '+next(iter(a['files']))+(' · Cover attached' if a.get('cover') else '') for a in json.loads(p['assets'])]
        detail.setText(calendar.check(p) or '     |     '.join(details))
    def refresh(*_,focus=None):
        posts[:] = calendar.week(w.directory,start.date().toPython())
        records = []
        for p in posts:
            assets = json.loads(p['assets'])
            warnings = sorted({note for a in assets for note in a['notes']})
            records.append((p['title'],p['slot'][:10],p['slot'][11:],sum(len(a['targets']) for a in assets),
                            p['state'],'Missing or changed' if calendar.check(p) else ' / '.join(warnings) or '—'))
        view.blockSignals(True)
        try:
            fill(view,records)
            if posts: view.selectRow(next((i for i,p in enumerate(posts) if p['id']==focus),0))
        finally: view.blockSignals(False)
        ready = sum(p['state']=='Ready' for p in posts)
        summary.setText(f'{len(posts)} PLANNED   /   {ready} READY')
        export.setEnabled(bool(ready))
        select()
    def update():
        p = current()
        slot = day.date().toString('yyyy-MM-dd')+' '+time.time().toString('HH:mm')
        calendar.change(w.directory,p,slot,title.text(),description.toPlainText(),state.currentText())
        refresh(focus=p['id'])
        note.setText('Saved for '+slot+'. Only Ready entries in the displayed week are exported.')
    def drop():
        if w.confirm('Remove from calendar?','Remove this entry from the plan? Exported files will stay in place.'):
            calendar.remove(w.directory,current())
            refresh()
    def prepare():
        p = current()
        slot = day.date().toString('yyyy-MM-dd')+' '+time.time().toString('HH:mm')
        if (slot,title.text(),description.toPlainText(),state.currentText())!=tuple(p[k] for k in ('slot','title','description','state')):
            raise ValueError('Save your changes before exporting.')
        path = QFileDialog.getExistingDirectory(box,'Choose a folder for the publishing plan')
        if not path: return
        root = calendar.prepare(w.directory,start.date().toPython(),Path(path))
        note.setText('Saved Publishing.csv and Publishing.ics in '+str(root))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(root)))
    w.button(actions,'Close',box.reject)
    remove = w.button(actions,'Remove entry',drop)
    folder = w.button(actions,'Open batch folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(current()['batch'])))
    actions.addStretch()
    def copy():
        import qt_post_copy
        if current()['state']=='Published' or state.currentText()=='Published':
            raise ValueError('Return the entry to Draft and save before preparing new copy.')
        def apply(new_title,new_body):
            title.setText(new_title)
            description.setPlainText(new_body)
            state.setCurrentText('Draft')
            note.setText('Post copy applied. Review and save before switching rows. Mark Ready when approved.')
        return qt_post_copy.show(w,box,current(),title.text() or current()['title'],description.toPlainText(),apply)
    def choose_cover():
        import qt_covers
        p = current()
        slot = day.date().toString('yyyy-MM-dd')+' '+time.time().toString('HH:mm')
        if (slot,title.text(),description.toPlainText(),state.currentText())!=tuple(p[k] for k in ('slot','title','description','state')):
            raise ValueError('Save your changes before choosing a cover.')
        if p['state']=='Published': raise ValueError('Return the post to Draft and save first.')
        def changed(message):
            refresh(focus=p['id'])
            note.setText(message)
        return qt_covers.show(w,box,p,changed)
    covers = w.button(actions,'Cover frames…',choose_cover)
    generate = w.button(actions,'Generate copy…',copy)
    save = w.button(actions,'Save changes',update)
    export = w.button(actions,'Export ready week…',prepare,'primary')
    view.itemSelectionChanged.connect(select)
    start.dateChanged.connect(refresh)
    refresh()
    box.open()
    return box
