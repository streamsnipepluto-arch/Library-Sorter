"""Idle dispatch and review UI for local recovery policy observations."""
from datetime import datetime
from pathlib import PureWindowsPath
import time

from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import recovery_drift as engine


def dispatch(w):
    directory = w.directory
    now = time.monotonic()
    if now<getattr(w,'next_drift',0) or not (directory/engine.FLAG).is_file():
        return False
    w.next_drift = now+engine.HOUR
    def done(result):
        message = summary(result)
        w.status.setText(message)
        w.activity.append(message)
    w.job(engine.TASK,lambda p,c:engine.check(directory,p,c),done,True,background=True)
    return True


def summary(result):
    if result.warnings:
        return 'Policy coverage incomplete · prior findings preserved'
    return f'Recovery policies · {len(result.active)} open · {result.new} new · {result.assigned} assigned'


def launch(w,parent,extra=()):
    directory = w.directory
    parent.accept()
    w.job(engine.TASK,lambda p,c:engine.check(directory,p,c),lambda result:show(w,result,extra),True)


def stamp(seconds):
    return datetime.fromtimestamp(seconds).strftime('%Y-%m-%d %H:%M') if seconds else 'No complete check'


def duration(f):
    minutes = (f.last-f.first)//60
    if minutes>=1440:
        return f'{minutes//1440}d {minutes%1440//60}h'
    return f'{minutes//60}h {minutes%60}m' if minutes>=60 else f'{minutes}m'


def show(w,result,extra=()):
    import qt_recovery_policies as policies
    box = QDialog(w)
    box.setWindowTitle('Recovery policy compliance')
    box.resize(min(w.width(),1280),min(w.height(),820))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   RECOVERY   /   05.46','eyebrow')
    header = row(layout)
    label(header,'Policy compliance','title')
    header.addStretch()
    import qt_recovery_remediation as remediation
    import qt_recovery_execution as execution
    w.button(header,'Receipts',lambda:execution.launch(w,box))
    w.button(header,'Repair plans',lambda:remediation.launch(w,box,extra))
    w.button(header,'Manage policies',lambda:policies.launch(w,box,extra))
    w.button(header,'Check now',lambda:launch(w,box,extra),'primary')
    if result.warnings:
        label(layout,summary(result)+'\n'+'\n'.join(result.warnings))
    cards = row(layout)
    affected = len({f.source for f in result.active})
    for title,value in [('ASSIGNED PROJECTS','—' if result.warnings else result.assigned),('PROJECTS WITH GAPS',affected),
                        ('OPEN FINDINGS',len(result.active)),('CRITICAL',sum(f.priority=='Critical' for f in result.active)),
                        ('NEW THIS CHECK','—' if result.warnings else result.new)]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    label(layout,'Last complete check · '+stamp(result.observed)+'     /     Durations span first to last observation. Coverage is based on local records.')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Filter by project, policy or finding')
    search_shortcut(search)
    bar.addWidget(search,1)
    scope = combo(bar,['Open findings','Critical','High','Review','History'])
    columns = row(layout)
    left,right = panel(columns,7),panel(columns,4)
    label(left,'FINDINGS','eyebrow')
    view = table(left,['Project','Finding','Priority','Observed'],'No findings for this selection.')
    label(right,'REVIEW DETAILS','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail,1)
    items = []
    def select():
        index = view.currentRow()
        if not 0<=index<len(items):
            detail.clear()
            return
        f = items[index]
        action = ('Next step\n'+f.action if f.ended is None else
                  f'{f.outcome} · {stamp(f.ended)}\nThis record is historical.')
        detail.setPlainText(f'{f.source}\n{f.policy}\n\n{f.detail}\n\n{action}\n\n'
                            f'First seen   {stamp(f.first)}\nLast seen   {stamp(f.last)}\nObservations   {f.checks}')
    def refresh():
        history = scope.currentText()=='History'
        term = search.text().casefold().strip()
        items[:] = [f for f in (result.history if history else result.active)
                    if (history or not scope.currentIndex() or f.priority==scope.currentText())
                    and term in ' '.join((f.source,f.policy,f.detail,f.outcome)).casefold()]
        view.horizontalHeaderItem(2).setText('Outcome' if history else 'Priority')
        fill(view,[(PureWindowsPath(f.source).name,f.code,f.outcome if history else f.priority,duration(f)) for f in items])
        if items:
            view.selectRow(0)
        select()
    footer = row(layout)
    status = label(footer,'')
    status.setWordWrap(False)
    footer.addStretch()
    def enabled():
        return (w.directory/engine.FLAG).is_file()
    def sync():
        status.setText('Hourly checks while idle · '+('On' if enabled() else 'Off'))
        toggle.setText('Pause monitoring' if enabled() else 'Enable monitoring')
    def switch():
        setting = not enabled()
        if w.confirm(toggle.text()+'?','Hourly checks use local records while Library Sorter is open and idle. Existing history is kept.'):
            engine.monitor(w.directory,setting)
            w.next_drift = time.monotonic()+engine.HOUR
            sync()
    toggle = w.button(footer,'',switch)
    w.button(footer,'Close',box.reject)
    sync()
    view.itemSelectionChanged.connect(select)
    scope.currentIndexChanged.connect(refresh)
    search.textChanged.connect(refresh)
    refresh()
    box.exec()
