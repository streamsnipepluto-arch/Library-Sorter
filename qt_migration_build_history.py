"""Inspect prior trials and return to a fresh, unapproved build review."""
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

import migration_build_history as engine
from qt_project_backup import destination
from qt_tools import combo, fill, label, panel, row, search_shortcut, table


def launch(w,parent,entry,focus=None):
    if not entry:
        return
    parent.accept()
    w.job('Load build repair history',lambda p,c:engine.timeline(w.directory,entry.key,c),
          lambda rows:show(w,entry,rows,focus),True)


def hints(directory,key,signature):
    matches = engine.suggestions(directory,key,signature)
    return '\n'.join(f'{action} · {outcome} · {date[:10]}\nInput SHA-256   {digest}'
                     for action,outcome,date,digest in matches)


def details(item,directory):
    data = item.evidence
    before = data['before']
    lines = [item.status+'    /    '+item.started[:19].replace('T',' ')+' UTC',
             before['tool']+'    /    '+before['entry'],before['repair_plan']['signal'],
             '',data['action'],data.get('source') or 'Prepared folder','Input SHA-256   '+data['input_sha256'],
             '', 'Before   →   After']
    after = data.get('after',{})
    outcomes = {s['name']:s for s in after.get('steps',())}
    def state(step):
        code = step.get('code')
        return step['state']+(f' ({code})' if code is not None else '')
    for s in before['steps']:
        name = s['name']
        lines.append(f"{name}    {state(s)}   →   "+(state(outcomes[name]) if name in outcomes else 'No result'))
    if after.get('repair_plan'):
        lines.extend(['',after['repair_plan']['explanation'],*after['repair_plan']['actions']])
    if not item.finished:
        lines.extend(['','Running or interrupted. Check for an active job before starting over.'])
    if item.target:
        lines.extend(['','Working copy   /   '+item.status,item.target,
                      'Verify the saved contents before using this copy.'])
    prior = hints(directory,item.copy,item.signature)
    if prior:
        lines.extend(['','Successful trials for this failure',prior])
    return '\n'.join(lines)


def show(w,entry,rows,focus=None):
    import qt_migration_readiness as readiness
    import qt_migration_history as history
    box = QDialog(w)
    box.setWindowTitle('Build repair history')
    box.resize(min(w.width(),1180),min(w.height(),760))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.34','eyebrow')
    label(layout,'Build repair history','title')
    label(layout,str(entry.root))
    cards = row(layout)
    for title,value in [('ATTEMPTS',len(rows)),('LAUNCH PASSED',sum(r.outcome=='All checks passed' for r in rows)),
                        ('COPIES KEPT',sum(bool(r.published) for r in rows)),
                        ('UNCONFIRMED',sum(r.status in ('Unfinished','Check publication') for r in rows))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    filters = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search entry, diagnosis, change or outcome')
    search_shortcut(search)
    filters.addWidget(search,1)
    scope = combo(filters,['All attempts','Passed','Failed or stopped','Unconfirmed','Working copies'])
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'ATTEMPTS   /   NEWEST FIRST','eyebrow')
    view = table(left,['Entry','Change','Outcome'],'No matching repair attempts.')
    label(right,'VERIFICATION EVIDENCE','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    label(layout,'History cannot authorize a repair. Restart checks the original migration and opens a new review.')
    actions = row(layout)
    visible = []

    def selected():
        i = view.currentRow()
        return visible[i] if 0<=i<len(visible) else None

    def restart():
        item = selected()
        if not item:
            return
        folder = None
        if item.evidence['before']['environment_sha256']:
            folder = destination(box,'Reselect the original trusted package folder for fresh review')
            if not folder:
                return
        box.accept()
        w.job('Revalidate original inputs',lambda p,c:engine.restart(entry,item,folder,p,c,directory=w.directory),
              lambda review:readiness.show(w,review),True)

    def verify():
        item = selected()
        if not item or not item.target or not w.confirm('Verify working copy?',
                f'Read and hash this folder without running code? A match confirms any unfinished publication.\n\n{item.target}'):
            return
        box.accept()
        def done(status):
            w.report(status,item.target+'\n\nThis comparison checks paths and file contents only.')
            show(w,entry,engine.timeline(w.directory,entry.key))
        w.job('Check saved working copy',lambda p,c:engine.reconcile(w.directory,item,p,c),done,True)

    def back():
        box.accept()
        history.launch(w,entry.key)
    w.button(actions,'Migrations',back)
    actions.addStretch()
    check = w.button(actions,'Verify copy',verify)
    retry = w.button(actions,'Restart review',restart,'primary')
    w.button(actions,'Close',box.reject)

    def select():
        item = selected()
        check.setEnabled(bool(item and item.target))
        retry.setEnabled(bool(item and entry.status=='Available' and not entry.pending))
        detail.setPlainText(details(item,w.directory) if item else '')

    def refresh():
        term = search.text().strip().casefold()
        mode = scope.currentIndex()
        visible.clear()
        records = []
        for item in rows:
            passed = item.outcome in ('All checks passed','Build checks passed')
            pending = item.status in ('Unfinished','Check publication')
            if not (True,passed,not passed and not pending,pending,bool(item.target))[mode]:
                continue
            data = item.evidence
            before = data['before']
            fields = (before['entry'],data['action'],item.outcome)
            if term in ' '.join((*fields,before['tool'],before['repair_plan']['signal'],item.status)).casefold():
                visible.append(item)
                records.append(fields)
        fill(view,records)
        if visible:
            view.selectRow(next((i for i,r in enumerate(visible) if r.id==focus),0))
        select()

    view.itemSelectionChanged.connect(select)
    search.textChanged.connect(refresh)
    scope.currentIndexChanged.connect(refresh)
    refresh()
    box.exec()
