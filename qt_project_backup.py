"""Explicit preview, approval and independent restore through the desktop job runner."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QFileDialog, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout

from duplicates import size_text
import project_backup as engine
import qt_backup_settings as prefs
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


def destination(box, title, initial=''):
    return QFileDialog.getExistingDirectory(box, title, initial,
                                            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)


def scope(parent, source, previous=()):
    box = QDialog(parent)
    box.setWindowTitle('Backup scope')
    box.resize(610, 450)
    layout = QVBoxLayout(box)
    label(layout, 'Backup scope', 'title').setWordWrap(False)
    label(layout, str(source))
    workspace = engine.parent_workspace(Path(source))
    if workspace:
        label(layout, f'Nested project. This preview excludes the rest of {workspace}')
    mode = QComboBox()
    mode.addItems(['Full project', 'Source only'])
    layout.addWidget(mode)
    guidance = label(layout, '')
    checks = {}
    for name in engine.GENERATED:
        check = QCheckBox(name)
        check.setChecked(name in (previous or engine.GENERATED))
        checks[name] = check
        layout.addWidget(check)
    layout.addStretch()
    label(layout, 'Both modes include private files such as .env without encryption. Links outside skipped '
          'folders block creation. The preview reads files without copying them.')
    footer = row(layout)
    footer.addStretch()
    cancel = QPushButton('Cancel')
    cancel.clicked.connect(box.reject)
    footer.addWidget(cancel)
    run = QPushButton('Analyze files')
    run.clicked.connect(box.accept)
    footer.addWidget(run)

    def update():
        scoped = bool(mode.currentIndex())
        guidance.setText('Skip checked directories at any depth outside .git. They may contain unique files. '
                         'Review the exclusion report before creating a snapshot.' if scoped else
                         'Include all regular files, caches and build outputs. Choose Source only to omit '
                         'generated directories such as .next and node_modules.')
        for check in checks.values():
            check.setVisible(scoped)
            check.setEnabled(scoped)
        run.setEnabled(not scoped or any(c.isChecked() for c in checks.values()))

    for check in checks.values():
        check.toggled.connect(update)
    mode.currentIndexChanged.connect(update)
    mode.setCurrentIndex(int(bool(previous)))
    update()
    if not box.exec():
        return None
    return tuple(name for name, c in checks.items() if c.isEnabled() and c.isChecked())


def analyze(w, box, source, target, previous=()):
    rules = scope(box, source, previous)
    if rules is None:
        return
    close_reviews(w, box)
    w.job('Analyzing backup · no files copied',
          lambda p, c: engine.preview(source, target, p, c, exclusions=rules, diagnostic=True),
          lambda plan: review(w, plan), True)


def choose(w, box, item):
    if not eligible(item):
        return
    target = destination(box, 'Choose private backup storage outside the project', prefs.initial('destination'))
    if target:
        analyze(w, box, item.location, target)


def receipt(w, title, path):
    msg = QMessageBox(QMessageBox.Information, title, '', QMessageBox.Ok, w)
    msg.setTextFormat(Qt.PlainText)
    msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if (Path(path).suffix == '.json' and Path(path).parent.name == 'snapshots'
            and Path(path).parents[1].name in engine.VAULTS):
        prefs.remember('destination', Path(path).parents[2])
        prefs.remember('dashboard', Path(path).parents[2])
        note = 'Keep the entire backup folder together. Test a restore before cleanup.'
    else:
        note = 'Check the recovered copy before cleanup. Keep originals and the entire vault.'
    msg.setText(f'{path}\n\n{note}')
    msg.exec()


def review(w, plan, *, completed=None):
    box = QDialog(w)
    box.setWindowTitle('Project backup preview')
    box.resize(min(w.width(), 960), min(w.height(), 720))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20, 16, 20, 16)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.55', 'eyebrow')
    label(layout, 'Project backup preview', 'title')
    label(layout, f'Project   ·   {plan.source}')
    label(layout, f'Backup   ·   {plan.vault}')
    cards = row(layout)
    for title, value in [('FILES', f'{len(plan.files):,}'), ('INCLUDED SIZE', size_text(plan.total)),
                         ('NEW CONTENT', size_text(plan.additional)), ('AVAILABLE', size_text(plan.free))]:
        card = panel(cards)
        label(card, title, 'eyebrow')
        label(card, value, 'metric')
    if plan.identities[0][1] == plan.identities[1][1]:
        label(layout, 'Same volume. A drive failure could destroy both copies. Choose independent storage.', 'guide')
    scoped = bool(plan.exclusions)
    blocked = bool(plan.blockers) or not plan.files
    if blocked:
        label(layout, f'Preview only · {len(plan.blockers)} unsupported entries. Resolve links, junctions or '
              'protected files, or change scope to exclude generated directories. At least one file is required.')
    if scoped:
        label(layout, f'Source only · Excluded folders {len(plan.omitted)} · {size_text(plan.skipped_bytes)} '
              'estimated logical bytes skipped. Unknown entries and links contribute zero. '
              'Restore requires rebuilding omitted dependencies and outputs.')
    label(layout, 'Included files can contain secrets and ignored files. No encryption is added. '
          'External Git data and files outside this project are excluded. No files copied yet.')
    label(layout, 'New content excludes index and filesystem overhead. Reused bytes are checked by SHA-256.')
    if scoped or plan.blockers:
        report = QPlainTextEdit()
        report.setAccessibleName('Backup exclusions and blockers')
        report.setReadOnly(True)
        report.setMaximumHeight(116)
        lines = [f'BLOCKED   {name}' for name in plan.blockers]
        if scoped:
            lines.append('Skip directory names · '+', '.join(plan.exclusions))
            lines.extend(f'EXCLUDED   {i.name}   ·   {size_text(i.size)}   ·   {i.entries} entries'
                         f'   ·   {i.unknown} unknown or skipped' for i in plan.omitted)
        report.setPlainText('\n'.join(lines))
        layout.addWidget(report)
    if any(f.name.split('/')[-1].casefold() == '.git' for f in plan.files):
        label(layout, 'Git pointer found. Linked history may be outside this folder. Preserve it separately.')
    if scoped:
        acknowledge = QCheckBox('I reviewed the exclusions and understand this restores only included files.')
        acknowledge.setStyleSheet('QCheckBox::indicator:unchecked { border: 1px solid #aaa; }')
        layout.addWidget(acknowledge)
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
        caption.setText(f'{start+bool(plan.files):,}–{start+len(lines):,} of {len(plan.files):,}')
        previous.setEnabled(start > 0)
        following.setEnabled(start+len(lines) < len(plan.files))

    def approve():
        if blocked or (scoped and not acknowledge.isChecked()):
            return
        if w.confirm('Create source-only snapshot?' if scoped else 'Create project snapshot?', f'Copy {plan.source} to {plan.vault}?\n'
                     'This includes private files without added encryption. Keep the originals.'):
            box.accept()
            w.job('Create project snapshot', lambda p, c: engine.create(plan, p, c),
                  lambda path: completed(path) if completed else receipt(w, 'Source-only snapshot verified' if scoped else 'Snapshot verified', path), True)

    previous = w.button(footer, 'Previous', lambda: render(offset-250))
    following = w.button(footer, 'Next', lambda: render(offset+250))
    if completed is None:
        w.button(footer, 'Change scope', lambda: analyze(w, box, plan.source, plan.destination, plan.exclusions))
    w.button(footer, 'Cancel', box.reject)
    import qt_project_schedule
    recurring = w.button(footer, 'Schedule…', lambda: qt_project_schedule.enroll(w, box, plan))
    create = w.button(footer, 'Create snapshot', approve, 'primary')
    recurring.setEnabled(not scoped and not blocked)
    if scoped:
        recurring.setToolTip('Schedules require a full project preview.')
    create.setEnabled(not scoped and not blocked)
    if not blocked and plan.free < plan.additional + len(engine.manifest(plan)):
        create.setEnabled(False)
        recurring.setEnabled(False)
        label(layout, 'Insufficient space. Select another destination.', 'guide')
    elif scoped and not blocked:
        acknowledge.toggled.connect(create.setEnabled)
    render(0)
    box.exec()


def recover(w, box):
    index, _ = QFileDialog.getOpenFileName(box, 'Choose a trusted project snapshot', '', 'Snapshot (*.json)')
    if index:
        restore_selected(w, box, index)


def restore_selected(w, box, index):
    target = recovery_destination(box)
    scoped = Path(index).parent.parent.name == engine.SOURCE_VAULT
    title = 'Restore source only? Excluded folders will be missing.' if scoped else 'Restore trusted snapshot?'
    if target and w.confirm(title, f'{index}\n\nCreate a separate verified folder in {target}? '
                            'Only restore your own trusted data. Inspect Git settings before opening the project.'):
        close_reviews(w, box)
        w.job('Restore project snapshot', lambda p, c: engine.restore(index, target, p, c),
              lambda path: receipt(w, 'Source-only files restored' if scoped else 'Restored files verified', path), True)


def recovery_destination(box):
    return QFileDialog.getExistingDirectory(box, 'Choose a private parent for a new recovery folder', '',
                                            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)
