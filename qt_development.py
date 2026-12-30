"""Storage workspace entry point for the read-only code inventory."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QLineEdit, QVBoxLayout,
                                QDialogButtonBox, QCheckBox)
from development_discovery import discover
from qt_tools import label, row, table, fill, combo, search_shortcut

PAGE = 100


def launch(w):
    root = QFileDialog.getExistingDirectory(w, 'Choose a local code folder', '',
                                           QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)
    if not root:
        return
    box = QDialog(w)
    box.setWindowTitle('Development projects')
    layout = QVBoxLayout(box)
    label(layout, 'READ ONLY   /   05.01', 'eyebrow')
    label(layout, root)
    label(layout, 'Check folder and file names. No source code or Git configuration is read.')
    archives = QCheckBox('Also inspect ZIP entry names up to 16 MiB per archive')
    layout.addWidget(archives)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('Discover projects')
    def dashboard():
        import qt_project_dashboard
        settings = qt_project_dashboard.options(box, root, archives.isChecked())
        if settings is not None:
            box.reject()
            qt_project_dashboard.launch(w, root, settings)

    buttons.addButton('Project dashboard', QDialogButtonBox.ActionRole).clicked.connect(dashboard)
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    if box.exec() == QDialog.Accepted:
        enabled = archives.isChecked()
        w.job('Development discovery',
              lambda progress, cancel: discover(root, progress, cancel, archives=enabled),
              lambda result: show(w, result), True)


def show(w, result):
    box = QDialog(w)
    box.setWindowTitle('Development projects')
    box.resize(min(w.width(), 1100), min(w.height(), 740))
    layout = QVBoxLayout(box)
    label(layout, 'STORAGE   /   DEVELOPMENT PROJECTS', 'eyebrow')
    label(layout, result.root)
    summary = f'{result.folders:,} folders scanned   ·   {len(result.projects):,} candidates'
    if result.truncated:
        summary += '   ·   Partial scan. Choose a smaller folder.'
    label(layout, summary)
    if result.skipped:
        label(layout, '   ·   '.join(f'{k} {v:,}' for k, v in result.skipped))
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search path, language or marker')
    search_shortcut(search)
    bar.addWidget(search, 1)
    kinds = combo(bar, ['All candidates'] + sorted({p.kind for p in result.projects}))
    view = table(layout, ['Folder or ZIP', 'Type', 'Files', 'Main language'],
                 'No candidates match this selection.')
    detail = label(layout, '')
    detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
    footer = row(layout)
    count = label(footer, '')
    footer.addStretch()
    page = []
    matches = []
    offset = 0

    def selection():
        i = view.currentRow()
        if not 0 <= i < len(page):
            detail.clear()
            return
        p = page[i]
        lines = [str(p.path), ', '.join(p.evidence[:5])]
        if p.parent:
            lines.append(f'Parent project · {p.parent}')
        lines.append('   ·   '.join(f'{lang} {n:,}' for lang, n in p.languages))
        detail.setText('\n'.join(lines))

    def render(start):
        nonlocal offset
        offset = start
        page[:] = matches[offset:offset + PAGE]
        fill(view, [(p.path.name or str(p.path), p.kind, p.files,
                     p.languages[0][0] if p.languages else '—') for p in page])
        if page:
            view.selectRow(0)
        selection()
        previous.setEnabled(offset > 0)
        following.setEnabled(offset + PAGE < len(matches))
        count.setText(f'{offset + bool(page)}–{offset + len(page)} of {len(matches):,}')

    def refresh():
        term = search.text().casefold()
        matches[:] = [p for p in result.projects
                      if (not kinds.currentIndex() or kinds.currentText() == p.kind)
                      and term in f'{p.path} {p.languages} {p.evidence}'.casefold()]
        render(0)

    def compare():
        import qt_reconciliation
        live = qt_reconciliation.options(box)
        if live is not None:
            box.accept()
            qt_reconciliation.launch(w, result, live)

    def intelligence():
        import qt_intelligence
        if w.confirm('Project intelligence', 'Rescan the entire selected folder, including filtered projects? '
                     'This reads recognized source files and manifests locally to compare contents, '
                     'activity and dependencies. ZIPs stay closed.'):
            box.accept()
            qt_intelligence.launch(w, result.root)

    w.button(footer, 'Project intelligence', intelligence)
    w.button(footer, 'Reconcile GitHub', compare)
    previous = w.button(footer, 'Previous', lambda: render(offset - PAGE))
    following = w.button(footer, 'Next', lambda: render(offset + PAGE))
    w.button(footer, 'Close', box.reject)
    label(layout, 'File counts exclude nested projects. Git markers do not establish backup status.')
    search.textChanged.connect(refresh)
    kinds.currentIndexChanged.connect(refresh)
    view.itemSelectionChanged.connect(selection)
    refresh()
    box.exec()
