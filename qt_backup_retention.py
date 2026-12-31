"""Deliberate, one-project retention review. No scheduled pruning."""
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPlainTextEdit, QSpinBox, QVBoxLayout

import backup_retention as engine
from duplicates import size_text
from qt_tools import combo, fill, label, panel, row, table

PAGE = 100


def options(w, parent, vault, source, policy=engine.Policy()):
    box = QDialog(parent)
    box.setWindowTitle('Retention policy')
    box.resize(640, 390)
    layout = QVBoxLayout(box)
    label(layout, 'BACKUP RETENTION   /   05.12', 'eyebrow')
    label(layout, 'Protect recent snapshots', 'title')
    label(layout, source)
    floor = engine.policies.load(w.directory).get(source)
    if floor:
        label(layout,f'{floor.name} minimum · {floor.newest} newest snapshots and {floor.age} days')
    limits = row(layout)
    label(limits, 'Always keep newest')
    newest = QSpinBox()
    newest.setRange(floor.newest if floor else 1, 100000)
    newest.setValue(policy.newest)
    limits.addWidget(newest)
    label(limits, 'Also keep the last')
    days = QSpinBox()
    days.setRange(floor.age if floor else 0, 36500)
    days.setSuffix(' days')
    days.setValue(policy.days)
    limits.addWidget(days)
    mode = combo(layout, ['Only exact duplicates', 'Include distinct expired versions'])
    mode.setCurrentIndex(int(not policy.duplicates_only))
    label(layout, 'This review covers the selected project across all dates and filters. '
          'It verifies the entire vault and protects schedule baselines. '
          'Nothing is removed during preview. Rules apply once.', 'guide')
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('Verify and preview')
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    if box.exec() == QDialog.Accepted:
        settings = engine.Policy(newest.value(), days.value(), mode.currentIndex() == 0)
        directory = w.directory
        parent.accept()
        w.job('Check backup retention', lambda p,c: engine.preview(directory, vault, source, settings, p, c),
              lambda plan: show(w, plan), True)


def show(w, plan):
    import qt_backup_dashboard as dashboard
    box = QDialog(w)
    box.setWindowTitle('Backup retention preview')
    box.resize(min(w.width(), 1120), min(w.height(), 810))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 14, 18, 14)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.12', 'eyebrow')
    header = row(layout)
    label(header, 'Backup retention preview', 'title').setWordWrap(False)
    header.addStretch()
    w.button(header, 'Edit policy', lambda: options(w, box, plan.vault, plan.source, plan.policy))
    label(layout, f'{plan.source}    ·    {plan.vault}')
    policy = plan.policy
    mode = 'Exact duplicates only' if policy.duplicates_only else 'Includes distinct expired versions'
    label(layout, f'{mode}    ·    Keep newest {policy.newest} and last {policy.days} days    ·    Schedule baselines protected')
    cards = row(layout)
    count = len(plan.pending)
    for title, value in [('KEEP', len(plan.rows)-count), ('REMOVE', count),
                         ('DUPLICATES', sum(r.duplicate for r in plan.rows)),
                         ('RECLAIMABLE', size_text(plan.reclaim)), ('FREE AFTER', size_text(plan.free+plan.reclaim))]:
        card = panel(cards)
        label(card, title, 'eyebrow')
        label(card, value, 'metric')
    if plan.growth is None:
        outlook = 'Insufficient history for a 30-day estimate.'
    else:
        remaining = plan.free+plan.reclaim-plan.growth
        outlook = (f'Estimated vault growth in 30 days · {size_text(plan.growth)}    /    '
                   f'Projected {"shortfall" if remaining < 0 else "free after cleanup"} · {size_text(abs(remaining))}')
    label(layout, outlook+'  Estimates exclude allocation overhead and unrelated disk activity.')
    view = table(layout, ['Snapshot (UTC)', 'Logical size', 'Duplicate', 'Decision', 'Reason'])
    info = QPlainTextEdit()
    info.setReadOnly(True)
    info.setMaximumHeight(68)
    info.setAccessibleName('Snapshot index')
    layout.addWidget(info)
    label(layout, f'Only {len(plan.release):,} unshared objects and {count:,} indexes would be permanently deleted. '
          'Shared content stays in the vault. Keep an independent backup.', 'guide')
    footer = row(layout)
    caption = label(footer, '')
    footer.addStretch()
    page = []
    offset = 0

    def selection():
        i = view.currentRow()
        info.setPlainText(page[i].index.name if 0 <= i < len(page) else '')

    def render(start):
        nonlocal offset
        offset = start
        page[:] = plan.rows[start:start+PAGE]
        fill(view, [(r.created.strftime('%Y-%m-%d  %H:%M:%S'), size_text(r.logical),
                     'Yes' if r.duplicate else 'No', 'Remove' if r.remove else 'Keep', r.reason)
                    for r in page])
        view.selectRow(0)
        selection()
        previous.setEnabled(start > 0)
        following.setEnabled(start+len(page) < len(plan.rows))
        caption.setText(f'{start+1}–{start+len(page)} of {len(plan.rows):,}')

    def complete(result):
        removed, released = result
        w.activity.append(f'Retention removed {removed} snapshots and {released} content objects')
        dashboard.load(w, plan.vault, verify=True)

    def approve():
        distinct = sum(r.remove and not r.duplicate for r in plan.rows)
        if not w.confirm('Permanently remove backups?',
                         f'{plan.source}\n{plan.vault}\n\nDelete all {count} marked snapshots across all pages, '
                         f'including {distinct} distinct versions and {len(plan.release)} unshared objects? '
                         f'Estimated space released: {size_text(plan.reclaim)}. This cannot be undone. '
                         'Cancellation is available only during verification. An interruption after deletion starts can leave a partial cleanup.'):
            return
        directory = w.directory
        box.accept()
        w.job('Recheck and apply retention',
              lambda p,c: engine.apply(directory, plan, p, c, approved=True), complete, True)

    previous = w.button(footer, 'Previous', lambda: render(offset-PAGE))
    following = w.button(footer, 'Next', lambda: render(offset+PAGE))
    def back():
        box.accept()
        dashboard.load(w, plan.vault)

    w.button(footer, 'Back to dashboard', back)
    delete = w.button(footer, 'Remove marked snapshots…', approve)
    delete.setEnabled(bool(count))
    delete.setAutoDefault(False)
    view.itemSelectionChanged.connect(selection)
    render(0)
    box.exec()
