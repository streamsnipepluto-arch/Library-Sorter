"""Per-operation approval for redundant migration evidence only."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPlainTextEdit, QSpinBox, QVBoxLayout

from duplicates import size_text
from qt_tools import fill, label, panel, row, table
import migration_retention as engine


def options(w,parent,entry,policy=engine.Policy()):
    box = QDialog(parent)
    box.setWindowTitle('Evidence retention')
    box.resize(620,340)
    layout = QVBoxLayout(box)
    label(layout,'MIGRATION HISTORY   /   05.24','eyebrow')
    label(layout,'Protect recent evidence','title')
    label(layout,str(entry.root))
    rules = row(layout)
    label(rules,'Keep newest operations')
    newest = QSpinBox()
    newest.setRange(0,100000)
    newest.setValue(policy.newest)
    rules.addWidget(newest)
    label(rules,'Also keep the last')
    days = QSpinBox()
    days.setRange(0,36500)
    days.setSuffix(' days')
    days.setValue(policy.days)
    rules.addWidget(days)
    label(layout,'These limits apply once. Only choose trusted local recovery folders. '
          'The preview reads the ZIP and backup files. No files are removed during verification.')
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('Verify and preview')
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    if box.exec()==QDialog.Accepted:
        policy = engine.Policy(newest.value(),days.value())
        directory = w.directory
        parent.accept()
        w.job('Verify migration evidence',lambda p,c:engine.preview(directory,entry.key,policy,p,c),
              lambda plan:show(w,plan),True)


def show(w,plan):
    import qt_migration_history as dashboard
    box = QDialog(w)
    box.setWindowTitle('Migration evidence retention')
    box.resize(min(1140,w.width()),min(805,w.height()))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.24','eyebrow')
    head = row(layout)
    label(head,'Evidence retention','title').setWordWrap(False)
    head.addStretch()
    w.button(head,'Edit limits',lambda:options(w,box,plan.entry,plan.policy))
    label(layout,f'{plan.entry.root}    ·    Newest operations kept: {plan.policy.newest}    ·    Age protection: {plan.policy.days} days')
    cards = row(layout)
    for title,value in [('RECEIPTS KEPT',len(plan.rows)),('REPEATED RECEIPTS',sum(r.duplicate for r in plan.rows)),
                        ('ELIGIBLE FILES',sum(len(r.files) for r in plan.rows)),('RECLAIMABLE',size_text(plan.reclaim))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'SELECT OPERATIONS','eyebrow')
    view = table(left,['Operation','Receipt date · UTC','Eligible'],'No closed operations for this copy.')
    label(right,'EVIDENCE DETAILS','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    fill(view,[(r.receipt.kind,r.receipt.stamp[:16].replace('T',' '),size_text(r.size) if r.files else 'Keep')
               for r in plan.rows])
    for i,r in enumerate(plan.rows):
        if r.files:
            view.item(i,0).setCheckState(Qt.Unchecked)
    label(layout,'All receipts and rollback backups stay in place. Estimates use file sizes. '
          'Close editors and sync tools before cleanup.')
    footer = row(layout)
    summary = label(footer,'')
    summary.setWordWrap(False)
    footer.setStretch(0,1)

    def selection():
        i = view.currentRow()
        if i<0:
            return
        r = plan.rows[i]
        lines = [r.receipt.path.parent.name,'Repeated receipt · retained' if r.duplicate else 'Receipt retained',
                 '',r.reason or f'{len(r.files):,} redundant files · {size_text(r.size)}']
        if r.files:
            lines.append('Verified against '+('retained backups in before/' if r.files[0].retained else 'the original ZIP'))
            lines.append('')
            lines.extend(f'{f.path.relative_to(r.receipt.path.parent)}   ·   {size_text(f.version.size)}' for f in r.files)
        lines.extend(['','Receipt',str(r.receipt.path)])
        detail.setPlainText('\n'.join(lines))

    def chosen():
        return [r for i,r in enumerate(plan.rows) if r.files and view.item(i,0).checkState()==Qt.Checked]

    def update():
        rows = chosen()
        summary.setText(f'Selected    ·    {sum(len(r.files) for r in rows):,} files'
                        f'    ·    {size_text(sum(r.size for r in rows))}')
        remove.setEnabled(bool(rows))

    def back():
        box.accept()
        dashboard.launch(w,plan.entry.key)

    def complete(result):
        count,released = result
        w.report('Evidence cleanup complete',f'Removed {count:,} redundant files ({size_text(released)} logical size). '
                 'Receipts and rollback backups were retained.')
        dashboard.launch(w,plan.entry.key)

    def approve():
        rows = chosen()
        if not rows or not w.confirm('Permanently delete selected evidence?',
                f'{plan.entry.root}\n\nRemove {sum(len(r.files) for r in rows):,} files across {len(rows):,} operations '
                f'({size_text(sum(r.size for r in rows))})? Displaced originals may have timestamps, permissions or '
                'other metadata absent from the retained content copies. Only proceed if you trust these folders. '
                'This cannot be undone. Cancellation ends after verification. An interruption can leave partial cleanup.'):
            return
        directory = w.directory
        paths = [r.receipt.path for r in rows]
        box.accept()
        w.job('Recheck and clean migration evidence',
              lambda p,c:engine.apply(directory,plan,paths,p,c,approved=True),complete,True)

    w.button(footer,'Back to migrations',back)
    remove = w.button(footer,'Remove selected…',approve)
    remove.setAutoDefault(False)
    view.itemSelectionChanged.connect(selection)
    view.itemChanged.connect(update)
    view.selectRow(0)
    selection()
    update()
    box.exec()
