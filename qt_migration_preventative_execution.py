"""Separate consent for a disposable repair and publication to a fresh ZIP."""
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QInputDialog, QPlainTextEdit, QVBoxLayout

import migration_preventative_execution as engine
import migration_preventative_history as history
import qt_migration_preventative_history as dashboard
from qt_project_backup import close_reviews, destination
from qt_tools import fill, label, panel, row, table


def choose(w,box,source,step):
    def pick(item):
        if step.rule=='pins':
            choice,ok = QInputDialog.getItem(w,'Resolve conflicting pins','Which existing pin should remain?',
                                            list(engine.choices(item)),0,False)
            if not ok:
                return
        else:
            choice,_ = QFileDialog.getOpenFileName(w,'Trusted replacement lockfile up to 128 KiB','','package-lock.json')
            if not choice:
                return
        show(w,engine.prepare(item,choice))
    close_reviews(w,box)
    w.job('Check preventative inputs',lambda p,c:engine.inspect(source,step,p,c),pick,True)


def show(w,trial,result=None):
    box = QDialog(w)
    box.setWindowTitle('Preventative repair')
    box.resize(min(w.width(),1160),min(w.height(),700))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.38','eyebrow')
    label(layout,'Review declaration change' if not result else
          'Verified ZIP saved' if result.saved else 'Conflict cleared' if result.improved else 'Needs review','title')
    label(layout,'Original ZIP   '+trial.item.digest[:16]+'   /   Static checks only. No packages installed or code run.')
    if result:
        cards = row(layout)
        for title,value in [('BEFORE',trial.item.before),('AFTER',result.after),
                            ('CLEARED',result.removed),('NEW',result.added)]:
            card = panel(cards)
            label(card,title,'eyebrow')
            label(card,str(len(value)),'metric')
        columns = row(layout)
        left,right = panel(columns,6),panel(columns,5)
        label(left,'ZIP FINDINGS','eyebrow')
        view = table(left,['Change','Scope','Finding'])
        fill(view,[('Cleared',f.scope,f.title) for f in result.removed]+
             [('New' if f in result.added else 'Remains',f.scope,f.title) for f in result.after])
    else:
        right = panel(layout)
    label(right,'REVIEWED CHANGE','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    text = trial.item.name+'\n\n'+trial.change.diff
    if result:
        text += '\n\n'+('Saved to '+str(result.saved) if result.saved else 'The temporary copy was discarded.')
        text += '\n\nROLLBACK\nReopen the unchanged original ZIP to return to the earlier version.'
    else:
        text += '\n\nProposed SHA-256\n'+trial.change.digest
    detail.setPlainText(text)
    right.addWidget(detail)
    label(layout,'Check the destination again and run a separate trusted build before switching projects.')
    record = QCheckBox('Record ZIP paths, declaration name, hashes, timestamps and counts in local history')
    record.setChecked(bool(result and result.receipt))
    if not result or (result.improved and not result.saved):
        layout.addWidget(record)
    actions = row(layout)

    def run():
        if not w.confirm('Test the reviewed change?','Rebuild and check a temporary ZIP. The original stays unchanged.'):
            return
        directory = w.directory if record.isChecked() else None
        box.accept()
        w.job('Recheck preventative change',lambda p,c:history.run(directory,trial,p,c,approved=True),
              lambda outcome:show(w,trial,outcome),True)

    def save():
        folder = destination(box,'Private destination for a new migration ZIP')
        if not folder or not w.confirm('Keep a new unencrypted ZIP?',
                'Repeat the checks and save a separate copy in '+folder+'? Keep the original for rollback.'):
            return
        directory = w.directory if record.isChecked() else None
        box.accept()
        w.job('Verify and save a new ZIP',lambda p,c:history.run(directory,trial,p,c,approved=True,parent=folder,passed=result),
              lambda outcome:show(w,trial,outcome),True)

    if result is None:
        w.button(actions,'Run disposable trial',run,'primary')
    elif result.improved and not result.saved:
        w.button(actions,'Save verified ZIP',save,'primary')
    if result and result.receipt:
        w.button(actions,'View receipt',lambda:dashboard.launch(w,box,result.receipt))
    actions.addStretch()
    w.button(actions,'Close',box.reject)
    box.exec()
