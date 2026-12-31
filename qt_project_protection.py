"""Session-only manual protection checklist for the filtered risk queue."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QListWidget, QListWidgetItem, QPlainTextEdit, QVBoxLayout

import qt_project_backup as backup
from project_protection import plan
from project_risk import LEVELS
from qt_tools import label, row


def show(w, parent, rows, start, source):
    box = QDialog(parent)
    box.setWindowTitle('Project protection plan')
    box.resize(min(w.width(), 960), min(w.height(), 750))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20, 16, 20, 16)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.08', 'eyebrow')
    heading = row(layout)
    label(heading, 'Project protection plan', 'title').setWordWrap(False)
    heading.addStretch()
    position = label(heading, '')
    name = label(layout, '', 'metric')
    path = label(layout, '')
    path.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label(layout, source)
    evidence = QPlainTextEdit()
    evidence.setAccessibleName('Project evidence')
    evidence.setReadOnly(True)
    evidence.setMaximumHeight(94)
    layout.addWidget(evidence)
    summary = label(layout, '', 'eyebrow')
    tasks = QListWidget()
    tasks.setAccessibleName('Manual protection steps')
    tasks.setWordWrap(True)
    tasks.setSpacing(4)
    tasks.setStyleSheet("QListWidget::indicator { width: 13px; height: 13px; border: 1px solid #9999a2; border-radius: 3px; }"
                        "QListWidget::indicator:checked { background: #f4f4f5; border: 2px solid #777780; }")
    tasks.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    layout.addWidget(tasks, 1)
    label(layout, 'Checks reset when this window closes. Opening a backup preview closes this checklist. '
          'Keep originals until you have tested a restore.', 'guide')
    footer = row(layout)
    marked = set()
    index = start

    def progress():
        n = sum((index, i) in marked for i in range(tasks.count()))
        summary.setText(f'MANUAL STEPS    /    {n} OF {tasks.count()} CHECKED')

    def changed(task):
        key = (index, tasks.row(task))
        if task.checkState() == Qt.Checked:
            marked.add(key)
        else:
            marked.discard(key)
        progress()

    def render(i):
        nonlocal index
        index = i
        item = rows[i]
        position.setText(f'{i+1} of {len(rows)} projects')
        preview.setEnabled(backup.eligible(item))
        name.setText(item.name+'   ·   '+LEVELS[item.level])
        path.setText(item.location)
        evidence.setPlainText('\n'.join(['  ·  '.join(s.reason for s in item.signals), *item.details]))
        tasks.clear()
        for j, step in enumerate(plan(item)):
            task = QListWidgetItem(f'{j+1}.  {step.phase}   ·   {step.task}')
            task.setCheckState(Qt.Checked if (index, j) in marked else Qt.Unchecked)
            tasks.addItem(task)
        tasks.scrollToTop()
        progress()
        previous.setEnabled(i > 0)
        following.setEnabled(i+1 < len(rows))

    tasks.itemChanged.connect(changed)
    previous = w.button(footer, 'Previous project', lambda: render(index-1))
    following = w.button(footer, 'Next project', lambda: render(index+1))
    footer.addStretch()
    preview = w.button(footer, 'Preview backup', lambda: backup.choose(w, box, rows[index]), 'primary')
    w.button(footer, 'Close', box.reject)
    render(start)
    box.exec()
