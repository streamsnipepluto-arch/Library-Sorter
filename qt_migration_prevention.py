"""Advisory review only. Running a project still requires the normal approval flow."""
from PySide6.QtWidgets import QDialog, QPlainTextEdit, QVBoxLayout

import qt_migration_preventative as planner
from qt_tools import fill, label, panel, row, table


def button(w,layout,forecast,source=None,parent=None):
    if not forecast:
        return ''
    w.button(layout,'Build risks · '+str(len(forecast.rows)),lambda:show(w,forecast,source,parent))
    return 'Build risks · '+forecast.summary+'\n\n'


def show(w,forecast,source=None,parent=None):
    box = QDialog(parent or w)
    box.setWindowTitle('Build risks')
    box.resize(min(w.width(),1150),min(w.height(),670))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.36','eyebrow')
    label(layout,'Build risks','title')
    label(layout,'Check current conflicts first. Recurring failures are clues from other migrations.')
    cards = row(layout)
    for level,title in [('Conflict','CURRENT CONFLICTS'),('Review','NEEDS REVIEW'),('History','RECURRING SIGNALS')]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(sum(r.level==level for r in forecast.rows)),'metric')
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'PREFLIGHT FINDINGS','eyebrow')
    view = table(left,['Evidence','Scope','Finding'],'No risks flagged by the available checks.')
    fill(view,[(r.level,r.scope,r.title) for r in forecast.rows])
    label(right,'EVIDENCE AND NEXT CHECK','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)

    def select():
        i = view.currentRow()
        if i>=0:
            item = forecast.rows[i]
            detail.setPlainText('\n'.join([item.title,item.scope,'',item.evidence,'','CHECK FIRST',item.advice]))
        else:
            detail.setPlainText('Review environment requirements and verify the build in a disposable copy.')

    view.itemSelectionChanged.connect(select)
    if forecast.rows:
        view.selectRow(0)
    select()
    label(layout,forecast.history)
    actions = row(layout)
    label(actions,'Advisory only. These checks cannot guarantee a successful build or launch.')
    actions.addStretch()
    w.button(actions,'Plan repairs',lambda:planner.show(w,forecast,source,box),'primary')
    w.button(actions,'Back to review',box.accept)
    box.exec()
