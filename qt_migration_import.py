"""Inspect a private migration package before creating an isolated project folder."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QLineEdit, QMessageBox, QVBoxLayout

from duplicates import size_text
import migration_import as engine
from qt_project_backup import destination
from qt_tools import label, panel, row, table, fill, search_shortcut

PAGE = 100


def launch(w, parent=None, archive=None):
    owner = parent or w
    if archive is None:
        filename, _ = QFileDialog.getOpenFileName(owner, 'Inspect a Library Sorter package', '',
                                                 'Migration ZIP (*.zip)', options=QFileDialog.DontResolveSymlinks)
        if not filename:
            return
        archive = Path(filename)
    folder = destination(owner, 'Choose a parent folder for a new project')
    if not folder:
        return
    name, ok = QInputDialog.getText(owner, 'Import migration package', 'New project folder name',
                                    text='Imported project')
    if not ok:
        return
    if parent:
        parent.accept()
    w.job('Inspect migration ZIP', lambda p,c: engine.preview(archive, folder, name, p, c),
          lambda plan: show(w, plan), True)


def check(w, box, plan):
    tools = engine.compatibility.resolve(plan.report, plan.target.parent)
    paths = '\n'.join(f'{name}  ·  {path}' for name,(path,_) in tools.items())
    if paths and not w.confirm('Trust these installed tools?',
            'Run version checks on this PC? Continue only if you trust every executable listed.\n\n'+paths):
        return
    box.accept()
    w.job('Check receiving PC', lambda p,c: engine.compatibility.assess(plan.report, plan.target.parent, tools, p, c),
          lambda result: show(w, plan, result), True)


def receipt(w, path):
    msg = QMessageBox(QMessageBox.Information, 'Project imported', '', QMessageBox.Ok, w)
    msg.setTextFormat(Qt.PlainText)
    msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
    msg.setText(f'{path}\n\nSource files verified. Keep the ZIP for its guides and the original for history. '
                'Review scripts and settings before installing dependencies or opening the project in an IDE.')
    msg.exec()


def show(w, plan, result=None):
    box = QDialog(w)
    box.setWindowTitle('Migration import')
    box.resize(min(w.width(), 1100), min(w.height(), 800))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20, 16, 20, 16)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.17', 'eyebrow')
    heading = row(layout)
    label(heading, 'Import project', 'title').setWordWrap(False)
    heading.addStretch()
    label(heading, 'CHECKSUMS VERIFIED', 'eyebrow').setWordWrap(False)
    label(layout, f'Package    ·    {plan.archive.name}')
    label(layout, f'New folder    ·    {plan.target}')
    free = result.free if result else plan.free
    required = plan.report.snapshot_bytes
    reason = 'Name in use' if plan.conflict else 'Low space' if free < required else 'Available'
    cards = row(layout)
    for title, value in [('SOURCE FILES', f'{len(plan.files):,}'), ('PROJECT SIZE', size_text(required)),
                         ('FREE SPACE', size_text(free)), ('DESTINATION', reason)]:
        card = panel(cards)
        label(card, title, 'eyebrow')
        label(card, value, 'metric')
    if not plan.ready or free < required:
        label(layout, 'Choose a different folder or name. Existing projects will never be merged or replaced.')
    columns = row(layout)
    left, right = panel(columns, 3), panel(columns, 2)
    label(left, 'FILES TO IMPORT', 'eyebrow')
    search = QLineEdit()
    search.setPlaceholderText('Search relative paths')
    search_shortcut(search)
    left.addWidget(search)
    view = table(left, ['Project path', 'Size'])
    bar = row(left)
    count = label(bar, '')
    bar.addStretch()
    offset = 0

    def render(start=0):
        nonlocal offset
        offset = start
        query = search.text().casefold()
        rows = [item for item in plan.files if query in item[0].casefold()]
        page = rows[start:start+PAGE]
        fill(view, [(path, size_text(size)) for path,size,_ in page])
        count.setText(f'{start+bool(page)}–{start+len(page)} of {len(rows):,}')
        previous.setEnabled(start > 0)
        following.setEnabled(start+PAGE < len(rows))

    previous = w.button(bar, 'Previous', lambda: render(offset-PAGE))
    following = w.button(bar, 'Next', lambda: render(offset+PAGE))
    search.textChanged.connect(lambda _: render())
    render()
    label(right, 'RECEIVING PC', 'eyebrow')
    label(right, result.status if result else 'Version checks optional')
    checks = table(right, ['Requirement', 'Result'])
    if result:
        fill(checks, [(f'{c.name} {c.required}', c.state) for c in result.checks])
        detail = label(right, '')

        def selection():
            i = checks.currentRow()
            if i >= 0:
                c = result.checks[i]
                detail.setText(c.observed+'  ·  '+c.advice)

        checks.itemSelectionChanged.connect(selection)
        checks.selectRow(0)
        selection()
    else:
        fill(checks, [(f'{name} {spec}'.strip(), 'Unchecked')
                      for name, spec in engine.compatibility.requirements(plan.report)])
        label(right, 'Review local tool versions before attempting a build.')
    w.button(right, 'Check this PC', lambda: check(w, box, plan))
    label(layout, 'Import copies all listed source files. Checksums detect damage but cannot identify the sender. '
          'No scripts will run during import.')
    footer = row(layout)

    def restore():
        status = result.status if result else 'Unchecked'
        if not w.confirm('Import trusted source files?',
                f'Create {plan.target} with all {len(plan.files):,} files?\n\n'
                f'Build compatibility · {status}. Only proceed if you trust the package origin. '
                'The guides stay in the ZIP.'):
            return
        box.accept()
        w.job('Restore migration package',lambda p,c: engine.restore(plan,p,c),
              lambda path: receipt(w,path),True)

    w.button(footer, 'Change destination', lambda: launch(w, box, plan.archive))
    footer.addStretch()
    button = w.button(footer, 'Import copy', restore, 'primary')
    button.setEnabled(plan.ready and free >= required)
    w.button(footer, 'Cancel', box.reject)
    box.exec()
