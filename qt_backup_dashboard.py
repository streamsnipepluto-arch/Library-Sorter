"""Review a local project vault without requiring access to the original workspace."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

import backup_dashboard as engine
from duplicates import size_text
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import qt_project_backup as actions
import qt_backup_retention as retention

PAGE = 100


def launch(w, parent):
    location = actions.destination(parent, 'Choose the Project Backups or Source Backups vault')
    if location:
        parent.accept()
        load(w, location)


def load(w, location, verify=False, selected=None):
    task = 'Verify project backups' if verify or selected else 'Read project backups'
    w.job(task, lambda p, c: engine.scan(location, p, c, verify=verify, selected=selected),
          lambda report: show(w, report, selected), True)


def show(w, report, focus=None):
    box = QDialog(w)
    box.setWindowTitle('Backup management dashboard')
    box.resize(min(w.width(), 1160), min(w.height(), 810))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 14, 18, 14)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.10', 'eyebrow')
    heading = row(layout)
    label(heading, 'Project backups', 'title')
    heading.addStretch()

    def reload(verify=False, selected=None):
        box.accept()
        load(w, report.vault, verify, selected)

    import qt_recovery_readiness
    scoped = report.vault.name == engine.backup.SOURCE_VAULT
    if scoped:
        label(layout, 'Source only · verification covers included files. Full recovery and retention require a full vault.')
    readiness = w.button(heading, 'Recovery readiness', lambda: qt_recovery_readiness.launch(w, box, report.vault))
    readiness.setEnabled(not scoped)
    w.button(heading, 'Change vault', lambda: launch(w, box))
    w.button(heading, 'Refresh', reload)
    all_button = w.button(heading, 'Verify all', lambda: reload(True), 'primary')
    all_button.setEnabled(any(s.source for s in report.snapshots))
    label(layout, f'{report.vault}    ·    {size_text(report.free)} free')
    cards = row(layout)
    issues = sum(bool(s.issue) for s in report.snapshots)
    for title, value in [('PROJECTS', f'{report.projects:,}'), ('SNAPSHOTS', f'{len(report.snapshots):,}'),
                         ('LOGICAL SIZE', size_text(report.logical)), ('STORED CONTENT', size_text(report.stored)),
                         ('WITH ISSUES', f'{issues:,}')]:
        card = panel(cards)
        label(card, title, 'eyebrow')
        label(card, value, 'metric')
    label(layout, 'Vault totals count readable indexes. Stored content counts each referenced object once. '
          'Age comes from the snapshot filename. Source files are never opened.')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search project path, snapshot ID or issue')
    search_shortcut(search)
    bar.addWidget(search, 1)
    scope = combo(bar, ['All snapshots', 'Latest per project', 'Latest over 30 days'])
    integrity = combo(bar, ['All checks', 'Unchecked', 'Verified', 'Damaged', 'Invalid index'])
    view = table(layout, ['Project', 'Created (UTC)', 'Age', 'Files', 'Logical size', 'Integrity'],
                 'No snapshots in this view. Check the vault and filters.')
    label(layout, 'SELECTED SNAPSHOT', 'eyebrow')
    info = QPlainTextEdit()
    info.setAccessibleName('Selected snapshot details')
    info.setReadOnly(True)
    info.setMaximumHeight(100)
    layout.addWidget(info)
    footer = row(layout)
    caption = label(footer, '')
    footer.addStretch()
    rows, page = [], []
    offset = 0

    def current():
        i = view.currentRow()
        if 0 <= i < len(page) and view.selectionModel().isRowSelected(i):
            return page[i]

    def selection():
        item = current()
        check.setEnabled(bool(item and item.source))
        retain.setEnabled(bool(item and item.source and not issues and not scoped))
        restore.setEnabled(bool(item and item.integrity in ('Verified', 'Unchecked')))
        if not item:
            info.clear()
            return
        message = item.issue or ('All referenced file hashes matched in this run.' if item.integrity == 'Verified'
                                 else 'Index and sizes checked. Choose Verify selected to check file hashes.')
        info.setPlainText('\n'.join([item.source or 'Source unavailable', item.index.name, message,
                                       *(f'Excluded · {i.name}' for i in item.omitted)]))

    def render(start, position=0):
        nonlocal offset
        offset = start
        page[:] = rows[start:start+PAGE]
        fill(view, [(s.project, s.created.strftime('%Y-%m-%d  %H:%M') if s.created else 'Unknown',
                     s.age(report.observed), f'{s.count:,}' if s.source else '—',
                     size_text(s.size) if s.source else '—', s.integrity) for s in page])
        if page:
            view.selectRow(position)
        selection()
        previous.setEnabled(start > 0)
        following.setEnabled(start+len(page) < len(rows))
        caption.setText(f'{start+bool(page)}–{start+len(page)} of {len(rows):,}')

    def refresh():
        nonlocal focus
        rows[:] = engine.filtered(report, search.text(), scope.currentText(), integrity.currentText())
        i = next((i for i, s in enumerate(rows) if s.index == focus), 0) if focus else 0
        focus = None
        render(i-i%PAGE, i%PAGE)

    previous = w.button(footer, 'Previous', lambda: render(offset-PAGE))
    following = w.button(footer, 'Next', lambda: render(offset+PAGE))
    check = w.button(footer, 'Verify selected', lambda: reload(selected=current().index))
    retain = w.button(footer, 'Retention…', lambda: retention.options(w, box, report.vault, current().source))
    retain.setToolTip('Resolve vault issues before retention.' if issues else 'Review all snapshots of this project.')
    restore = w.button(footer, 'Restore copy', lambda: actions.restore_selected(w, box, current().index))
    w.button(footer, 'Close', box.reject)
    label(layout, 'Checks apply to this scan only. Restore verifies the files again in a new folder. '
          'Use only trusted backups.')
    timer = QTimer(box)
    timer.setSingleShot(True)
    timer.timeout.connect(refresh)
    search.textChanged.connect(lambda: timer.start(150))
    scope.currentIndexChanged.connect(refresh)
    integrity.currentIndexChanged.connect(refresh)
    view.itemSelectionChanged.connect(selection)
    refresh()
    box.exec()
