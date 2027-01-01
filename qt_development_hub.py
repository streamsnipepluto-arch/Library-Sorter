"""One entry point. Existing dialogs own all actions and confirmations."""
from PySide6.QtWidgets import QDialog, QVBoxLayout
from qt_tools import label, panel, row, table, fill
import development_audit as audit


def routes(w,box):
    import qt_development, qt_project_registry, qt_migration_lifecycle, qt_migration_history
    import qt_project_recovery_center, qt_recovery_policies, qt_recovery_drills
    import qt_recovery_optimization, qt_recovery_effectiveness, qt_migration_knowledge
    import qt_project_schedule, qt_backup_dashboard, qt_workspace_consolidation, qt_git_worktrees

    def leave(fn):
        def open_tool():
            box.accept()
            fn(w)
        return open_tool

    return (
        ('PROJECTS', [('Code projects',leave(qt_development.launch)),
                      ('Project registry',leave(qt_project_registry.open_registry)),
                      ('Workspace consolidation',leave(qt_workspace_consolidation.launch)),
                      ('Git worktrees',leave(qt_git_worktrees.launch)),
                      ('Backup schedules',lambda:qt_project_schedule.show(w,box))]),
        ('MIGRATION', [('Migration lifecycle',lambda:qt_migration_lifecycle.launch(w,box)),
                       ('Migration history',leave(qt_migration_history.launch)),
                       ('Repair knowledge',leave(qt_migration_knowledge.launch))]),
        ('RECOVERY', [('Recovery center',leave(qt_project_recovery_center.launch)),
                     ('Backup vault',lambda:qt_backup_dashboard.launch(w,box)),
                     ('Recovery drills',leave(qt_recovery_drills.show))]),
        ('POLICIES', [('Manage policies',lambda:qt_recovery_policies.launch(w,box)),
                     ('Effectiveness',lambda:qt_recovery_effectiveness.launch(w,box)),
                     ('Optimize',lambda:qt_recovery_optimization.launch(w,box))]))


def launch(w):
    directory = w.directory
    w.job('Check development records',lambda p,c:audit.inspect(directory,p,c),lambda reports:show(w,reports),True)


def show(w,reports):
    box = QDialog(w)
    box.setWindowTitle('Development hub')
    box.resize(min(w.width(),1220),min(w.height(),850))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   05.59   /   PILOT','eyebrow')
    header = row(layout)
    label(header,'Development hub','title').setWordWrap(False)
    header.addStretch()
    import qt_development_pilot
    w.button(header,'Run pilot',lambda:qt_development_pilot.launch(w,box))
    w.button(header,'Check again',lambda:(box.accept(),launch(w)))
    sections = row(layout)
    for title,links in routes(w,box):
        card = panel(sections)
        label(card,title,'eyebrow')
        for text,fn in links:
            w.button(card,text,fn)
    body = panel(layout)
    summary = row(body)
    label(summary,'LOCAL DATABASE CHECKS','eyebrow')
    summary.addStretch()
    label(summary,'    /    '.join(f'{sum(r.status==s for r in reports)} {s.lower()}' for s in ('Checked','Review','Unused'))).setWordWrap(False)
    view = table(body,['Database','Status','Rows','Local file'])
    fill(view,[(r.label,r.status,r.count if r.count is not None else '—',r.filename) for r in reports])
    detail = label(body,'')
    def select():
        i = view.currentRow()
        detail.setText(reports[i].detail if i>=0 else '')
    view.itemSelectionChanged.connect(select)
    if reports:
        view.selectRow(next((i for i,r in enumerate(reports) if r.status=='Review'),0))
    footer = row(layout)
    label(footer,'Checks local database structure and references. Verify backup contents separately in Recovery center.')
    footer.addStretch()
    w.button(footer,'Close',box.reject)
    box.exec()
