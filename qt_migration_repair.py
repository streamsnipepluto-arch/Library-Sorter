"""Review proposed migration repairs without executing them."""
from PySide6.QtWidgets import QDialog, QPlainTextEdit, QVBoxLayout
from qt_project_backup import destination
from qt_tools import fill, label, panel, row, table
import migration_repair as engine


def launch(w, parent, report, tools=None):
    parent.accept()
    w.job('Plan migration repairs',lambda p,c:engine.build(report,tools,c),lambda plan:show(w,plan),True)


def check(w, box, report):
    approved = engine.compatibility.resolve(report.declarations,report.root)
    paths = '\n'.join(f'{name}  ·  {path}' for name,(path,_) in approved.items())
    if paths and not w.confirm('Trust these installed tools?',
            'Run version checks only? Continue if you trust each executable. No repair will run.\n\n'+paths):
        return

    def refresh(progress,cancel):
        checks = engine.compatibility.check_tools(report.declarations,approved,progress,cancel)
        return engine.build(report,checks,cancel)

    box.accept()
    w.job('Refresh repair plan tool checks',refresh,lambda plan:show(w,plan),True)


def show(w, plan):
    import qt_migration_validation as validation
    import qt_migration_execution as execution
    report = plan.report
    box = QDialog(w)
    box.setWindowTitle('Migration repair plan')
    box.resize(min(w.width(),1140),min(w.height(),815))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.19','eyebrow')
    heading = row(layout)
    label(heading,'Migration repair plan','title').setWordWrap(False)
    heading.addStretch()
    label(heading,plan.status.upper(),'eyebrow').setWordWrap(False)
    label(layout,f'{report.root}    ·    Validated {report.checked}')
    cards = row(layout)
    for name, value in [('HOLD',sum(s.priority=='Hold' for s in plan.steps)),
                        ('REPAIR',sum(s.priority=='Repair' for s in plan.steps)),
                        ('REVIEW',sum(s.priority=='Review' for s in plan.steps)),
                        ('TOOL CHECKS','Unchecked' if plan.tools is None else len(plan.tools))]:
        card = panel(cards)
        label(card,name,'eyebrow')
        label(card,str(value),'metric')
    columns = row(layout)
    left, right = panel(columns, 5), panel(columns, 6)
    label(left,'RECOMMENDED ORDER','eyebrow')
    view = table(left,['Step','Priority'])
    fill(view,[(f'{i:02}   {s.title}',s.priority) for i,s in enumerate(plan.steps,1)])
    title = label(right,'','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)

    def selection():
        i = view.currentRow()
        if i < 0:
            return
        step = plan.steps[i]
        title.setText(f'{i+1:02}    /    {step.title.upper()}')
        lines = ['Proposed action',step.proposal,'','Impact',step.impact,'',
                 'How to verify',step.verify,'',f'Evidence  ·  {len(step.evidence):,}']
        lines.extend('• '+v for v in step.evidence[:100])
        if len(step.evidence)>100:
            lines.append('Full list available in the exported plan.')
        detail.setPlainText('\n'.join(lines))

    view.itemSelectionChanged.connect(selection)
    view.selectRow(0)
    selection()
    actions = row(layout)
    label(actions,'Review only. Resolve holds first. File repairs require separate approval.')
    actions.addStretch()
    repair = w.button(actions,'Review file repairs',lambda:execution.launch(w,box,report),'primary')
    repair.setEnabled(not any(s.priority=='Hold' for s in plan.steps)
                      and any(f.state in ('Changed','Missing') for f in report.issues))
    w.button(actions,'Roll back files',lambda:execution.launch(w,box,report,True))
    footer = row(layout)

    def back():
        box.accept()
        validation.show(w,report,plan.tools)

    def rerun():
        box.accept()
        validation.run(w,report.archive,report.root,fingerprint=report.digest)

    def save():
        folder = destination(box,'Save private JSON plan outside the project')
        if folder:
            path = engine.save(plan,folder)
            message.setText('Saved '+path.name)

    message = label(footer,'Plan includes relative paths and package names.')
    footer.addStretch()
    w.button(footer,'Validation',back)
    w.button(footer,'Check tools',lambda:check(w,box,report))
    w.button(footer,'Revalidate',rerun)
    w.button(footer,'Save plan',save,'primary')
    w.button(footer,'Close',box.reject)
    box.exec()
