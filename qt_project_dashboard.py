"""Development overview and evidence for a single workspace."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QLineEdit,
                               QPlainTextEdit, QVBoxLayout)
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
from qt_intelligence import date, describe
from project_dashboard import Options, build, languages, matches

PAGE = 100


def options(parent, root, archives):
    box = QDialog(parent)
    box.setWindowTitle('Dashboard checks')
    box.resize(560, 360)
    layout = QVBoxLayout(box)
    label(layout, 'DEVELOPMENT   /   05.04', 'eyebrow')
    label(layout, root)
    label(layout, 'Discovery reads names and metadata. Select extra checks for the entire folder.')
    content = QCheckBox('Read local source and manifests for activity, packages and overlap')
    git = QCheckBox('I trust these checkouts and want local Git status and cached refs')
    live = QCheckBox('Request owned repositories and branch tips from GitHub.com via gh')
    live.setEnabled(False)

    def trust(checked):
        live.setEnabled(checked)
        if not checked:
            live.setChecked(False)

    git.toggled.connect(trust)
    for option in (content, git, live):
        layout.addWidget(option)
    label(layout, 'Git can invoke configured filters and access linked worktrees. '
          'Live checks use the signed-in GitHub CLI. No automatic fetch, push or cleanup.')
    if archives:
        label(layout, 'ZIP names included. Archive contents excluded from source comparison.')
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('Open dashboard')
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    if box.exec() == QDialog.Accepted:
        return Options(archives, content.isChecked(), git.isChecked(), live.isChecked())


def launch(w, root, settings):
    w.job('Project dashboard',
          lambda progress, cancel: build(root, settings, progress, cancel),
          lambda result: show(w, result), True)


def details(entry):
    p, profile, f = entry.project, entry.profile, entry.finding
    if not p:
        return f'{f.repo}\nNo matching origin seen in this scan. Check skipped folders and alternate remotes.'
    lines = [str(p.path), '   ·   '.join((p.kind, *p.evidence[:6]))]
    if p.languages:
        lines.append('   ·   '.join(f'{name} {n:,}' for name, n in p.languages))
    if f:
        lines.append(f'{f.repo or f.state}   ·   Worktree · {f.work}')
        if f.copies > 1:
            lines.append(f'{f.copies} paths share this origin')
        lines.extend(f.details)
    if profile:
        lines.append(f'Latest source or manifest change · {date(profile)}')
        lines.extend(describe(profile).splitlines()[1:])
    elif p.parent:
        lines.append(f'Nested in · {p.parent}')
    return '\n'.join(lines)


def show(w, dashboard):
    import qt_project_portability as mobility
    box = QDialog(w)
    box.setWindowTitle('Development project dashboard')
    box.resize(min(w.width(), 1160), min(w.height(), 800))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 14, 18, 14)
    inventory = dashboard.inventory
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.04', 'eyebrow')
    heading = row(layout)
    label(heading, 'Project dashboard', 'title')
    heading.addStretch()
    label(heading, dashboard.source).setWordWrap(False)
    scope = 'Local analysis enabled' if dashboard.settings.intelligence else 'Source unchecked'
    label(layout, f'{inventory.root}   ·   {inventory.folders:,} folders   ·   {scope}')
    if dashboard.warning:
        label(layout, dashboard.warning, 'guide')
    if inventory.truncated:
        label(layout, 'Partial discovery · scan a smaller folder to check coverage.', 'guide')
    if inventory.skipped:
        label(layout, '   ·   '.join(f'{k} {n:,}' for k, n in inventory.skipped))
    cards = row(layout)
    values = []
    for title in ('LOCAL PROJECTS', 'LOCAL EDITS', 'RELATED', 'DORMANT'):
        card = panel(cards)
        label(card, title, 'eyebrow')
        values.append(label(card, '—', 'metric'))
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search folder, repository, branch, marker or package')
    search_shortcut(search)
    bar.addWidget(search, 1)
    groups = combo(bar, ['All results', 'Needs review', 'Local edits', 'Check commits', 'Related',
                         'Recent', 'Quiet', 'Dormant',
                         'Coverage gaps', 'No Git marker', 'No checkout seen'])
    lang = combo(bar, ['All languages', *sorted(languages(dashboard.entries))])
    summary = label(layout, '')
    view = table(layout, ['Project', 'Review', 'Main language', 'Files', 'Branch evidence', 'Activity'],
                 'No projects match these filters.')
    evidence = QPlainTextEdit()
    evidence.setReadOnly(True)
    evidence.setMaximumHeight(140)
    evidence.setAccessibleName('Selected project evidence')
    layout.addWidget(evidence)
    footer = row(layout)
    count = label(footer, '')
    footer.addStretch()
    filtered, page = [], []
    offset = 0

    def selection():
        i = view.currentRow()
        project = page[i].project if 0 <= i < len(page) and view.selectionModel().isRowSelected(i) else None
        portability.setEnabled(bool(project and project.kind != 'ZIP candidate'))
        evidence.setPlainText(details(page[i]) if 0 <= i < len(page) else '')

    def render(start):
        nonlocal offset
        offset = start
        page[:] = filtered[start:start + PAGE]
        records = []
        for entry in page:
            p, f = entry.project, entry.finding
            records.append((entry.title, entry.review,
                            p.languages[0][0] if p and p.languages else '—',
                            p.files if p else '—', f.state if f else 'Unchecked', entry.activity))
        fill(view, records)
        if page:
            view.selectRow(0)
        selection()
        previous.setEnabled(offset > 0)
        following.setEnabled(offset + PAGE < len(filtered))
        count.setText(f'{start + bool(page)}–{start + len(page)} of {len(filtered):,}')

    def refresh():
        term = search.text().strip().casefold()
        group = groups.currentText()
        language = lang.currentText() if lang.currentIndex() else ''
        filtered[:] = [e for e in dashboard.entries if matches(e, group, language, term)]
        local = [e for e in filtered if e.project and e.project.kind != 'ZIP candidate']
        checked = sum(bool(e.finding and e.finding.work in ('Changes', 'No changes seen')) for e in local)
        content = dashboard.settings.intelligence
        metrics = [len(local), sum(e.changes for e in local) if checked else None,
                   sum(e.related for e in local) if content or dashboard.settings.git and not dashboard.warning else None,
                   sum(e.activity == 'Dormant' for e in local) if content else None]
        for node, n in zip(values, metrics):
            node.setText('—' if n is None else f'{n:,}')
        if checked:
            values[1].setText(f'{metrics[1]:,} / {checked:,} checked')
        counts = languages(local)
        top = '   ·   '.join(f'{name} {n:,}' for name, n in counts.most_common(5))
        summary.setText(f'{sum(counts.values()):,} local source files' + ('   /   '+top if top else ''))
        render(0)

    def rescan():
        settings = options(box, inventory.root, dashboard.settings.archives)
        if settings is not None:
            box.accept()
            launch(w, inventory.root, settings)

    def track():
        import qt_project_registry
        qt_project_registry.track(w, box, inventory.root)

    def risk_review():
        import qt_project_risk
        refresh()
        qt_project_risk.dashboard_review(w, box, dashboard, filtered)

    portability = w.button(heading, 'Portability', lambda: mobility.launch(w, box, page[view.currentRow()].project.path))
    w.button(heading, 'Risk assessment', risk_review, 'primary')
    w.button(footer, 'Track folder', track)
    previous = w.button(footer, 'Previous', lambda: render(offset - PAGE))
    following = w.button(footer, 'Next', lambda: render(offset + PAGE))
    w.button(footer, 'Change checks', rescan)
    w.button(footer, 'Close', box.reject)
    label(layout, 'Counts follow filters. ZIPs and remote rows are excluded. Matching tips or source files '
          'cannot verify a complete backup.')
    delay = QTimer(box)
    delay.setSingleShot(True)
    delay.timeout.connect(refresh)
    search.textChanged.connect(lambda: delay.start(150))
    groups.currentIndexChanged.connect(refresh)
    lang.currentIndexChanged.connect(refresh)
    view.itemSelectionChanged.connect(selection)
    refresh()
    box.exec()
