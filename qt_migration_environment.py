"""Desktop environment reconstruction review."""
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout
from qt_project_backup import destination
from qt_tools import fill, label, panel, row, search_shortcut, table
import migration_environment as engine


def launch(w,parent,report,*,probe=False):
    approved = None
    if probe:
        approved = engine.compatibility.resolve(report.declarations,report.root)
        paths = '\n'.join(f'{name}  ·  {path}' for name,(path,_) in approved.items())
        if paths and not w.confirm('Trust these installed tools?',
                'Run version checks only for the following executables?\n\n'+paths):
            return
    parent.accept()
    w.job('Recheck files and plan environment setup',
          lambda p,c:engine.build(report,p,c,approved=approved),lambda plan:show(w,plan),True)


def show(w,plan):
    import qt_migration_validation as validation
    report = plan.report
    box = QDialog(w)
    box.setWindowTitle('Environment reconstruction')
    box.resize(min(w.width(),1120),min(w.height(),760))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.28','eyebrow')
    label(layout,'Environment reconstruction','title')
    label(layout,f'{report.root}    ·    {report.integrity}    ·    {report.checked}')
    cards = row(layout)
    for title,value in [('SETUP STEPS',len(plan.steps)),('ON HOLD',plan.holds),
                        ('DEPENDENCIES',len(report.dependencies)),('BUILD TEST','Not run')]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'SETUP ORDER','eyebrow')
    search = QLineEdit()
    search.setPlaceholderText('Search tools, packages, folders or status')
    search_shortcut(search)
    left.addWidget(search)
    view = table(left,['Requirement','Status'],'No matching steps.')
    label(right,'SELECTED STEP','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    visible = []

    def select():
        i = view.currentRow()
        if not 0<=i<len(visible):
            detail.clear()
            return
        step = visible[i]
        detail.setPlainText(f'{step.title}  ·  {step.state}\nFolder   {step.scope}\n\n{step.action}\n\nEvidence\n'+'\n'.join(step.evidence))

    def refresh():
        term = search.text().strip().casefold()
        visible[:] = [s for s in plan.steps if term in ' '.join((s.title,s.scope,s.state,*s.evidence)).casefold()]
        fill(view,[(s.title+('   /   '+s.scope if s.scope!='.' else ''),s.state) for s in visible])
        if visible:
            view.selectRow(next((i for i,s in enumerate(visible) if s.state=='Hold'),0))
        select()

    def save():
        folder = destination(box,'Save private setup plan outside the restored project')
        if folder:
            path = engine.save(plan,folder)
            message.setText('Saved '+path.name)

    def back():
        box.accept()
        validation.show(w,report)

    search.textChanged.connect(refresh)
    view.itemSelectionChanged.connect(select)
    refresh()
    message = label(layout,'Review only. No packages are installed. Saved plans include relative folders and dependency names.')
    controls = row(layout)
    w.button(controls,'Validation',back)
    controls.addStretch()
    import qt_migration_provision as provision
    import qt_migration_multi as multi
    import qt_migration_readiness as readiness
    verify = w.button(controls,'Build checks',lambda:readiness.launch(w,box,plan))
    verify.setEnabled(not plan.holds)
    locked = w.button(controls,'Locked packages',lambda:multi.launch(w,box,plan))
    locked.setEnabled(not plan.holds and bool(multi.engine.choices(plan)))
    locked.setToolTip('Requires a clean copy and a supported Node, Cargo or NuGet lockfile.')
    setup = w.button(controls,'Set up Python',lambda:provision.launch(w,box,plan))
    setup.setEnabled(not plan.holds and bool(provision.engine.manifests(plan)))
    setup.setToolTip('Requires a clean copy and a pip requirements.txt with exact versions.')
    w.button(controls,'Check this PC',lambda:launch(w,box,report,probe=True),'primary')
    w.button(controls,'Save plan',save)
    w.button(controls,'Close',box.reject)
    box.exec()
