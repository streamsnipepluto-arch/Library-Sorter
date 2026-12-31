"""Confirm one interval correction or restore one unchanged schedule."""
from datetime import datetime
from pathlib import PureWindowsPath
import json

from PySide6.QtWidgets import QDialog, QPlainTextEdit, QVBoxLayout
from duplicates import size_text
from qt_tools import fill, label, panel, row, table
import recovery_execution as engine


def stamp(seconds):
    return datetime.fromtimestamp(seconds).strftime('%Y-%m-%d %H:%M:%S')


def launch(w,parent,plan=None):
    directory = w.directory
    parent.accept()
    w.job('Read recovery receipts',lambda p,c:engine.history(directory),lambda items:show(w,items,plan))


def describe(action):
    return f'{action.kind} · {action.interval(action.current)} → {action.interval(action.target)}'


def show(w,items,plan=None):
    import qt_recovery_effectiveness as analytics
    box = QDialog(w)
    box.setWindowTitle('Recovery schedule changes')
    box.resize(min(w.width(),1220),min(w.height(),790))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   RECOVERY   /   05.48','eyebrow')
    header = row(layout)
    label(header,'Schedule corrections' if plan else 'Schedule receipts','title')
    header.addStretch()
    w.button(header,'Effectiveness',lambda:analytics.launch(w,box))
    w.button(header,'Receipts',lambda:launch(w,box))
    actions = engine.actions(plan) if plan else ()
    if plan:
        label(layout,f'{plan.source}   /   {plan.policy.name}   /   Approved plan')
        label(layout,'Choose one change. Review the updated plan before applying another correction.')
    else:
        label(layout,'Rollback is available only while the schedule matches its recorded state. A run or edit can invalidate it.')
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'INTERVAL CHANGES' if plan else 'RECENT CHANGES','eyebrow')
    if plan:
        view = table(left,['Schedule','Current','Proposed'],'No eligible interval changes.')
        fill(view,[(a.kind,a.interval(a.current),a.interval(a.target)) for a in actions])
    else:
        view = table(left,['Project','Schedule','Operation','Rollback'],'No schedule changes recorded.')
        fill(view,[(PureWindowsPath(r.source).name,r.kind,'Rollback' if r.undo_of else 'Applied',
                    'Available' if ok else 'Closed') for r,ok in items])
    label(right,'REVIEW DETAILS','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail,1)
    footer = row(layout)
    label(footer,'Only the interval and next due time change. Existing scheduled jobs may run when due.')
    footer.addStretch()

    def select():
        i = view.currentRow()
        submit.setEnabled(i>=0 and (bool(plan) or items[i][1]))
        if i<0:
            detail.clear()
        elif plan:
            a = actions[i]
            detail.setPlainText(f'{describe(a)}\n\nVault\n{a.vault}\n\nCurrent due · {stamp(a.due)}\n'
                f'The next run may move earlier.\n\nEstimated · {size_text(a.needed)}\nFree · {size_text(a.free)}'
                +'\n\n'+'\n'.join(a.reasons))
        else:
            r,ok = items[i]
            before,after = json.loads(r.before),json.loads(r.after)
            detail.setPlainText(f'{r.source}\n{r.policy}\n\n{r.kind} · {r.change}\n{r.vault}\n\n'
                f'Previous due · {stamp(before["due"])}\nSaved due · {stamp(after["due"])}\n\n'
                f'Verified · {stamp(r.stamp/1e9)}\nReceipt · {r.token}\n'
                +(f'Undid · {r.undo_of}' if r.undo_of else
                  'Rollback restores the previous interval and deadline.' if ok else 'Schedule changed or removed.'))

    def apply():
        i = view.currentRow()
        if i<0:
            return
        directory = w.directory
        if plan:
            action = actions[i]
            question = f'{plan.source}\n{action.vault}\n{describe(action)}\n\nThis can bring the next scheduled job forward.'
            def work(p,c):
                return engine.execute(directory,plan,action,p,c,confirmed=True)
        else:
            receipt,ok = items[i]
            if not ok:
                return
            question = (f'{receipt.source}\n{receipt.vault}\nUndo {receipt.kind} · {receipt.change}\n\n'
                        f'Restore due time {stamp(json.loads(receipt.before)["due"])}. This can weaken protection or make a job due immediately.')
            def work(p,c):
                return engine.rollback(directory,receipt,c,confirmed=True)
        if not w.confirm(submit.text()+'?',question):
            return
        box.accept()
        def done(r):
            w.report('Schedule verified',f'{r.source}\n{r.kind} · {r.change}\nReceipt · {r.token}\n\nRecheck Compliance for outstanding findings.')
        w.job('Update recovery schedule',work,done,True)

    submit = w.button(footer,'Apply change' if plan else 'Roll back',apply,'primary')
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(select)
    if view.rowCount():
        view.selectRow(0)
    select()
    box.exec()
