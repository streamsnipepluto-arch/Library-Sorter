"""Read-only migration review and explicit checklist export."""
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout
from qt_tools import label, panel, row
from qt_project_backup import destination
import project_portability as engine


def launch(w, parent, target, archived=False):
    if not w.confirm('Review portability?', 'Read supported manifests and local Git configuration for this '
                     'selection? No project commands run. Environment files are flagged by name only.'):
        return
    parent.accept()
    inspect = engine.snapshot if archived else engine.local
    w.job('Project portability', lambda p,c: inspect(target, p, c), lambda result: show(w, result), True)


def show(w, report):
    import qt_destination_compatibility as compatibility
    import qt_migration_package as packaging
    box = QDialog(w)
    box.setWindowTitle('Project portability')
    box.resize(min(w.width(), 1100), min(w.height(), 775))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20, 18, 20, 16)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.14', 'eyebrow')
    header = row(layout)
    label(header, 'Project portability', 'title').setWordWrap(False)
    header.addStretch()
    label(header, report.status.upper(), 'eyebrow').setWordWrap(False)
    label(layout, f'{report.origin}    ·    {report.source}')
    cards = row(layout)
    for title, items in [('ENVIRONMENT', report.runtime), ('DEPENDENCIES', report.dependencies),
                         ('LOCKFILES', report.locks), ('GIT SIGNALS', report.git)]:
        card = panel(cards)
        label(card, title, 'eyebrow')
        label(card, str(len(items)), 'metric')
    columns = row(layout)
    left = panel(columns, 3)
    right = panel(columns, 2)
    label(left, 'MIGRATION CHECKLIST', 'eyebrow')
    findings = QPlainTextEdit()
    findings.setReadOnly(True)
    left.addWidget(findings)
    groups = [('Resolve first', report.blockers), ('Incomplete checks', report.gaps),
              ('Destination review', report.review), ('Environment', report.runtime),
              ('Lockfiles', report.locks), ('Git evidence', report.git)]
    findings.setPlainText('\n\n'.join(title+'\n'+'\n'.join('• '+v for v in values)
                                      for title, values in groups if values))
    label(right, 'DECLARED PACKAGES', 'eyebrow')
    search = QLineEdit()
    search.setPlaceholderText('Filter by package or ecosystem')
    right.addWidget(search)
    packages = QPlainTextEdit()
    packages.setReadOnly(True)
    right.addWidget(packages)

    def filter_packages(query):
        matches = [v for v in report.dependencies if query.casefold() in v.casefold()]
        packages.setPlainText('\n'.join(matches) or ('No matches' if query else 'No supported packages detected'))

    search.textChanged.connect(filter_packages)
    filter_packages('')
    label(layout, 'Static review only. Test a separate restore and build on the destination before retiring the original.')
    footer = row(layout)
    message = label(footer, 'Checklist includes package names. Review before sharing.')
    footer.addStretch()

    def save():
        folder = destination(box, 'Save migration checklist outside the project and vault')
        if folder:
            path = engine.save(report, folder)
            message.setText('Saved '+path.name)

    w.button(footer, 'Preview package', lambda: packaging.launch(w, box, report))
    w.button(footer, 'Check destination', lambda: compatibility.launch(w, box, report), 'primary')
    w.button(footer, 'Save checklist', save)
    w.button(footer, 'Close', box.reject)
    box.exec()
