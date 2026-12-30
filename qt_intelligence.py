"""Review local project relationships without changing any files."""
from datetime import datetime
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout
from qt_tools import combo, fill, label, row, search_shortcut, table
from project_intelligence import analyze

PAGE = 100


def launch(w, root):
    w.job('Project intelligence', lambda progress, cancel: analyze(root, progress, cancel),
          lambda report: show(w, report), True)


def date(item):
    if item.latest is None:
        return '—'
    try:
        return datetime.fromtimestamp(item.latest).strftime('%Y-%m-%d')
    except (OSError, OverflowError, ValueError):
        return 'Out of range'


def describe(item):
    lines = [str(item.path)]
    if item.parent:
        lines.append(f'Nested in · {item.parent}')
    lines.extend(sorted(item.warnings))
    if item.matches:
        lines.extend(f'Matching source tree · {path}' for path in item.matches[:11] if path != item.path)
        if len(item.matches) > 11:
            lines.append(f'{len(item.matches)} projects in this group')
    lines.extend(f'{n} shared source fingerprints · {other}' for other, n in item.related)
    if item.dependencies:
        lines.append('Declared packages')
        lines.extend(sorted(item.dependencies))
    return '\n'.join(lines)


def show(w, report):
    box = QDialog(w)
    box.setWindowTitle('Project intelligence')
    box.resize(min(w.width(), 1100), min(w.height(), 740))
    layout = QVBoxLayout(box)
    label(layout, 'STORAGE   /   PROJECT INTELLIGENCE', 'eyebrow')
    label(layout, report.root)
    rows = report.profiles
    label(layout, f'{len(rows):,} projects   ·   {sum(bool(p.matches) for p in rows)} with matching trees'
          f'   ·   {sum(bool(p.related) for p in rows)} with overlaps'
          f'   ·   {sum(p.activity == "Dormant" for p in rows)} dormant'
          f'   ·   {sum(bool(p.warnings) or p.activity == "Incomplete" for p in rows)} to review')
    if report.partial:
        label(layout, 'Partial discovery. Incomplete projects excluded from comparisons. Try a smaller, accessible folder.')
    if report.skipped:
        label(layout, '   ·   '.join(f'{k} {n:,}' for k, n in report.skipped))
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search folder or dependency')
    search_shortcut(search)
    bar.addWidget(search, 1)
    filters = {'All projects': lambda p: True, 'Matching trees': lambda p: p.matches,
               'Source overlap': lambda p: p.related, 'Declared packages': lambda p: p.dependencies,
               'Nested projects': lambda p: p.parent, 'Review': lambda p: p.warnings or p.activity == 'Incomplete'}
    kinds = combo(bar, list(filters) + sorted({p.activity for p in rows}))
    view = table(layout, ['Project', 'Source files', 'Latest change', 'Activity', 'Packages', 'Other matches'])
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    detail.setMaximumHeight(150)
    layout.addWidget(detail)
    footer = row(layout)
    count = label(footer, '')
    footer.addStretch()
    matches, page = [], []
    offset = 0

    def selection():
        i = view.currentRow()
        detail.setPlainText(describe(page[i]) if 0 <= i < len(page) else '')

    def render(start):
        nonlocal offset
        offset = start
        page[:] = matches[start:start + PAGE]
        fill(view, [(p.path.name or str(p.path), p.files, date(p), p.activity,
                     len(p.dependencies) or '—', len(p.matches)-1 if p.matches else '—') for p in page])
        if page:
            view.selectRow(0)
        selection()
        previous.setEnabled(start > 0)
        following.setEnabled(start + PAGE < len(matches))
        count.setText(f'{start + bool(page)}–{start + len(page)} of {len(matches):,}')

    def refresh():
        term = search.text().casefold()
        kind = kinds.currentText()
        include = filters.get(kind, lambda p: p.activity == kind)
        matches[:] = [p for p in rows if include(p) and (term in str(p.path).casefold()
                      or any(term in dep.casefold() for dep in p.dependencies))]
        render(0)

    previous = w.button(footer, 'Previous', lambda: render(offset-PAGE))
    following = w.button(footer, 'Next', lambda: render(offset+PAGE))
    w.button(footer, 'Close', box.reject)
    label(layout, 'Dormant means 180+ days since the latest observed edit. Matches cover recognized '
          'source and manifests only. Review assets, nested projects and Git history separately.')
    search.textChanged.connect(refresh)
    kinds.currentIndexChanged.connect(refresh)
    view.itemSelectionChanged.connect(selection)
    refresh()
    box.exec()
