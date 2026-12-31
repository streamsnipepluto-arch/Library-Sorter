"""Manage approved recovery trials and show their local receipts."""
from pathlib import PureWindowsPath
import sqlite3
import time

from PySide6.QtWidgets import QDialog, QInputDialog, QPlainTextEdit, QVBoxLayout

import recovery_drills as engine
from qt_project_backup import destination
from qt_project_schedule import stamp
from qt_tools import fill, label, panel, row, table


def dispatch(w):
    try:
        rule = next((r for r in engine.rules(w.directory) if not r['paused'] and r['due']<=time.time()),None)
    except (sqlite3.Error,OSError):
        w.status.setText('Recovery drills unavailable')
        return False
    if not rule:
        return False
    directory = w.directory
    def done(result):
        w.status.setText('Recovery drill · '+result)
        w.activity.append('Recovery drill · '+result)
    w.job(engine.TASK,lambda p,c:engine.run(directory,rule,p,c),done,True,background=True)
    return True


def enroll(w,parent,review,project):
    scratch = destination(parent,'Choose an empty private folder for temporary restores')
    if not scratch:
        return
    choices = list(engine.INTERVALS.values())
    choice,ok = QInputDialog.getItem(parent,'Schedule recovery drill','Repeat after each run',choices,1,False)
    if not ok:
        return
    days = tuple(engine.INTERVALS)[choices.index(choice)]
    if not w.confirm('Enable automatic recovery drills?',
            f'{project.source}\nVault · {review.vault}\nScratch · {scratch}\n{choice}, starting when free.\n\n'
            'Each drill verifies the vault and temporarily restores the newest verified snapshot of this '
            'project, including future files and possible secrets, without added encryption. '
            'Use private storage. A crash can leave files behind. No project code runs. '
            'Paths and outcomes are recorded locally.'):
        return
    engine.enroll(w.directory,review,project.source,scratch,days)
    parent.accept()
    show(w)


def show(w,focus=None):
    box = QDialog(w)
    box.setWindowTitle('Recovery drills')
    box.resize(min(w.width(),1210),min(w.height(),790))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.42','eyebrow')
    heading = row(layout)
    label(heading,'Recovery drills','title')
    heading.addStretch()
    def choose():
        import qt_project_recovery_assessment as assessment
        assessment.launch(w,box)
    import qt_recovery_analytics as analytics
    w.button(heading,'Analytics',lambda:analytics.launch(w,box))
    w.button(heading,'Assess vault',choose)
    cards = row(layout)
    counts = []
    for title in ('PROJECTS','QUEUED','PAUSED','DECLINED'):
        card = panel(cards)
        label(card,title,'eyebrow')
        counts.append(label(card,'0','metric'))
    label(layout,'To enroll, choose Assess vault, select a project and click Schedule drill. Close dialogs to let queued work start.')
    view = table(layout,['Project','Interval','Next run · local','Last result','Evidence','Trend'],
                 'No drills enrolled. Choose Assess vault to get started.')
    label(layout,'SELECTED PROJECT   /   DRILL HISTORY','eyebrow')
    details = QPlainTextEdit()
    details.setReadOnly(True)
    layout.addWidget(details,1)
    label(layout,'75 possible points. Scheduled drills skip the 25-point live comparison. Package access and builds remain untested.')
    footer = row(layout)
    rules = []

    def current():
        i = view.currentRow()
        return rules[i] if 0<=i<len(rules) else None

    def select():
        rule = current()
        toggle.setEnabled(bool(rule))
        toggle.setText('Resume' if rule and rule['paused'] else 'Pause')
        remove.setEnabled(bool(rule))
        queue.setEnabled(bool(rule and not rule['paused']))
        if not rule:
            details.clear()
            return
        lines = [rule['source'],'Vault   '+rule['vault'],'Scratch   '+rule['scratch']]
        if rule['paused']:
            lines.append('Paused. Inspect scratch storage for leftover private files before resuming.')
        for receipt in engine.history(w.directory,rule):
            score = receipt['score']
            elapsed = receipt['elapsed']
            lines.extend(['',stamp(receipt['started'])+'    '+receipt['status']+
                          (f'    {elapsed:.2f} s' if elapsed is not None else '')+
                          (f'    {score}/75' if score is not None else '')+
                          ('    Readiness declined' if receipt['regressed'] else '')])
            if score is not None:
                lines.append(receipt['coverage']+'   ·   '+receipt['finding'])
            if receipt['snapshot']:
                lines.append(receipt['snapshot'])
        details.setPlainText('\n'.join(lines))

    def refresh():
        nonlocal focus
        old = current()
        selected = old['id'] if old else focus
        focus = None
        rules[:] = engine.rules(w.directory)
        now = time.time()
        for metric,value in zip(counts,(len(rules),sum(not r['paused'] and r['due']<=now for r in rules),
                                       sum(r['paused'] for r in rules),sum(bool(r['regressed']) for r in rules))):
            metric.setText(str(value))
        fill(view,[(PureWindowsPath(r['source']).name,engine.INTERVALS[r['days']],
                    'Paused' if r['paused'] else 'Queued' if r['due']<=now else stamp(r['due']),
                    r['status'] or 'Awaiting first run',str(r['score'])+'/75' if r['score'] is not None else '—',
                    'Declined' if r['regressed'] else '—') for r in rules])
        if rules:
            view.selectRow(next((i for i,r in enumerate(rules) if r['id']==selected),0))
        select()

    def change(action):
        rule = current()
        if action=='Remove' and not w.confirm('Remove drill and local history?',rule['source']+'\nNo backups will be removed.'):
            return
        if action=='Resume' and not w.confirm('Queue another automatic drill?',rule['scratch']+'\nConfirm this folder is private and empty.'):
            return
        engine.change(w.directory,rule,action)
        refresh()

    queue = w.button(footer,'Queue now',lambda:change('Queue now'),'primary')
    toggle = w.button(footer,'Pause',lambda:change(toggle.text()))
    remove = w.button(footer,'Remove',lambda:change('Remove'))
    footer.addStretch()
    w.button(footer,'Close',box.accept)
    view.itemSelectionChanged.connect(select)
    refresh()
    box.exec()
