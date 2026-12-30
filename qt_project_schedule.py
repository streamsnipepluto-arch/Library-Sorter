"""Configure explicitly approved backup schedules and dispatch via the shared worker."""
from datetime import datetime
import os
from pathlib import Path
import sqlite3
import time

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QPlainTextEdit, QVBoxLayout

import project_schedule as scheduler
from qt_tools import label, panel, row, table, fill, combo
import qt_project_backup as backups
from scan_schedule import idle_enough


def dispatch(w):
    if not (w.directory/scheduler.DB).is_file():
        return False
    try:
        idle = idle_enough()
    except (OSError, AttributeError):
        idle = False
    try:
        rule = scheduler.claim(w.directory, idle)
    except (sqlite3.Error, OSError):
        w.status.setText('Backup schedules unavailable')
        return False
    if rule is None:
        return False
    directory = w.directory

    def completed(status):
        w.status.setText('Project backup · '+status)
        w.activity.append('Project backup · '+status)

    w.job(scheduler.TASK, lambda p, c: scheduler.run(directory, rule, p, c),
          completed, True, background=True, backup_idle=bool(rule['idle']))
    return True


def timing(parent, source, target, rule=None):
    box = QDialog(parent)
    box.setWindowTitle('Edit timing' if rule else 'Enable scheduled backups')
    box.resize(630, 380)
    layout = QVBoxLayout(box)
    label(layout, 'RECURRING BACKUP   /   05.11', 'eyebrow')
    label(layout, source)
    label(layout, f'Destination   ·   {target}')
    intervals = combo(layout, list(scheduler.INTERVALS.values()))
    intervals.setCurrentText(scheduler.INTERVALS[rule['hours']] if rule else 'Daily')
    idle = QCheckBox('Wait for 5 idle minutes on Windows before scheduled checks')
    idle.setEnabled(os.name == 'nt')
    idle.setChecked(bool(rule['idle']) if rule else idle.isEnabled())
    layout.addWidget(idle)
    if rule:
        label(layout, 'Restart the interval from now. Paused schedules stay paused. '
              'This keeps the same project, destination and existing snapshots.', 'guide')
    else:
        label(layout, 'Create the first snapshot now, then automatically copy changes while Library Sorter '
          'is running. Future files, ignored files, Git history and secrets are included without added '
          'encryption. Use trusted private storage. Snapshots accumulate until managed separately.', 'guide')
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('Save timing' if rule else 'Back up now and enable')
    buttons.button(QDialogButtonBox.Cancel).setDefault(True)
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    if box.exec() == QDialog.Accepted:
        hours = tuple(scheduler.INTERVALS)[intervals.currentIndex()]
        return hours, idle.isChecked()


def enroll(w, parent, plan):
    settings = timing(parent, plan.source, plan.destination)
    if settings:
        hours, wait = settings
        parent.accept()
        directory = w.directory
        w.job('Enable backup schedule', lambda p, c: scheduler.enroll(directory, plan, hours, wait, p, c),
              lambda path: backups.receipt(w, 'Snapshot verified and schedule enabled', path), True)


def stamp(value):
    return datetime.fromtimestamp(value).strftime('%Y-%m-%d  %H:%M')


def show(w, parent):
    box = QDialog(parent)
    box.setWindowTitle('Backup schedules')
    box.resize(min(w.width(), 1120), min(w.height(), 720))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 14, 18, 14)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.11', 'eyebrow')
    header = row(layout)
    label(header, 'Backup schedules', 'title')
    header.addStretch()
    cards = row(layout)
    metrics = []
    for title in ('ENROLLED', 'ACTIVE', 'PAUSED', 'DUE'):
        card = panel(cards)
        label(card, title, 'eyebrow')
        metrics.append(label(card, '0', 'metric'))
    label(layout, 'Local time. Checks run in Command center, Storage or Duplicates while the app is open, '
          'including in the tray. Busy periods and idle settings can delay a check.')
    view = table(layout, ['Project', 'Interval', 'Start', 'Next check', 'Last result'],
                 'No projects enrolled. Choose New schedule to preview a project and its backup destination.')
    label(layout, 'SELECTED SCHEDULE', 'eyebrow')
    info = QPlainTextEdit()
    info.setReadOnly(True)
    info.setMaximumHeight(114)
    info.setAccessibleName('Selected backup schedule')
    layout.addWidget(info)
    footer = row(layout)
    rules = []

    def current():
        i = view.currentRow()
        if 0 <= i < len(rules) and view.selectionModel().isRowSelected(i):
            return rules[i]

    def selection():
        rule = current()
        edit.setEnabled(bool(rule))
        remove.setEnabled(bool(rule))
        toggle.setEnabled(bool(rule))
        toggle.setText('Resume' if rule and rule['paused'] else 'Pause')
        queue.setEnabled(bool(rule and not rule['paused']))
        if not rule:
            info.clear()
            return
        info.setPlainText(f"Project   ·   {rule['source']}\nDestination   ·   {rule['destination']}\n"
                          f"Last attempt   ·   {stamp(rule['checked'])}     Last snapshot   ·   {stamp(rule['snapshot'])}\n"
                          f"{rule['status']}")

    def refresh():
        old = current()
        rules[:] = scheduler.records(w.directory)
        now = time.time()
        paused = sum(r['paused'] for r in rules)
        due = sum(not r['paused'] and r['due'] <= now for r in rules)
        for metric, number in zip(metrics, (len(rules), len(rules)-paused, paused, due)):
            metric.setText(str(number))
        fill(view, [(Path(r['source']).name, scheduler.INTERVALS[r['hours']],
                     'Idle' if r['idle'] else 'When free',
                     'Paused' if r['paused'] else 'Due' if r['due'] <= now else stamp(r['due']),
                     r['status']) for r in rules])
        if rules:
            view.selectRow(next((i for i,r in enumerate(rules) if old and r['id'] == old['id']), 0))
        selection()

    def update(action):
        rule = current()
        if rule and (action != 'Remove' or w.confirm('Remove backup schedule?',
                    f"Stop automatic backups for {rule['source']}? Existing snapshots stay intact.")):
            scheduler.change(w.directory, rule, action)
            refresh()

    def edit_timing():
        rule = current()
        if rule:
            settings = timing(box, rule['source'], rule['destination'], rule)
            if settings:
                scheduler.retime(w.directory, rule, *settings)
                refresh()

    def add():
        source = backups.destination(box, 'Choose one trusted local project folder')
        if not source:
            return
        target = backups.destination(box, 'Choose private storage outside the project')
        if target:
            backups.close_reviews(w, box)
            w.job('Preview project backup', lambda p, c: backups.engine.preview(source, target, p, c),
                  lambda plan: backups.review(w, plan), True)

    w.button(header, 'Refresh', refresh)
    w.button(header, 'New schedule', add, 'primary')
    queue = w.button(footer, 'Queue check', lambda: update('Queue check'))
    toggle = w.button(footer, 'Pause', lambda: update(toggle.text()))
    edit = w.button(footer, 'Edit timing', edit_timing)
    remove = w.button(footer, 'Remove', lambda: update('Remove'))
    footer.addStretch()
    w.button(footer, 'Close', box.reject)
    label(layout, 'Close the dialogs to let queued checks start. Unchanged files are verified. '
          'Pausing or removing a schedule keeps every snapshot.')
    view.itemSelectionChanged.connect(selection)
    refresh()
    box.exec()
