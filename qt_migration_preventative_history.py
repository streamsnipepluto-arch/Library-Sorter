"""Local preventative receipts with explicit, non-executing ZIP recovery."""
from pathlib import Path

from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

import migration_preventative_history as engine
from qt_tools import combo, fill, label, panel, row, search_shortcut, table


def launch(w,parent=None,focus=None):
    if parent:
        parent.accept()
    w.job('Load preventative receipts',lambda p,c:engine.timeline(w.directory,c),
          lambda rows:show(w,rows,focus),True)


def describe(item,rows):
    lines = [item.declaration,item.operation+'   /   '+item.state,item.started+' UTC',
             '',f'Findings   {item.before_count} before']
    if item.after_count is not None:
        lines[-1] += f'   ·   {item.after_count} after'
        lines.append(f'{item.cleared} cleared   ·   {item.added} new')
    if not item.finished:
        lines.extend(['','Check files to resolve this unfinished operation. Missing or changed outputs stay pending.'])
    if item.checked:
        lines.extend(['','LAST CHECK   '+item.checked])
    lines.extend(['','ORIGINAL ZIP   /   '+(item.source_status or 'Unchecked'),item.original,item.source_hash])
    if item.target:
        lines.extend(['','CORRECTED ZIP   /   '+(item.output_status or 'Unchecked'),item.target,item.output_hash])
    elif item.operation=='Trial':
        lines.extend(['','Disposable trial. No output ZIP was published.'])
    lines.extend(['','RECEIPT   '+item.id])
    if item.trial_id:
        lines.append('Trial   '+item.trial_id)
    for other in rows:
        if other.output_hash==item.source_hash:
            lines.append('Previous ZIP receipt   '+other.id)
        if item.output_hash and other.source_hash==item.output_hash:
            lines.append('Used by   '+other.id)
    lines.extend(['','DECLARATION SHA-256',item.old_hash,item.new_hash])
    return '\n'.join(lines)


def show(w,rows,focus=None):
    box = QDialog(w)
    box.setWindowTitle('Preventative repair history')
    box.resize(min(w.width(),1210),min(w.height(),770))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.39','eyebrow')
    label(layout,'Preventative repair history','title')
    label(layout,'Check files to verify ZIPs and reconcile interrupted saves. Opening a ZIP starts a fresh import review.')
    cards = row(layout)
    for name,count in [('RECEIPTS',len(rows)),('SAVED',sum(r.state in ('Saved','Recovered') for r in rows)),
                       ('UNFINISHED',sum(not r.finished for r in rows)),('NEEDS REVIEW',sum(bool(r.attention) for r in rows))]:
        card = panel(cards)
        label(card,name,'eyebrow')
        label(card,str(count),'metric')
    filters = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search ZIP, declaration, receipt or fingerprint')
    search_shortcut(search)
    filters.addWidget(search,1)
    scope = combo(filters,['All receipts','Needs review','Unfinished','Trials','Saves'])
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'ACTIVITY   /   UTC','eyebrow')
    view = table(left,['Started','Type','Result','Declaration'],'No matching tracked repairs.')
    label(right,'RECEIPT AND ZIP HISTORY','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    label(layout,'A verified fingerprint confirms file identity. Build and launch still require separate checks.')
    actions = row(layout)
    visible = []

    def current():
        return visible[view.currentRow()] if 0<=view.currentRow()<len(visible) else None

    def check():
        item = current()
        box.accept()
        w.job('Verify original and corrected ZIPs',lambda p,c:engine.reconcile(w.directory,item,p,c),
              lambda result:launch(w,focus=result.id),True)

    def reopen(corrected):
        import qt_migration_import as importer
        item = current()
        archive,digest = (item.target,item.output_hash) if corrected else (item.original,item.source_hash)
        importer.launch(w,box,Path(archive),expected=digest)

    def forget():
        item = current()
        if w.confirm('Forget this local receipt?','Remove only this history entry. Both ZIPs stay untouched.'):
            engine.forget(w.directory,item)
            launch(w,box)

    verify = w.button(actions,'Check files',check,'primary')
    original = w.button(actions,'Review original',lambda:reopen(False))
    output = w.button(actions,'Review corrected',lambda:reopen(True))
    actions.addStretch()
    remove = w.button(actions,'Forget receipt',forget)
    w.button(actions,'Refresh',lambda:launch(w,box))
    w.button(actions,'Close',box.accept)

    def select():
        item = current()
        detail.setPlainText(describe(item,rows) if item else '')
        verify.setEnabled(bool(item))
        remove.setEnabled(bool(item))
        original.setEnabled(bool(item and item.source_status=='Verified'))
        output.setEnabled(bool(item and item.output_status=='Verified'))

    def refresh():
        visible.clear()
        term = search.text().casefold().strip()
        for item in rows:
            if not (True,item.attention,not item.finished,item.operation=='Trial',item.operation=='Save')[scope.currentIndex()]:
                continue
            if term and term not in ' '.join((item.original,item.target or '',item.declaration,item.source_hash,
                    item.output_hash or '',item.id,item.trial_id or '',item.old_hash,item.new_hash,item.state)).casefold():
                continue
            visible.append(item)
        fill(view,[(r.started[:16].replace('T',' '),r.operation,r.state,Path(r.declaration).name) for r in visible])
        if visible:
            view.selectRow(next((i for i,r in enumerate(visible) if r.id==focus),0))
        select()

    view.itemSelectionChanged.connect(select)
    scope.currentIndexChanged.connect(refresh)
    search.textChanged.connect(refresh)
    refresh()
    box.exec()
