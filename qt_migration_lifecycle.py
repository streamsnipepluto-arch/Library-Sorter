"""Resumable guided project migration with separate manual retirement review."""

from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QInputDialog,
                               QPlainTextEdit, QProgressBar, QVBoxLayout)
import migration_lifecycle as engine
import qt_project_backup as snapshots
from qt_tools import fill, label, panel, row, table


def launch(w,parent=None):
    cases = engine.cases(w.directory)
    if cases:
        choices = [f'#{c.key}   {c.source}'+('   ·   Signed off' if c.closed else '') for c in cases]
        choices.append('Start a new migration…')
        selected,ok = QInputDialog.getItem(parent or w,'Migration lifecycle','Resume or start a migration',choices,0,False)
        if not ok:
            return
        i = choices.index(selected)
        if i<len(cases):
            if parent:
                parent.accept()
            load(w,cases[i])
            return
    root = snapshots.destination(parent or w,'Choose the source project root')
    if not root or not w.confirm('Start a migration?',f'{root}\n\nDiscover this project and save its paths, '
            'folder identity and progress in local history? Reopening checks the source, backup, ZIP and copy. '
            'No source files will be removed.'):
        return
    if parent:
        parent.accept()
    directory = w.directory
    w.job('Discover source project',lambda p,c:engine.start(directory,root,p,c),
          lambda key:load(w,next(case for case in engine.cases(directory) if case.key==key)),True)


def load(w,case):
    directory = w.directory
    w.job('Verify migration lifecycle',lambda p,c:engine.review(directory,case,p,c),
          lambda result:show(w,result),True)


def imported(w,case,plan,path):
    directory = w.directory
    w.job('Copy imported · validating files',lambda p,c:engine.imported(directory,case,plan,path,p,c),
          lambda saved:load(w,saved),True)


def show(w,plan):
    import qt_migration_history as dashboard
    import qt_migration_handoff as handoff
    import qt_migration_validation as validation
    import qt_migration_import as importer
    import qt_migration_package as packaging
    directory = w.directory
    case = plan.case
    box = QDialog(w)
    box.setWindowTitle('Migration lifecycle')
    box.resize(min(w.width(),1150),min(w.height(),810))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.25','eyebrow')
    header = row(layout)
    label(header,'Migration lifecycle','title').setWordWrap(False)
    header.addStretch()
    count = sum(s.state=='Verified' for s in plan.stages)
    remote = any(s.state=='Reported' for s in plan.stages)
    caption = 'SIGNED OFF   ·   DESTINATION REPORTED' if remote else f'{count} OF {len(plan.stages)} VERIFIED'
    label(header,caption,'eyebrow').setWordWrap(False)
    label(layout,f'#{case.key}   ·   {case.source}')
    progress = QProgressBar()
    progress.setRange(0,len(plan.stages))
    progress.setValue(len(plan.stages) if remote else count)
    progress.setTextVisible(False)
    progress.setFixedHeight(8)
    layout.addWidget(progress)
    columns = row(layout)
    left,right = panel(columns,5),panel(columns,6)
    label(left,'MIGRATION STAGES','eyebrow')
    view = table(left,['Stage','Status'])
    fill(view,[(f'{i:02}   {s.title}',s.state) for i,s in enumerate(plan.stages,1)])
    title = label(right,'','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    attest = [QCheckBox(text) for text in (
        'I tested a restore and have an independent backup.',
        'I reviewed omitted files, secrets, assets and Git history.',
        'I checked dependencies, built, tested and launched the copy.')]
    for widget in attest:
        widget.setStyleSheet('QCheckBox {padding: 6px; background: transparent;} '
                             'QCheckBox::indicator {width: 14px; height: 14px; border: 1px solid #aaa; border-radius: 3px;} '
                             'QCheckBox::indicator:checked {background: #eee;}')
        right.addWidget(widget)
    label(layout,'Signing off records your decision locally. It leaves the original project, snapshot and ZIP in place.')
    actions = row(layout)
    footer = row(layout)

    def job(title,work,done):
        box.accept()
        w.job(title,work,done,True)

    def saved(result):
        load(w,result)

    def protect(path):
        job('Verify protected source',lambda p,c:engine.protect(directory,case,path,p,c),saved)

    def backup():
        dest = snapshots.destination(box,'Choose private storage outside the project')
        if dest:
            job('Preview project backup',lambda p,c:engine.backup.preview(case.source,dest,p,c),
                lambda review:snapshots.review(w,review,completed=protect))

    def existing():
        path,_ = QFileDialog.getOpenFileName(box,'Choose a trusted source snapshot','','Snapshot (*.json)',
                                             options=QFileDialog.DontResolveSymlinks)
        if path:
            protect(path)

    def build():
        def built(path):
            job('Verify package against snapshot',lambda p,c:engine.attach(directory,case,path,p,c),saved)
        job('Review protected package contents',lambda p,c:engine.package_preview(case,p,c),
            lambda review:packaging.show(w,review,completed=built))

    def link():
        copies = engine.tracked(directory)
        if not copies:
            raise ValueError('Validate and track an existing copy in Migrations first.')
        choices = [f'#{key}   {root}   ·   {archive}' for key,root,archive in copies]
        selected,ok = QInputDialog.getItem(box,'Link tracked migration','Verify against the source snapshot',choices,0,False)
        if ok:
            key,_,archive = copies[choices.index(selected)]
            job('Match protected source to tracked ZIP',
                lambda p,c:engine.attach(directory,case,archive,p,c,copy=key),saved)

    def open_report():
        box.accept()
        validation.show(w,plan.report)

    def sign():
        if (plan.ready and not case.closed and all(b.isChecked() for b in attest)
                and w.confirm('Record retirement review?',f'{case.source}\n\nRepeat all checks and record your '
                    'three confirmations? Keep the original and the independent backup. No files will be deleted.')):
            job('Final migration verification',lambda p,c:engine.close(directory,plan,p,c,approved=True),saved)

    def back():
        box.accept()
        dashboard.launch(w,case.copy)

    def forget():
        if w.confirm('Forget this lifecycle?',f'{case.source}\n\nRemove this progress record and release its '
                     'snapshot retention pin? All files and the tracked destination history will remain.'):
            engine.forget(directory,case)
            back()

    step = plan.next_step
    if step==1:
        w.button(actions,'Create snapshot',backup,'primary')
        w.button(actions,'Use existing snapshot',existing)
    elif step in (2,3):
        if step==2:
            w.button(actions,'Build ZIP',build,'primary')
        else:
            w.button(actions,'Cross-device handoff',lambda:handoff.send(w,box,plan))
            w.button(actions,'Import ZIP',lambda:importer.launch(w,box,case.archive,case=case),'primary')
        w.button(actions,'Link tracked copy',link)
    if plan.report:
        w.button(actions,'Open validation',open_report)
    actions.addStretch()
    finish = w.button(actions,'Record sign-off',sign,'primary')
    finish.setAutoDefault(False)

    def selection():
        i = view.currentRow()
        if i<0:
            return
        stage = plan.stages[i]
        title.setText(f'{i+1:02}   /   {stage.title.upper()}')
        text = stage.detail
        if i==7 and plan.report:
            text += f'\n\nDestination\n{plan.report.root}\n\nPackage\n{case.archive}'
        if i in (2,7):
            text += f'\n\nOmitted source files · {len(plan.omitted):,}'
            if plan.omitted:
                text += '\n'+'\n'.join(plan.omitted)
        detail.setPlainText(text)
        for widget in attest:
            widget.setVisible(i==7 and plan.ready and not case.closed)
        finish.setVisible(i==7 and plan.ready and not case.closed)
        finish.setEnabled(all(widget.isChecked() for widget in attest))

    for widget in attest:
        widget.toggled.connect(selection)
    w.button(footer,'Forget lifecycle',forget)
    footer.addStretch()
    w.button(footer,'Migrations',back)
    def refresh():
        box.accept()
        load(w,case)

    w.button(footer,'Recheck',refresh)
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(selection)
    view.selectRow(step)
    selection()
    box.exec()
