"""Vault-scoped recovery evidence. Live reads and restore drills are opt-in."""
from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

import project_recovery_assessment as engine
from qt_project_backup import destination
from qt_tools import fill, label, panel, row, search_shortcut, table


def launch(w,parent,review=None,focus=None,vault=None):
    if not review and not vault:
        chosen = destination(parent,'Select a backup vault or its parent to verify')
        if not chosen:
            return
        vault = Path(chosen)
        if vault.name!=engine.backup.VAULT:
            vault /= engine.backup.VAULT
    parent.accept()
    def work(progress,cancel):
        checked = review or engine.recovery.assess(w.directory,vault,progress,cancel)
        return engine.evaluate(checked,progress,cancel)
    w.job('Assess recovery evidence',work,lambda report:show(w,report,focus),True)


def show(w,report,focus=None):
    import qt_recovery_readiness as trials
    import qt_recovery_drills as drills
    review = report.review
    box = QDialog(w)
    box.setWindowTitle('Recovery assessment')
    box.resize(min(w.width(),1240),min(w.height(),810))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.41','eyebrow')
    heading = row(layout)
    label(heading,'Recovery assessment','title')
    heading.addStretch()
    w.button(heading,'Choose vault',lambda:launch(w,box))
    w.button(heading,'Refresh',lambda:launch(w,box,vault=review.vault))
    label(layout,f'{review.vault}   ·   {review.observed:%Y-%m-%d %H:%M} UTC')
    cards = row(layout)
    levels = ['Critical','High','Unknown','Moderate','Lower']
    rows = sorted(report.rows,key=lambda r:(levels.index(r.decision[1]),r.score,r.project.source.casefold()))
    for title,value in [('PROJECTS',len(rows)),('NO VERIFIED COPY',sum(not r.project.snapshot for r in rows)),
                        ('SOURCE DIFFERS',sum(bool(r.comparison and not r.comparison.matches) for r in rows)),
                        ('RESTORES PASSED',sum(r.project.status=='Passed' for r in rows))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    if review.warnings:
        w.button(layout,'Incomplete coverage · View warnings',lambda:w.report('Coverage','\n'.join(review.warnings)))
    label(layout,'Scores measure evidence in this vault. Off-device survival, package access and build success remain unverified.')
    search = QLineEdit()
    search.setPlaceholderText('Search projects, paths or findings')
    search_shortcut(search)
    layout.addWidget(search)
    panels = row(layout)
    left,right = panel(panels,6),panel(panels,5)
    label(left,'ESTIMATED RECOVERY DIFFICULTY','eyebrow')
    view = table(left,['Project','Difficulty','Score','Finding'],'No matching projects in this review.')
    label(right,'NEXT STEP AND SCORE BREAKDOWN','eyebrow')
    info = QPlainTextEdit()
    info.setReadOnly(True)
    right.addWidget(info)
    visible = []

    def current():
        i = view.currentRow()
        return visible[i] if 0<=i<len(visible) else None

    def select():
        item = current()
        info.setPlainText(item.details() if item else '')
        for button in (compare,test,schedule):
            button.setEnabled(bool(item and item.project.snapshot))

    def refresh():
        nonlocal focus
        term = search.text().strip().casefold()
        visible[:] = [r for r in rows if term in ' '.join((r.project.source,*r.decision)).casefold()]
        fill(view,[(r.project.name,r.decision[1],str(r.score),r.decision[0]) for r in visible])
        if visible:
            view.selectRow(next((i for i,r in enumerate(visible) if r.project.source==focus),0))
        focus = None
        select()

    def check():
        item = current()
        path = destination(box,'Select the exact original project folder to hash and compare')
        if path:
            box.accept()
            w.job('Compare live files',lambda p,c:engine.compare(report,item,path,p,c),
                  lambda updated:show(w,updated,item.project.source),True)

    def drill():
        item = current()
        def done(updated):
            project = next(p for p in updated.projects if p.source==item.project.source)
            show(w,report.update(replace(item,project=project),updated),project.source)
        trials.run_test(w,box,review,[item.project],True,done)

    footer = row(layout)
    compare = w.button(footer,'Compare source',check,'primary')
    test = w.button(footer,'Test restore',drill)
    schedule = w.button(footer,'Schedule drill',lambda:drills.enroll(w,box,review,current().project))
    footer.addStretch()
    label(footer,'Live comparisons and tests last until refresh or close.')
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(select)
    search.textChanged.connect(refresh)
    refresh()
    box.exec()
