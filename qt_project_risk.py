"""A read-only review of existing evidence, without further scans or Git calls."""
from collections import Counter

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import project_risk as risk
import qt_project_protection as protection

PAGE = 100


def dashboard_review(w, parent, dashboard, entries):
    show(w, parent, risk.from_dashboard(dashboard, entries), dashboard.source, dashboard.warning)


def registry_review(w, parent, projects, paths, status, alerts):
    show(w, parent, risk.from_registry(projects, paths, status, alerts),
         'Saved registry · metadata only')


def show(w, parent, rows, source, warning=''):
    box = QDialog(parent)
    box.setWindowTitle('Development project risk assessment')
    box.resize(min(w.width(), 1130), min(w.height(), 780))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 14, 18, 14)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.07', 'eyebrow')
    heading = row(layout)
    label(heading, 'Project risk assessment', 'title')
    heading.addStretch()
    label(heading, source).setWordWrap(False)
    label(layout, f'{len(rows):,} results from the current selection. Review priority uses the strongest signal per project.')
    if warning:
        label(layout, warning, 'guide')
    cards = row(layout)
    metrics = []
    for level in risk.LEVELS:
        card = panel(cards)
        label(card, level.upper(), 'eyebrow')
        metrics.append(label(card, '0', 'metric'))
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search path, repository, branch or finding')
    search_shortcut(search)
    bar.addWidget(search, 1)
    priorities = combo(bar, ['All priorities', *risk.LEVELS])
    reasons = combo(bar, ['All findings', *sorted({s.reason for item in rows for s in item.signals})])
    view = table(layout, ['Project', 'Priority', 'Top finding', 'Evidence', 'Findings'],
                 'No results in this selection. Check filters in the previous window.')
    label(layout, 'RECOMMENDED REVIEW', 'eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    detail.setAccessibleName('Reasons and recommended actions')
    detail.setMaximumHeight(176)
    layout.addWidget(detail)
    footer = row(layout)
    count = label(footer, '')
    footer.addStretch()
    filtered, page = [], []
    offset = 0

    def selection():
        i = view.currentRow()
        planner.setEnabled(0 <= i < len(page))
        if not 0 <= i < len(page):
            detail.clear()
            return
        item = page[i]
        lines = [item.location]
        lines.extend(f'{s.reason}  ·  {s.action}' for s in item.signals)
        lines.extend(item.details)
        detail.setPlainText('\n'.join(lines))

    def render(start):
        nonlocal offset
        offset = start
        page[:] = filtered[start:start+PAGE]
        fill(view, [(r.name, risk.LEVELS[r.level], r.signals[0].reason, r.evidence,
                     len(r.signals)) for r in page])
        if page:
            view.selectRow(0)
        selection()
        previous.setEnabled(start > 0)
        following.setEnabled(start+len(page) < len(filtered))
        count.setText(f'{start + bool(page)}–{start+len(page)} of {len(filtered):,}')

    def refresh():
        term = search.text().strip().casefold()
        level = priorities.currentIndex()-1
        reason = reasons.currentText() if reasons.currentIndex() else ''
        filtered[:] = [r for r in rows if (level < 0 or r.level == level)
                       and (not reason or any(s.reason == reason for s in r.signals))
                       and r.contains(term)]
        counts = Counter(r.level for r in filtered)
        for i, metric in enumerate(metrics):
            metric.setText(f'{counts[i]:,}')
        render(0)

    def open_plan():
        i = view.currentRow()
        if 0 <= i < len(page):
            protection.show(w, box, tuple(filtered), offset+i, source)

    planner = w.button(footer, 'Protection plan', open_plan)
    previous = w.button(footer, 'Previous', lambda: render(offset-PAGE))
    following = w.button(footer, 'Next', lambda: render(offset+PAGE))
    w.button(footer, 'Close', box.reject)
    label(layout, 'Read-only snapshot. Matching branch tips do not verify a complete backup. '
          'No files or review states are changed.')
    timer = QTimer(box)
    timer.setSingleShot(True)
    timer.timeout.connect(refresh)
    search.textChanged.connect(lambda: timer.start(150))
    priorities.currentIndexChanged.connect(refresh)
    reasons.currentIndexChanged.connect(refresh)
    view.itemSelectionChanged.connect(selection)
    refresh()
    box.exec()
