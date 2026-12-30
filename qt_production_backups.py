"""Inspect an exact package separately from other archives of the revision."""
from pathlib import Path
from PySide6.QtWidgets import QFileDialog,QListWidget,QPlainTextEdit
import production_backups as backups
from qt_tools import label,row,size_text


def start(w,box,revision):
    box.accept()
    refresh(w,revision)


def refresh(w,revision,full=False):
    w.job('Verifying production backups' if full else 'Locating production backups',
          lambda p,c:backups.audit(w.directory,revision,p,c,full),
          lambda rows:review(w,revision,rows,full),True,verification=full)


def review(w,revision,rows,full):
    box,layout = w.dialog('Berserk Studios   /   Production backups')
    label(layout,f'Production backups   /   #{revision}','title')
    counts = backups.coverage(rows)
    if not rows:
        label(layout,'No archives tracked. Use Archive revision in Projects or add an existing archive here.')
    elif full:
        protected = sum(count>=2 for count in counts.values())
        label(layout,f'{protected} of {len(counts)} distinct packages verified on at least two disks. Select a location for details.')
    else:
        label(layout,'Verify all to check current protection. Last verification dates are historical.')
    label(layout,'Aim for two matching archives on separate disks. Originals and unknown disks do not count. Keep one copy offsite.')
    listing = QListWidget()
    layout.addWidget(listing,1)
    for s in rows:
        disk = f'Disk {s.disk}' if s.disk is not None else 'Disk unknown'
        listing.addItem(f'{s.copy.digest[:12]}   /   {disk}   /   {s.state}   /   {s.path or s.copy.rel}')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    layout.addWidget(detail,1)
    tools = row(layout)

    def update():
        i = listing.currentRow()
        forget_btn.setEnabled(i>=0)
        copy_btn.setEnabled(i>=0 and rows[i].path is not None and rows[i].state in ('Not rechecked','Verified'))
        if i<0: return
        s = rows[i]
        entry = s.copy
        lines = [s.state,str(s.path or entry.rel),entry.uid,
                 f'{size_text(entry.size)}   ·   Last verified {entry.verified} UTC',entry.digest]
        if full:
            count = counts[entry.digest]
            lines.insert(0,f'{count} distinct verified disk(s) for this package. '+('Make another independent copy.' if count<2 else ''))
        if s.shared: lines.append('Shares storage with original material. Keep an independent copy.')
        if s.disk is None: lines.append('Cannot confirm this disk is independent.')
        detail.setPlainText('\n'.join(lines))

    def add():
        source = QFileDialog.getExistingDirectory(box,'Choose an archive containing production.json')
        if not source: return
        box.accept()
        w.job('Verifying existing archive',lambda p,c:backups.add(w.directory,revision,Path(source),p,c),
              lambda _:refresh(w,revision),True)

    def forget():
        entry = rows[listing.currentRow()].copy
        if w.confirm('Forget backup location?',f'Remove this record only? All files stay on disk.\n{entry.uid}\n{entry.rel}'):
            backups.forget(w.directory,entry)
            box.accept()
            refresh(w,revision)

    def replicate():
        entry = rows[listing.currentRow()].copy
        chosen = QFileDialog.getExistingDirectory(box,'Create a verified backup on another disk')
        if not chosen: return
        parent = Path(chosen)
        box.accept()
        def preview(plan):
            text = (f'{plan[0]}\n→ New backup folder inside {parent}\n{size_text(entry.size)}   ·   {entry.digest}\n'
                    f'{plan[3]}\nCopy the entire archive and verify each file. Interrupted copies can leave .incomplete- folders.')
            if w.review_text('Back up production',text,'Copy and verify'):
                w.job('Copying production backup',lambda p,c:backups.replicate(w.directory,entry,parent,plan,p,c),
                      lambda path:w.report('Backup verified',f'{path}\nRegistered in Projects → Backups. Use Verify all to check disk coverage.'),True)
        w.job('Checking backup destination',lambda p,c:backups.preview(w.directory,entry,parent),preview)

    w.button(tools,'Add archive…',add)
    forget_btn = w.button(tools,'Forget location…',forget)
    tools.addStretch()
    w.button(tools,'Close',box.reject)
    copy_btn = w.button(tools,'Back up to…',replicate)
    w.button(tools,'Verify all',lambda:(box.accept(),refresh(w,revision,True)),'primary').setEnabled(bool(rows))
    listing.currentRowChanged.connect(update)
    listing.setCurrentRow(0)
    update()
    box.exec()
