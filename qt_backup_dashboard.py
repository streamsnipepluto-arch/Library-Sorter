"""Review a local project vault without requiring access to the original workspace."""
from collections import Counter

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QMessageBox, QPlainTextEdit, QVBoxLayout

import qt_backup_settings as prefs

import backup_dashboard as engine
from duplicates import size_text
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import qt_project_backup as actions
import qt_backup_retention as retention

PAGE = 100


def launch(w, parent):
    location = QFileDialog.getExistingDirectory(
        parent, 'Choose a backup vault or its parent to see both scopes', prefs.initial('dashboard'),
        QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)
    if location:
        parent.accept()
        load(w, location)


def load(w, location, verify=False, selected=None):
    task = 'Verify project backups' if verify or selected else 'Read project backups'

    def ready(report):
        saved = prefs.remember('dashboard', report.vault)
        if not prefs.record(report, prefs.settings()) or not saved:
            QMessageBox.warning(w, 'Backup dashboard', 'Could not save local history or folder preference.')
        show(w, report, selected)

    w.job(task, lambda p, c: engine.collection(location, p, c, verify=verify, selected=selected), ready, True)


def show(w, report, focus=None):
    box = QDialog(w)
    box.setWindowTitle('Backup management dashboard')
    box.resize(min(w.width(), 1160), min(w.height(), 810))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 14, 18, 14)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.55', 'eyebrow')
    heading = row(layout)
    label(heading, 'Project backups', 'title')
    heading.addStretch()

    def reload(verify=False, selected=None):
        box.accept()
        load(w, report.vault, verify, selected)

    import qt_recovery_readiness
    store = prefs.settings()
    full = next((v for v in report.vaults if v.name == engine.backup.VAULT), None)
    scoped = any(v.name == engine.backup.SOURCE_VAULT for v in report.vaults)
    for warning in report.warnings:
        label(layout, 'Incomplete scan · '+warning, 'guide')
    if scoped:
        label(layout, 'Source-only rows cover included files. Readiness and retention apply only to full backups.')
    readiness = w.button(heading, 'Recovery readiness', lambda: qt_recovery_readiness.launch(w, box, full))
    readiness.setEnabled(full is not None)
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
    unchecked = sum(s.integrity == 'Unchecked' for s in report.snapshots)
    health = ('Incomplete scan' if report.warnings else 'Review damage' if issues else
              'No snapshots' if not report.snapshots else f'{unchecked} unchecked' if unchecked
              else 'All included files verified')
    tools = row(layout)
    label(tools, health+' · File integrity only. Application startup requires a separate test.')
    tools.addStretch()
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search project path, snapshot ID or issue')
    search_shortcut(search)
    bar.addWidget(search, 1)
    scope = combo(bar, ['All snapshots', 'Latest per project', 'Latest over 30 days'])
    integrity = combo(bar, ['All checks', 'Unchecked', 'Verified', 'Damaged', 'Invalid index'])
    view = table(layout, ['Project', 'Scope', 'Created (UTC)', 'Age', 'Files', 'Logical size', 'Integrity'],
                 'No snapshots in this view. Check the vault and filters.')
    label(layout, 'SELECTED SNAPSHOT', 'eyebrow')
    info = QPlainTextEdit()
    info.setAccessibleName('Selected snapshot details')
    info.setReadOnly(True)
    info.setMaximumHeight(135)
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
        retain.setEnabled(bool(item and item.source and full and item.index.parent.parent == full
                               and not issues and not report.warnings))
        browse.setEnabled(bool(item and item.integrity in ('Verified', 'Unchecked')))
        restore.setEnabled(bool(item and item.integrity in ('Verified', 'Unchecked')))
        if not item:
            info.clear()
            return
        message = item.issue or ('All referenced file hashes matched in this run.' if item.integrity == 'Verified'
                                 else 'Index and sizes checked. Choose Verify selected to check file hashes.')
        history = store.value(prefs.history_key(item.index), [], type=list)
        info.setPlainText('\n'.join([item.source or 'Source unavailable', str(item.index), message,
                                       *(f'Past check at this path · {x}' for x in history),
                                       *(f'Excluded · {i.name}' for i in item.omitted)]))

    def render(start, position=0):
        nonlocal offset
        offset = start
        page[:] = rows[start:start+PAGE]
        fill(view, [(s.project, 'Source only' if s.index.parent.parent.name == engine.backup.SOURCE_VAULT else 'Full',
                     s.created.strftime('%Y-%m-%d  %H:%M') if s.created else 'Unknown',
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

    def open_files():
        item = current()
        earlier = [s for s in report.snapshots if s.source == item.source and s.created and item.created
                   and s.created < item.created and s.index.parent == item.index.parent
                   and s.integrity in ('Unchecked', 'Verified')]
        baseline = earlier[0].index if earlier else None
        box.accept()
        review_files(w, report, item, earlier, baseline)

    browse = w.button(tools, 'Files and changes…', open_files)
    previous = w.button(footer, 'Previous', lambda: render(offset-PAGE))
    following = w.button(footer, 'Next', lambda: render(offset+PAGE))
    check = w.button(footer, 'Verify selected', lambda: reload(selected=current().index))
    retain = w.button(footer, 'Retention…', lambda: retention.options(w, box, full, current().source))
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


def review_files(w, report, item, earlier, baseline):
    w.job('Read snapshot files',
          lambda p, c: engine.files_for_review(item.index, baseline, c),
          lambda result: show_files(w, report, item, earlier, baseline, *result), True)


def show_files(w, report, item, earlier, baseline, changes, hints):
    box = QDialog(w)
    box.setWindowTitle('Snapshot files and recovery')
    box.resize(min(w.width(), 1050), min(w.height(), 740))
    layout = QVBoxLayout(box)
    label(layout, 'Files and changes', 'title')
    label(layout, f'{item.source}   ·   {item.index.parent.parent.name}\n{item.index.name}')
    line = row(layout)
    label(line, 'Compare against')
    choices = [None, *(s.index for s in earlier)]
    picker = combo(line, ['No comparison', *(s.index.name.split('-')[0]+' UTC' for s in earlier)])
    picker.setCurrentIndex(choices.index(baseline))

    def compare(i):
        box.accept()
        review_files(w, report, item, earlier, choices[i])

    picker.currentIndexChanged.connect(compare)
    if baseline:
        label(layout, 'Changes compare included file paths and bytes. Different exclusions can look like deletions. '
              'Deleted files restore from the earlier snapshot.')
    label(layout, 'Rebuild in an isolated copy after reviewing scripts and secrets. '+hints+
          ' Run the project tests and check startup. No commands run automatically.')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search relative path')
    search_shortcut(search)
    bar.addWidget(search, 1)
    states = ['Added', 'Modified', 'Deleted', 'Unchanged']
    if baseline:
        counts = Counter(f.status for f in changes)
        label(layout, '    ·    '.join(f'{state} {counts[state]:,}' for state in states))
    filters = combo(bar, ['All files', *states] if baseline else ['All files'])
    view = table(layout, ['Relative path', 'Change', 'Size', 'Restore from'])
    footer = row(layout)
    caption = label(footer, '')
    footer.addStretch()
    page, rows = [], []
    offset = 0

    def current():
        i = view.currentRow()
        if 0 <= i < len(page) and view.selectionModel().isRowSelected(i):
            return page[i]

    def render(start):
        nonlocal offset
        offset = start
        page[:] = rows[start:start+PAGE]
        fill(view, [(f.name, f.status, size_text(f.size), 'Earlier' if f.index == baseline else 'Selected')
                    for f in page])
        if page:
            view.selectRow(0)
        selection()
        prev.setEnabled(start > 0)
        following.setEnabled(start+PAGE < len(rows))
        caption.setText(f'{start+bool(page)}–{start+len(page)} of {len(rows):,}')

    def refresh():
        query = search.text().casefold()
        state = filters.currentText()
        rows[:] = [f for f in changes if (state == 'All files' or f.status == state)
                   and query in f.name.casefold()]
        render(0)

    def recover(previous_version=False):
        f = current()
        if not f:
            return
        index = baseline if previous_version else f.index
        target = actions.recovery_destination(box)
        if target and w.confirm('Restore one trusted file?',
                                f'{f.name}\nFrom {index}\nCreate a verified copy in a new folder under {target}?'):
            box.accept()
            w.job('Recover one file',
                  lambda p, c: engine.backup.restore(index, target, p, c, filename=f.name),
                  lambda root: actions.receipt(w, 'Recovered file verified', root/f.name), True)

    def back():
        box.accept()
        QTimer.singleShot(0, lambda: show(w, report, item.index))

    prev = w.button(footer, 'Previous', lambda: render(offset-PAGE))
    following = w.button(footer, 'Next', lambda: render(offset+PAGE))
    w.button(footer, 'Dashboard', back)
    earlier_file = w.button(footer, 'Restore earlier version…', lambda: recover(True))
    restore = w.button(footer, 'Restore file…', recover, 'primary')

    def selection():
        f = current()
        restore.setEnabled(bool(f))
        earlier_file.setEnabled(bool(f and f.status == 'Modified'))

    view.itemSelectionChanged.connect(selection)
    filters.currentIndexChanged.connect(refresh)
    search.textChanged.connect(refresh)
    refresh()
    box.exec()
