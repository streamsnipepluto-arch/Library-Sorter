"""Review the frozen file list before explicitly building a private migration ZIP."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLineEdit, QMessageBox, QVBoxLayout
from duplicates import size_text
from qt_project_backup import destination
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import migration_package as engine

PAGE = 100


def launch(w, parent, report):
    if not w.confirm('Preview migration package?', 'Read and hash eligible project files locally? '
                     'Review the proposed contents before creating a ZIP.'):
        return
    parent.accept()
    w.job('Review migration files', lambda p,c: engine.preview(report, p, c),
          lambda plan: show(w, plan), True)


def receipt(w, path):
    msg = QMessageBox(QMessageBox.Information, 'Package verified', '', QMessageBox.Ok, w)
    msg.setTextFormat(Qt.PlainText)
    msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
    msg.setText(f'{path}\n\nAll ZIP entries passed readback. Keep this unencrypted archive private. '
                'Read RESTORE.txt before testing a separate copy.')
    msg.exec()


def show(w, plan, *, completed=None):
    box = QDialog(w)
    box.setWindowTitle('Migration package')
    box.resize(min(w.width(), 1100), min(w.height(), 790))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20, 16, 20, 16)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.16', 'eyebrow')
    heading = row(layout)
    label(heading, 'Migration package', 'title').setWordWrap(False)
    heading.addStretch()
    label(heading, 'PREVIEW   /   PRIVATE ZIP', 'eyebrow').setWordWrap(False)
    label(layout, f'{plan.report.origin}    ·    {plan.report.source}')
    cards = row(layout)
    metrics = []
    for name in ('INCLUDED FILES', 'SOURCE SIZE', 'EXCLUDED ITEMS', 'POSSIBLE CREDENTIALS'):
        card = panel(cards)
        label(card, name, 'eyebrow')
        metrics.append(label(card, '0', 'metric'))
    filters = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Find a file or folder')
    search_shortcut(search)
    filters.addWidget(search, 1)
    scope = combo(filters, ['All entries','Included','Excluded','Possible credential'])
    view = table(layout, ['Project path', 'Size', 'Package decision'])
    controls = row(layout)
    count = label(controls, '')
    controls.addStretch()
    label(layout, 'ZIP contents    ·    project/    ·    ENVIRONMENT.txt    ·    SHA256SUMS    ·    RESTORE.txt')
    label(layout, 'Review the entire selection. Filters only change the view. Excluded folders count once. '
          'Automatic screening can miss secrets. Keep a separate backup with history.')
    footer = row(layout)
    omitted = set()
    page = []
    offset = 0

    def decision(entry):
        return entry.reason or ('Excluded manually' if entry.name in omitted else 'Included')

    def current():
        i = view.currentRow()
        if 0 <= i < len(page) and view.selectionModel().isRowSelected(i):
            return page[i]

    def selection():
        item = current()
        toggle.setEnabled(bool(item and not item.reason))
        toggle.setText('Include file' if item and item.name in omitted else 'Exclude file')

    def render(start=0):
        nonlocal offset
        query = search.text().casefold()
        mode = scope.currentText()
        rows = []
        included = total = flagged = 0
        for item in plan.entries:
            state = decision(item)
            if state == 'Included':
                included += 1
                total += item.size
            flagged += state == 'Possible credential'
            if query in item.name.casefold() and (mode == 'All entries' or mode == state
                    or (mode == 'Excluded' and state != 'Included')):
                rows.append(item)
        for metric, value in zip(metrics, (f'{included:,}', size_text(total),
                                          f'{len(plan.entries)-included:,}', f'{flagged:,}')):
            metric.setText(value)
        offset = min(start, max(0, (len(rows)-1)//PAGE * PAGE))
        page[:] = rows[offset:offset+PAGE]
        fill(view, [(e.name, '—' if e.reason else size_text(e.size), decision(e)) for e in page])
        if page:
            view.selectRow(0)
        selection()
        previous.setEnabled(offset > 0)
        following.setEnabled(offset+PAGE < len(rows))
        count.setText(f'{offset+bool(page)}–{offset+len(page)} of {len(rows):,}')
        create.setEnabled(bool(included))

    def change():
        item = current()
        if item and not item.reason:
            omitted.symmetric_difference_update([item.name])
            render(offset)

    def build():
        folder = destination(box, 'Choose private storage outside the project and vault')
        if not folder or not w.confirm('Build migration ZIP?',
                f'Write {metrics[0].text()} files and three guides or checksum files to {folder}? '
                'This unencrypted package may contain private information. No files will be moved.'):
            return
        exclusions = frozenset(omitted)
        box.accept()
        w.job('Build and verify migration ZIP', lambda p,c: engine.build(plan, folder, exclusions, p, c),
              lambda path: completed(path) if completed else receipt(w, path), True)

    previous = w.button(controls, 'Previous', lambda: render(offset-PAGE))
    following = w.button(controls, 'Next', lambda: render(offset+PAGE))
    toggle = w.button(footer, 'Exclude file', change)
    footer.addStretch()
    create = w.button(footer, 'Build ZIP', build, 'primary')
    w.button(footer, 'Close', box.reject)
    view.itemSelectionChanged.connect(selection)
    scope.currentTextChanged.connect(lambda _: render())
    search.textChanged.connect(lambda _: render())
    render()
    box.exec()
