"""Review and export a private snapshot of the current preventative steps."""
from PySide6.QtWidgets import QDialog, QPlainTextEdit, QVBoxLayout

import migration_preventative as engine
import qt_migration_preventative_execution as execution
from qt_project_backup import destination
from qt_tools import fill, label, panel, row, table


def describe(step):
    order = ', '.join(str(n) for n in step.after) or 'Independent'
    lines = [f'{step.number:02}   {step.title}',step.scope+('   ·   '+step.tool if step.tool else ''),
             'Prerequisites    '+order,'','ACTION',step.action,'','HOW TO VERIFY',step.verify]
    for f in step.findings:
        lines.extend(['',f.title,f.evidence,f.advice])
    return '\n'.join(lines)


def show(w,forecast,source=None,parent=None):
    plan = engine.build(forecast)
    box = QDialog(parent or w)
    box.setWindowTitle('Preventative repair plan')
    box.resize(min(w.width(),1190),min(w.height(),755))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.37','eyebrow')
    label(layout,'Preventative repair plan','title')
    label(layout,'ZIP   '+forecast.digest[:16]+'   /   '+(forecast.entry or 'Import review'))
    cards = row(layout)
    for title,levels in [('CURRENT CONFLICTS',('Conflict',)),('REVIEW',('Review',)),
                         ('OPTIONAL CHECKS',('Optional',)),('VALIDATION',('Verify',))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(sum(s.priority in levels for s in plan.steps)),'metric')
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'SUGGESTED ORDER','eyebrow')
    view = table(left,['#','Priority','Scope','Step'])
    fill(view,[(f'{s.number:02}',s.priority,s.scope if len(s.scope)<24 else '…'+s.scope[-22:],s.title)
               for s in plan.steps])
    label(right,'STEP DETAILS','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)

    def select():
        i = view.currentRow()
        detail.setPlainText(describe(plan.steps[i]) if i>=0 else '')

        trial.setEnabled(source is not None and i>=0 and execution.engine.eligible(plan.steps[i]))

    message = label(layout,'Trials support independent Python pin and npm lock conflicts. Other steps require manual review.')
    actions = row(layout)

    def save():
        folder = destination(box,'Save a private JSON plan outside the project and package folder')
        if folder:
            message.setText('Saved '+engine.save(plan,folder).name)

    trial = w.button(actions,'Review repair',lambda:execution.choose(w,box,source,plan.steps[view.currentRow()]),'primary')
    view.itemSelectionChanged.connect(select)
    view.selectRow(0)
    select()
    w.button(actions,'Save private plan',save)
    actions.addStretch()
    w.button(actions,'Back to risks',box.accept)
    box.exec()
