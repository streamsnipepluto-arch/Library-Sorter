"""Desktop review of a single locked component and its package sources."""
from PySide6.QtWidgets import QCheckBox, QDialog, QInputDialog, QPlainTextEdit, QVBoxLayout
from qt_project_backup import destination
from qt_tools import fill, label, panel, row, table
import migration_multi as engine


def launch(w,box,previous):
    names = engine.choices(previous)
    if not names or previous.holds:
        raise ValueError('Resolve holds and choose a supported component with an adjacent lockfile.')
    lock = names[0]
    if len(names)>1:
        lock,ok = QInputDialog.getItem(box,'Package setup','Choose one lockfile',list(names),0,False)
        if not ok:
            return
    source,ok = QInputDialog.getItem(box,'Package setup','Package source',
                                     ['Local archives','Public registry'],0,False)
    if not ok:
        return
    local = None
    if source=='Local archives':
        local = destination(box,'Choose a trusted folder of package archives')
        if not local:
            return
    parent = destination(box,'Choose private storage outside the restored project')
    if parent:
        box.accept()
        w.job('Check lockfile and restored project',
              lambda p,c:engine.preview(previous,lock,parent,local,p,c),lambda plan:show(w,plan),True)


def guidance(manager):
    if manager=='NuGet':
        return 'Use NuGet.Config and the feed folder together for a separate working copy. Run restore manually.'
    if manager=='Cargo':
        return 'Keep vendor and .cargo/config.toml together. Review configuration before merging into a working copy.'
    return 'Use node_modules in a separate working copy. No lifecycle scripts or command shims are generated.'


def show(w,plan):
    box = QDialog(w)
    box.setWindowTitle('Locked package setup')
    box.resize(min(w.width(),1050),min(w.height(),710))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.30','eyebrow')
    label(layout,'Review locked packages','title')
    label(layout,f'{plan.report.root}    /    {plan.lock}')
    cards = row(layout)
    for title,value in [('LOCK FORMAT',plan.manager),('PACKAGES',len(plan.packages)),
                        ('INTEGRITY','SHA-256' if plan.manager=='Cargo' else 'SHA-512'),
                        ('OUTPUT',engine.OUTPUT.get(plan.manager,'node_modules'))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    columns = row(layout)
    left,right = panel(columns,4),panel(columns,6)
    label(left,'DEPENDENCIES','eyebrow')
    view = table(left,['Package','Version'])
    fill(view,[(p.name,p.version) for p in plan.packages])
    label(right,'PACKAGE DETAILS','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)

    def select():
        i = view.currentRow()
        if 0<=i<len(plan.packages):
            item = plan.packages[i]
            detail.setPlainText(f'{item.filename(plan.manager)}\n\nExpected checksum\n{item.digest}\n\n'
                                f'Source\n{plan.source}\n\nNew folder\n{plan.target}\n\n{guidance(plan.manager)}')
    view.itemSelectionChanged.connect(select)
    view.selectRow(0)
    label(layout,'Only use trusted archives and lockfiles. Package code can run later during builds or use.')
    trust = QCheckBox('I trust this lockfile and the selected local package source.' if plan.local else
                      f'I approve sending the listed package names and versions to {plan.source}.')
    layout.addWidget(trust)

    def provision():
        if not trust.isChecked() or not w.confirm('Provision locked packages?',
                f'Check and prepare {len(plan.packages)} packages from {plan.source} in a new folder?\n\n{plan.target}'):
            return
        box.accept()
        def done(path):
            w.report('Package files verified',f'{path}\n\n{guidance(plan.manager)}\n\nReceipt: {path/"provision.json"}')
        w.job('Provision locked packages',lambda p,c:engine.install(plan,p,c,approved=True),done,True)

    actions = row(layout)
    primary = w.button(actions,'Prepare packages' if plan.local else 'Download and prepare',provision,'primary')
    primary.setEnabled(False)
    trust.toggled.connect(primary.setEnabled)
    actions.addStretch()
    w.button(actions,'Cancel',box.reject)
    box.exec()
