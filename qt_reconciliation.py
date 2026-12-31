"""Opt-in Git review from development discovery."""
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QLineEdit,
                               QPlainTextEdit, QVBoxLayout)
from qt_tools import combo, fill, label, row, search_shortcut, table
from github_reconciliation import reconcile


def options(parent):
    box = QDialog(parent)
    box.setWindowTitle('GitHub reconciliation')
    box.resize(540, 280)
    layout = QVBoxLayout(box)
    label(layout, 'READ ONLY   /   05.02', 'eyebrow')
    label(layout, 'Check all discovered projects, including hidden search results. '
          'Git status can invoke configured filters. Only run on trusted folders and linked worktrees.')
    trust = QCheckBox('I trust these checkouts and their Git configuration')
    live = QCheckBox('Check owned repositories on GitHub.com with gh')
    layout.addWidget(trust)
    layout.addWidget(live)
    label(layout, 'Default uses cached origin refs, which can be stale. Live mode uses the signed-in '
          'GitHub CLI to request repository names and branch tips. No fetch, push or upload of files.')
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    ok = buttons.button(QDialogButtonBox.Ok)
    ok.setText('Compare')
    ok.setEnabled(False)
    trust.toggled.connect(ok.setEnabled)
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    if box.exec() == QDialog.Accepted:
        return live.isChecked()


def launch(w, inventory, live):
    w.job('GitHub reconciliation',
          lambda progress, cancel: reconcile(inventory, progress, cancel, live=live),
          lambda rows: show(w, inventory, rows, live), True)


def show(w, inventory, rows, live):
    box = QDialog(w)
    box.setWindowTitle('GitHub reconciliation')
    box.resize(min(w.width(), 1100), min(w.height(), 740))
    layout = QVBoxLayout(box)
    label(layout, 'GITHUB   /   ' + ('LIVE SNAPSHOT · OWNED REPOSITORIES' if live
                                     else 'OFFLINE · CACHED ORIGIN REFS MAY BE STALE'), 'eyebrow')
    label(layout, str(inventory.root) + ('   ·   Partial discovery' if inventory.truncated else ''))
    label(layout, f'{len(rows):,} results   ·   {sum(r.work == "Changes" for r in rows):,} with changes'
          f'   ·   Shared origins · {len({r.repo for r in rows if r.copies > 1}):,}'
          f'   ·   {sum(r.state.endswith("failed") or r.work == "Check failed" for r in rows):,} failed checks')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search path, repository or branch')
    search_shortcut(search)
    bar.addWidget(search, 1)
    kinds = combo(bar, ['All results', 'Working changes', 'Shared origins', 'Failed checks']
                  + sorted({r.state for r in rows}))
    view = table(layout, ['Local folder', 'GitHub origin', 'Branch review', 'Worktree', 'Copies'])
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    detail.setMaximumHeight(110)
    layout.addWidget(detail)
    footer = row(layout)
    count = label(footer, '')
    footer.addStretch()
    matches, page = [], []
    offset = 0

    def selection():
        i = view.currentRow()
        if 0 <= i < len(page):
            r = page[i]
            detail.setPlainText('\n'.join([str(r.path or r.repo), *r.details]))
        else:
            detail.clear()

    def render(start):
        nonlocal offset
        offset = start
        page[:] = matches[start:start+100]
        fill(view, [(r.path.name if r.path else '—', r.repo or '—', r.state,
                     r.work, r.copies or '—') for r in page])
        if page:
            view.selectRow(0)
        selection()
        previous.setEnabled(start > 0)
        following.setEnabled(start + len(page) < len(matches))
        count.setText(f'{start + bool(page)}–{start + len(page)} of {len(matches):,}')

    def refresh():
        term = search.text().casefold()
        kind = kinds.currentText()
        matches[:] = [r for r in rows if (kind in ('All results', r.state)
                      or (kind == 'Working changes' and r.work == 'Changes')
                      or (kind == 'Shared origins' and r.copies > 1)
                      or (kind == 'Failed checks' and (r.state.endswith('failed') or r.work == 'Check failed')))
                      and term in f'{r.path} {r.repo} {r.details}'.casefold()]
        render(0)

    previous = w.button(footer, 'Previous', lambda: render(offset-100))
    following = w.button(footer, 'Next', lambda: render(offset+100))
    w.button(footer, 'Close', box.reject)
    label(layout, 'Same-name branches only. Ignored files and submodule changes are excluded. '
          'Shared origins and matching tips do not establish a complete backup.')
    search.textChanged.connect(refresh)
    kinds.currentIndexChanged.connect(refresh)
    view.itemSelectionChanged.connect(selection)
    refresh()
    box.exec()
