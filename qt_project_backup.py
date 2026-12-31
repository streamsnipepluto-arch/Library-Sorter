"""Explicit preview, approval and independent restore through the desktop job runner."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox, QPlainTextEdit, QVBoxLayout

from duplicates import size_text
import project_backup as engine
from qt_tools import label, panel, row


def eligible(item):
    return Path(item.location).is_absolute() and not any(
        s.reason in ('Missing at last scan', 'No checkout seen', 'Archive unchecked')
        or s.reason.startswith('Folder · ') for s in item.signals)


def close_reviews(w, box):
    while isinstance(box, QDialog) and box is not w:
        parent = box.parentWidget()
        box.accept()
        box = parent


def destination(box, title):
    return QFileDialog.getExistingDirectory(box, title, '',
                                            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)


def choose(w, box, item):
    if not eligible(item):
        return
    target = destination(box, 'Choose private backup storage outside the project')
    if target:
        close_reviews(w, box)
        w.job('Preview project backup', lambda p, c: engine.preview(item.location, target, p, c),
              lambda plan: review(w, plan), True)


def receipt(w, title, path):
    msg = QMessageBox(QMessageBox.Information, title, '', QMessageBox.Ok, w)
    msg.setTextFormat(Qt.PlainText)
    msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
    msg.setText(f'{path}\n\nKeep the entire backup folder together. Test a restore from Storage → '
                'Project registry → Restore snapshot before cleanup.')
    msg.exec()


def review(w, plan, *, completed=None):
    box = QDialog(w)
    box.setWindowTitle('Project backup preview')
    box.resize(min(w.width(), 960), min(w.height(), 720))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20, 16, 20, 16)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.09', 'eyebrow')
    label(layout, 'Project backup preview', 'title')
    label(layout, f'Project   ·   {plan.source}')
    label(layout, f'Backup   ·   {plan.destination/engine.VAULT}')
    cards = row(layout)
    for title, value in [('FILES', f'{len(plan.files):,}'), ('PROJECT SIZE', size_text(plan.total)),
                         ('NEW CONTENT', size_text(plan.additional)), ('AVAILABLE', size_text(plan.free))]:
        card = panel(cards)
        label(card, title, 'eyebrow')
        label(card, value, 'metric')
    if plan.identities[0][1] == plan.identities[1][1]:
        label(layout, 'Same volume. A drive failure could destroy both copies. Choose independent storage.', 'guide')
    label(layout, 'Includes all regular files under the selected folder, including ignored files, .git and possible '
          'secrets. No encryption is added. External Git data and files outside this folder are excluded.')
    label(layout, 'New content excludes index and filesystem overhead. Reused bytes are checked by SHA-256.')
    listing = QPlainTextEdit()
    listing.setReadOnly(True)
    listing.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
    listing.setAccessibleName('Snapshot file preview')
    listing.setLineWrapMode(QPlainTextEdit.NoWrap)
    layout.addWidget(listing, 1)
    footer = row(layout)
    caption = label(footer, '')
    footer.addStretch()
    first = {}
    for f in plan.files:
        first.setdefault(f.digest, f.name)
    offset = 0

    def render(start):
        nonlocal offset
        offset = start
        lines = []
        for f in plan.files[start:start+250]:
            action = 'New' if f.digest in plan.new else 'Reuse'
            if first[f.digest] != f.name:
                action = 'Shared'
            lines.append(f'{action:<8}{size_text(f.size):>12}     {f.name}')
        listing.setPlainText('\n'.join(lines))
        caption.setText(f'{start+1:,}–{start+len(lines):,} of {len(plan.files):,}')
        previous.setEnabled(start > 0)
        following.setEnabled(start+len(lines) < len(plan.files))

    def approve():
        if w.confirm('Create project snapshot?', f'Copy {plan.source} to {plan.destination/engine.VAULT}?\n'
                     'This includes private files without added encryption. Keep the originals.'):
            box.accept()
            w.job('Create project snapshot', lambda p, c: engine.create(plan, p, c),
                  lambda path: completed(path) if completed else receipt(w, 'Snapshot verified', path), True)

    previous = w.button(footer, 'Previous', lambda: render(offset-250))
    following = w.button(footer, 'Next', lambda: render(offset+250))
    w.button(footer, 'Cancel', box.reject)
    import qt_project_schedule
    recurring = w.button(footer, 'Schedule…', lambda: qt_project_schedule.enroll(w, box, plan))
    create = w.button(footer, 'Create snapshot', approve, 'primary')
    if plan.free < plan.additional + len(engine.manifest(plan)):
        create.setEnabled(False)
        recurring.setEnabled(False)
        label(layout, 'Insufficient space. Select another destination.', 'guide')
    render(0)
    box.exec()


def recover(w, box):
    index, _ = QFileDialog.getOpenFileName(box, 'Choose a trusted project snapshot', '', 'Snapshot (*.json)')
    if index:
        restore_selected(w, box, index)


def restore_selected(w, box, index):
    target = destination(box, 'Choose a parent for a new recovered project folder')
    if target and w.confirm('Restore trusted snapshot?', f'{index}\n\nCreate a separate verified folder in {target}? '
                            'Only restore your own trusted data. Inspect Git settings before opening the project.'):
        close_reviews(w, box)
        w.job('Restore project snapshot', lambda p, c: engine.restore(index, target, p, c),
              lambda path: receipt(w, 'Restored files verified', path), True)
