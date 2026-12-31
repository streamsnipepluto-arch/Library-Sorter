"""Review individual recovery timing changes before applying them."""
from pathlib import PureWindowsPath

from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

import adaptive_recovery as engine
from duplicates import size_text
from qt_project_schedule import stamp
from qt_tools import combo, fill, label, panel, row, search_shortcut, table


def launch(w,parent):
    parent.accept()
    directory = w.directory
    w.job('Review recovery schedules',lambda p,c:engine.scan(directory,p,c),lambda rows:show(w,rows),True)


def summary(item):
    return f'{item.kind}   ·   {item.interval(item.current)} → {item.interval(item.target)}'


def details(item):
    lines = [summary(item),'',item.source,item.vault,'','RECOMMENDATION',*item.reasons]
    if item.needed is not None:
        where = 'Scratch' if item.kind=='Drill' else 'Vault'
        lines.extend(['','STORAGE ESTIMATE',f'{where} free   {size_text(item.free)}',
                      f'Largest snapshot plus reserve   {size_text(item.needed)}'])
    if item.state!='Paused':
        lines.extend(['','Current due time   '+stamp(item.due)])
    if item.actionable:
        lines.append('Changing the interval never postpones the next due run. Idle preferences stay unchanged.')
    return '\n'.join(lines)


def show(w,rows):
    box = QDialog(w)
    box.setWindowTitle('Adaptive recovery scheduling')
    box.resize(min(w.width(),1250),min(w.height(),780))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.44','eyebrow')
    heading = row(layout)
    label(heading,'Adaptive scheduling','title')
    heading.addStretch()
    w.button(heading,'Refresh',lambda:launch(w,box))
    cards = row(layout)
    for title,value in [('SCHEDULES',len(rows)),('INCREASE',sum(r.state=='Increase' for r in rows)),
                        ('REDUCE',sum(r.state=='Reduce' for r in rows)),('ON HOLD',sum(r.state=='Hold' for r in rows))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    label(layout,'Review one schedule at a time. Storage checks cover snapshot indexes and object sizes. Use a drill to verify contents.')
    filters = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search projects, vaults or reasons')
    search_shortcut(search)
    filters.addWidget(search,1)
    scope = combo(filters,['All schedules','Increase','Reduce','Hold','Keep','Paused'])
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'FREQUENCY CHANGES','eyebrow')
    view = table(left,['Project','Type','Current','Proposed','Frequency'],'No matching schedules. Enroll a backup or recovery drill first.')
    label(right,'SELECTED SCHEDULE','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    visible = []

    def current():
        i = view.currentRow()
        return visible[i] if 0<=i<len(visible) else None

    def select():
        item = current()
        detail.setPlainText(details(item) if item else '')
        apply.setEnabled(bool(item and item.actionable))

    def refresh():
        term = search.text().strip().casefold()
        visible[:] = [r for r in rows if (not scope.currentIndex() or r.state==scope.currentText())
                      and term in ' '.join((r.source,r.vault,r.kind,*r.reasons)).casefold()]
        fill(view,[(PureWindowsPath(r.source).name,r.kind,r.interval(r.current),
                    r.interval(r.target) if r.actionable else '—',r.state) for r in visible])
        if visible:
            view.selectRow(0)
        select()

    def approve():
        item = current()
        if not item or not item.actionable:
            return
        if not w.confirm('Change this schedule?',details(item)):
            return
        box.accept()
        directory = w.directory
        def done(result):
            w.status.setText('Updated '+summary(result))
            w.activity.append('Updated '+summary(result))
            w.job('Refresh recovery schedules',lambda p,c:engine.scan(directory,p,c),lambda fresh:show(w,fresh),True)
        w.job('Recheck and update schedule',lambda p,c:engine.apply(directory,item,p,c,approved=True),done,True)

    footer = row(layout)
    apply = w.button(footer,'Review change',approve,'primary')
    footer.addStretch()
    label(footer,'Each change requires confirmation. Paused schedules stay paused.')
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(select)
    scope.currentIndexChanged.connect(refresh)
    search.textChanged.connect(refresh)
    refresh()
    box.exec()
