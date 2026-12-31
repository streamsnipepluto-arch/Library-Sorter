"""Desktop coverage review and opt-in temporary restore trials."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

from duplicates import size_text
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import qt_project_backup as actions
import recovery_readiness as engine

PAGE = 100


def launch(w, parent, vault):
    directory = w.directory
    parent.accept()
    w.job('Assess project recovery', lambda p,c: engine.assess(directory, vault, p, c),
          lambda result: show(w, result), True)


def show(w, review, focus=None):
    import qt_project_portability as mobility
    box = QDialog(w)
    box.setWindowTitle('Recovery readiness')
    box.resize(min(w.width(), 1160), min(w.height(), 830))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 14, 18, 14)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.13', 'eyebrow')
    heading = row(layout)
    label(heading, 'Recovery readiness', 'title').setWordWrap(False)
    heading.addStretch()

    def back():
        import qt_backup_dashboard
        box.accept()
        qt_backup_dashboard.load(w, review.vault)

    import qt_project_recovery_assessment as assessment
    w.button(heading,'Assessment',lambda:assessment.launch(w,box,review,current().source if current() else None))
    portability = w.button(heading, 'Portability', lambda: mobility.launch(w, box, current().snapshot, True))
    w.button(heading, 'Backup dashboard', back)
    w.button(heading, 'Refresh', lambda: launch(w, box, review.vault))
    label(layout, f'{review.vault}    ·    Checked {review.observed:%Y-%m-%d %H:%M} UTC')
    projects = review.projects
    available = [p for p in projects if p.snapshot]
    cards = row(layout)
    for title, value in [('PROJECTS', len(projects)), ('NO VERIFIED COPY', len(projects)-len(available)),
                         ('OLDER FALLBACK', sum(p.coverage == 'Older fallback' for p in projects)),
                         ('TESTS PASSED', sum(p.status == 'Passed' for p in projects)),
                         ('TESTS FAILED', sum(p.status == 'Failed' for p in projects))]:
        card = panel(cards)
        label(card, title, 'eyebrow')
        label(card, f'{value:,}', 'metric')
    label(layout, 'Exact paths in this vault and saved project records. No comparison to current source files. '
          'Test results last until refresh or close.')
    if review.warnings:
        warnings = QPlainTextEdit()
        warnings.setReadOnly(True)
        warnings.setMaximumHeight(58)
        warnings.setAccessibleName('Coverage warnings')
        warnings.setPlainText('\n'.join(review.warnings))
        layout.addWidget(warnings)
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search project, path or issue')
    search_shortcut(search)
    bar.addWidget(search, 1)
    coverage = combo(bar, ['All coverage', *sorted({p.coverage for p in projects})])
    results = combo(bar, ['All tests', *sorted({p.status for p in projects})])
    view = table(layout, ['Project', 'Recovery point (UTC)', 'Restore size', 'Coverage', 'Restore test'],
                 'No matching projects. Check filters, registered paths and the selected vault.')
    label(layout, 'RECOVERY DETAILS', 'eyebrow')
    info = QPlainTextEdit()
    info.setReadOnly(True)
    info.setAccessibleName('Recovery details')
    info.setMaximumHeight(130)
    layout.addWidget(info)
    label(layout, 'Tests rebuild files in temporary storage and check their contents and folder structure. '
          'They never run recovered code or validate external dependencies.')
    footer = row(layout)
    count = label(footer, '')
    footer.addStretch()
    page, filtered = [], []
    offset = 0

    def current():
        i = view.currentRow()
        if 0 <= i < len(page) and view.selectionModel().isRowSelected(i):
            return page[i]

    def selection():
        p = current()
        test.setEnabled(bool(p and p.snapshot))
        portability.setEnabled(bool(p and p.snapshot))
        restore.setEnabled(bool(p and p.snapshot and p.status != 'Failed'))
        if not p:
            info.clear()
            return
        lines = [p.source, *p.notes]
        if p.snapshot:
            lines.append(p.snapshot.index.name)
            if p.trial:
                lines.append(f'{p.trial.tested:%Y-%m-%d %H:%M} UTC · {p.trial.message}')
            else:
                lines.append('Hashes verified. Test this recovery point before relying on it.')
        info.setPlainText('\n'.join(lines))

    def render(start, position=0):
        nonlocal offset
        offset = start
        page[:] = filtered[start:start+PAGE]
        fill(view, [(p.name, p.snapshot.created.strftime('%Y-%m-%d  %H:%M') if p.snapshot and p.snapshot.created else '—',
                     size_text(p.snapshot.size) if p.snapshot else '—', p.coverage, p.status) for p in page])
        if page:
            view.selectRow(position)
        selection()
        previous.setEnabled(start > 0)
        following.setEnabled(start+len(page) < len(filtered))
        count.setText(f'{start+bool(page)}–{start+len(page)} of {len(filtered):,}')

    def refresh():
        nonlocal focus
        term = search.text().strip().casefold()
        filtered[:] = [p for p in projects if (not coverage.currentIndex() or p.coverage == coverage.currentText())
                       and (not results.currentIndex() or p.status == results.currentText())
                       and term in ' '.join([p.source, *p.notes, p.trial.message if p.trial else '']).casefold()]
        i = next((i for i,p in enumerate(filtered) if p.source == focus), 0) if focus else 0
        focus = None
        render(i-i%PAGE, i%PAGE)

    def drill(single):
        targets = [current()] if single else available
        run_test(w,box,review,targets,single,
                 lambda report: show(w, report, targets[0].source if single else None))

    previous = w.button(footer, 'Previous', lambda: render(offset-PAGE))
    following = w.button(footer, 'Next', lambda: render(offset+PAGE))
    test = w.button(footer, 'Test selected', lambda: drill(True), 'primary')
    batch = w.button(footer, 'Test all available', lambda: drill(False))
    batch.setEnabled(bool(available))
    restore = w.button(footer, 'Restore copy', lambda: actions.restore_selected(w, box, current().snapshot.index))
    w.button(footer, 'Close', box.reject)
    timer = QTimer(box)
    timer.setSingleShot(True)
    timer.timeout.connect(refresh)
    search.textChanged.connect(lambda: timer.start(150))
    coverage.currentIndexChanged.connect(refresh)
    results.currentIndexChanged.connect(refresh)
    view.itemSelectionChanged.connect(selection)
    refresh()
    box.exec()


def run_test(w,box,review,targets,single,done):
    target = actions.destination(box, 'Choose private scratch storage outside the vault and projects')
    if not target:
        return
    message = targets[0].source if single else f'All {len(targets)} available projects across every page and filter'
    largest = size_text(max(p.snapshot.size for p in targets))
    if not w.confirm('Run temporary restore test?',
                     f'{message}\nVault · {review.vault}\nTemporary storage · {target}\n'
                     f'Largest restore · {largest} plus filesystem overhead.\n\n'
                     'This writes private files and possible secrets without added encryption, one project at a time. '
                     'Temporary copies are removed after testing. A crash may leave files behind. Use trusted storage.'):
        return
    index = targets[0].snapshot.index if single else None
    box.accept()
    w.job('Test project recovery', lambda p,c: engine.rehearse(review, target, p, c, selected=index),
          done, True)
