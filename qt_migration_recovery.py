"""Review interrupted migration operations after validating the restored folder."""
from PySide6.QtWidgets import QDialog, QPlainTextEdit, QVBoxLayout
from qt_tools import fill, label, panel, row, table
import migration_recovery as engine


def launch(w,parent,report):
    parent.accept()
    w.job('Reconstruct interrupted operation',lambda p,c:engine.review(report,p,c),
          lambda plan:show(w,plan),True)


def show(w,plan):
    import qt_migration_execution as execution
    import qt_migration_validation as validation
    report = plan.report
    box = QDialog(w)
    operation = 'rollback' if plan.undo else 'repair'
    box.setWindowTitle('Interrupted '+operation)
    box.resize(min(w.width(),1110),min(w.height(),780))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.21','eyebrow')
    heading = row(layout)
    label(heading,'Interrupted '+operation,'title')
    heading.addStretch()
    label(heading,'MANUAL REVIEW' if plan.blocked else 'AWAITING APPROVAL','eyebrow')
    label(layout,f'{report.root}    ·    {report.archive.name}')
    label(layout,'Recovery folder    ·    '+str(plan.path.parent))
    cards = row(layout)
    for name in ('Applied','In transit','Waiting','Conflict'):
        card = panel(cards)
        label(card,name.upper(),'eyebrow')
        label(card,str(sum(item.state==name for item in plan.rows)),'metric')
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'FILES IN THIS BATCH','eyebrow')
    view = table(left,['Relative path','State'])
    fill(view,[(v.change.name,v.state) for v in plan.rows])
    label(right,'SELECTED FILE','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)

    def selection():
        index = view.currentRow()
        if index<0:
            return
        item = plan.rows[index]
        def description(version):
            return f'{version.size:,} bytes   ·   SHA-256 {version.digest[:16]}…' if version else 'Absent'
        reason = {'In transit':'The original is held in the recovery folder. The replacement is staged.',
                  'Applied':'The destination matches the intended result.',
                  'Waiting':'The destination matches its previous state.',
                  'Conflict':'The files or backups disagree with the journal. Preserve all copies.'}
        detail.setPlainText(f'{item.change.name}\n\n{reason[item.state]}\n\n'
                            f'Finish {operation}\n{description(item.change.after)}\n\n'
                            f'Reverse {operation}\n{description(item.change.before)}')

    view.itemSelectionChanged.connect(selection)
    view.selectRow(next((i for i,v in enumerate(plan.rows) if v.state=='Conflict'),0))
    selection()
    if plan.path.name=='pending.json':
        label(layout,'Legacy journal without an original checksum. Verify its source before continuing.')
    label(layout,'Resolve conflicts manually and validate again.' if plan.blocked else
          'Choose one outcome for the entire batch. Both options preserve backups and revalidate the project.')

    def apply(direction):
        finish = direction=='finish'
        count = sum(v.state!=('Applied' if finish else 'Waiting') for v in plan.rows)
        if plan.blocked or not w.confirm(f'{direction.title()} interrupted {operation}?',
                f'Change {count} of {len(plan.rows)} paths in {report.root}?\n\n'
                +('Complete the approved operation.' if finish else 'Restore the state before this operation.')
                +f' Only proceed if you trust this recovery folder and ZIP.\n{plan.path.parent}\n\n'
                'If interrupted again, validate the copy to resume.'):
            return
        box.accept()
        w.job('Recover interrupted '+operation,lambda p,c:engine.recover(plan,direction,p,c),
              lambda result:execution.complete(w,result,recovered=True),True)

    def back():
        box.accept()
        validation.show(w,report)

    footer = row(layout)
    w.button(footer,'Back to validation',back)
    footer.addStretch()
    w.button(footer,'Reverse '+operation,lambda:apply('reverse')).setEnabled(not plan.blocked)
    w.button(footer,'Finish '+operation,lambda:apply('finish'),'primary').setEnabled(not plan.blocked)
    w.button(footer,'Close',box.reject)
    box.exec()
