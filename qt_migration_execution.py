"""Separate file-level approval for repair and rollback."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QLineEdit, QMessageBox, QVBoxLayout

from duplicates import size_text
from qt_tools import fill, label, panel, row, search_shortcut, table
import migration_execution as engine

PAGE = 100


def launch(w, parent, report, undo=False):
    if undo:
        path, _ = QFileDialog.getOpenFileName(parent,'Choose a trusted completed repair receipt',
            str(report.root.parent),'Repair receipt (completed-*.json)',options=QFileDialog.DontResolveSymlinks)
        if not path:
            return
        work = lambda p,c: engine.rollback_preview(report,Path(path),p,c)
    else:
        work = lambda p,c: engine.preview(report,p,c)
    parent.accept()
    w.job('Verify file repair inputs',work,lambda plan:show(w,plan),True)


def complete(w, result, *, recovered=False):
    import qt_migration_validation
    import qt_migration_history as history
    action = 'Rolled back' if result.reversed else 'Repaired'
    if recovered:
        action = 'Recovered rollback' if result.reversed else 'Recovered repair'
    if result.receipt.name.startswith('reverted-'):
        action = 'Recovery reversed'
    history.remember(w,result.report,action,result.receipt)
    msg = QMessageBox(QMessageBox.Information,'Rollback verified' if result.reversed else 'Repairs verified',
                      '',QMessageBox.Ok,w)
    msg.setTextFormat(Qt.PlainText)
    msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
    msg.setText(f'{result.count:,} selected files processed. Project check · {result.report.integrity}\n\n'
                f'Keep the private backup folder and receipt together.\n{result.receipt}')
    msg.exec()
    qt_migration_validation.show(w,result.report)


def show(w, plan):
    import qt_migration_validation
    report = plan.report
    undo = bool(plan.undo)
    name = 'Roll back files' if undo else 'Repair project files'
    box = QDialog(w)
    box.setWindowTitle(name)
    box.resize(min(w.width(),1100),min(w.height(),785))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.20','eyebrow')
    heading = row(layout)
    label(heading,name,'title').setWordWrap(False)
    heading.addStretch()
    label(heading,'AWAITING APPROVAL','eyebrow').setWordWrap(False)
    label(layout,f'{report.root}    ·    {report.archive.name}    ·    SHA-256   {report.digest[:16]}…')
    cards = row(layout)
    metrics = []
    for title in ('SELECTED','REPLACEMENTS','BACKUP DATA','STAGED DATA'):
        card = panel(cards)
        label(card,title,'eyebrow')
        metrics.append(label(card,'0','metric'))
    search = QLineEdit()
    search.setPlaceholderText('Search paths. Checked files stay selected across pages.')
    search_shortcut(search)
    filters = row(layout)
    filters.addWidget(search,1)
    only = QCheckBox('Selected only')
    filters.addWidget(only)
    view = table(layout,['Project path','Action','Current','After'])
    controls = row(layout)
    count = label(controls,'')
    count.setWordWrap(False)
    controls.addStretch()
    detail = label(layout,'')
    label(layout,'Backups are unencrypted and stored beside the project. Close editors and pause builds before continuing.')
    label(layout,'Rollback restores prior contents and withdraws files that were previously missing.' if undo else
          'Replacing a changed file discards its current edits from the working copy. A verified backup retains them.')
    footer = row(layout)
    page = []
    selected = {}
    offset = 0

    def totals():
        replacements = sum(bool(i.before and i.after) for i in selected.values())
        before = sum(i.before.size for i in selected.values() if i.before)
        after = sum(i.after.size for i in selected.values() if i.after)
        for node,value in zip(metrics,(len(selected),replacements,size_text(before),size_text(after))):
            node.setText(str(value))
        approve.setEnabled(0<len(selected)<=engine.LIMIT)

    def changed(cell):
        item = page[cell.row()]
        if cell.checkState()==Qt.Checked:
            selected[item.name] = item
        else:
            selected.pop(item.name,None)
        totals()
        if only.isChecked():
            render()

    def selection():
        i = view.currentRow()
        if 0 <= i < len(page):
            item = page[i]
            old = item.before.digest[:16] if item.before else 'Absent'
            new = item.after.digest[:16] if item.after else 'Absent'
            detail.setText(f'SHA-256 prefixes    ·    Current   {old}    →    After   {new}')
        else:
            detail.setText('No matching rows.')

    def render(start=0):
        nonlocal offset
        offset = start
        term = search.text().casefold()
        matches = [i for i in plan.changes if term in i.name.casefold()
                   and (not only.isChecked() or i.name in selected)]
        page[:] = matches[start:start+PAGE]
        view.blockSignals(True)
        try:
            fill(view,[(i.name,('Restore backup' if undo and i.after else i.action),
                        size_text(i.before.size) if i.before else 'Absent',
                        size_text(i.after.size) if i.after else 'Absent') for i in page])
            for j,item in enumerate(page):
                cell = view.item(j,0)
                cell.setFlags(cell.flags()|Qt.ItemIsUserCheckable)
                cell.setCheckState(Qt.Checked if item.name in selected else Qt.Unchecked)
        finally:
            view.blockSignals(False)
        if page:
            view.selectRow(0)
        selection()
        totals()
        previous.setEnabled(start>0)
        following.setEnabled(start+PAGE<len(matches))
        count.setText(f'{start+bool(page)}–{start+len(page)} of {len(matches):,}    ·    Select up to {engine.LIMIT:,}')

    def apply():
        approved = frozenset(selected)
        if not approved:
            return
        action = 'Roll back' if undo else 'Repair'
        if not w.confirm(action+' selected files?',
                f'{report.root}\n\n{action} {len(approved):,} checked files across all pages, including hidden rows? '
                f'{metrics[1].text()} existing files will be replaced. '
                f'{sum(not i.after for i in selected.values())} files will be withdrawn. '
                'Keep the private backup folder. Only proceed if you trust the source and have reviewed the selection.'):
            return
        box.accept()
        w.job(action+' selected project files',lambda p,c:engine.execute(plan,approved,p,c),
              lambda result:complete(w,result),True)

    def back():
        box.accept()
        qt_migration_validation.show(w,report)

    previous = w.button(controls,'Previous',lambda:render(offset-PAGE))
    following = w.button(controls,'Next',lambda:render(offset+PAGE))
    w.button(footer,'Back to validation',back)
    footer.addStretch()
    approve = w.button(footer,'Roll back selected' if undo else 'Repair selected',apply,'primary')
    w.button(footer,'Cancel',box.reject)
    view.itemChanged.connect(changed)
    view.itemSelectionChanged.connect(selection)
    only.toggled.connect(lambda _:render())
    search.textChanged.connect(lambda _:render())
    render()
    box.exec()
