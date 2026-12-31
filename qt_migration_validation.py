"""Post-import validation and independent reruns against a chosen package."""
from pathlib import Path
from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QVBoxLayout

import migration_validation as engine
import qt_migration_history as history
from qt_project_backup import destination
from qt_tools import combo, fill, label, panel, row, search_shortcut, table

PAGE = 100


def launch(w):
    filename, _ = QFileDialog.getOpenFileName(w, 'Choose the original migration ZIP', '',
                                              'Migration ZIP (*.zip)', options=QFileDialog.DontResolveSymlinks)
    if filename:
        folder = destination(w, 'Select the restored project folder itself')
        if folder:
            run(w, Path(filename), Path(folder))


def run(w, archive, root, plan=None, fingerprint=None, tools=None):
    title = 'Copy imported · validating files' if plan else 'Validate project copy'
    def done(report):
        history.remember(w,report,'Imported' if plan else 'Validated')
        show(w,report,tools,imported=bool(plan))
    w.job(title, lambda p,c: engine.validate(archive,root,p,c,plan=plan,fingerprint=fingerprint),
          done, True)


def show(w, report, tools=None, *, imported=False):
    import qt_migration_repair as repair
    import qt_migration_environment as environment
    box = QDialog(w)
    box.setWindowTitle('Post-migration validation')
    box.resize(min(w.width(), 1100), min(w.height(), 800))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20, 16, 20, 16)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.18', 'eyebrow')
    heading = row(layout)
    label(heading, 'Post-migration validation', 'title').setWordWrap(False)
    heading.addStretch()
    label(heading, report.integrity.upper(), 'eyebrow').setWordWrap(False)
    label(layout, f'Project    ·    {report.root}')
    label(layout, f'{report.archive.name}    ·    SHA-256   {report.digest[:16]}…    ·    {report.checked}')
    cards = row(layout)
    for title, value in [('MATCHED FILES',f'{report.matched:,} / {report.expected:,}'),
                         ('FILE FINDINGS',f'{len(report.issues):,}'),
                         ('DEPENDENCY REVIEW',f'{report.pending:,} / {len(report.dependencies):,}'),
                         ('BUILD TEST', 'Not run')]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,value,'metric')
    filters = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search paths, packages or results')
    search_shortcut(search)
    filters.addWidget(search,1)
    scope = combo(filters,['All checks','File findings','Dependencies','Environment'])
    view = table(layout,['File or requirement','Category','Result'],
                 'No findings for this selection.')
    controls = row(layout)
    count = label(controls,'')
    controls.addStretch()
    w.button(controls,'Environment setup',lambda:environment.launch(w,box,report))
    w.button(controls,'Track migration',lambda:history.track(w,box,report,'Imported' if imported else 'Tracked'))
    detail = label(layout,'')
    label(layout,'Dependency checks use root node_modules and local Python environments. External installs may be absent from this list.')
    label(layout,'Keep the ZIP and original project. Verify private settings, history and assets, then build, test and launch the copy.')
    footer = row(layout)
    rows = [('File findings', finding) for finding in report.issues]
    rows.extend(('Dependencies', finding) for finding in report.dependencies)
    info = report.declarations
    for state, values in [('Declared',info.runtime), ('Blocker',info.blockers),
                          ('Review',info.review), ('Incomplete',info.gaps)]:
        for value in values:
            rows.append(('Environment',engine.Finding(value,state,
                value if state!='Declared' else 'Declared in the package. Confirm runtime availability separately.')))
    page = []
    offset = 0

    def selection():
        i = view.currentRow()
        detail.setText(page[i][1].detail if 0 <= i < len(page) else 'Select a row for details.')

    def render(start=0):
        nonlocal offset
        offset = start
        term = search.text().casefold()
        mode = scope.currentText()
        matches = [(group,f) for group,f in rows if (mode=='All checks' or mode==group)
                   and term in (f.name+' '+f.state+' '+f.detail).casefold()]
        page[:] = matches[start:start+PAGE]
        fill(view,[(f.name,group,f.state) for group,f in page])
        if page:
            view.selectRow(0)
        selection()
        previous.setEnabled(start>0)
        following.setEnabled(start+PAGE<len(matches))
        count.setText(f'{start+bool(page)}–{start+len(page)} of {len(matches):,}')

    def save():
        folder = destination(box,'Save private JSON report outside the restored project')
        if folder:
            path = engine.save(report,folder)
            message.setText('Saved '+path.name)

    def rerun():
        box.accept()
        run(w,report.archive,report.root,fingerprint=report.digest)

    previous = w.button(controls,'Previous',lambda:render(offset-PAGE))
    following = w.button(controls,'Next',lambda:render(offset+PAGE))
    view.itemSelectionChanged.connect(selection)
    scope.currentTextChanged.connect(lambda _:render())
    search.textChanged.connect(lambda _:render())
    message = label(footer,'Reports include relative paths and package names.')
    footer.addStretch()
    if report.interrupted:
        import qt_migration_recovery as recovery
        message.setText(f'Recovery review required · {len(report.interrupted)} candidate(s)')
        message.setToolTip('\n'.join(map(str,report.interrupted)))
        w.button(footer,'Review recovery',lambda:recovery.launch(w,box,report),'primary')
    else:
        w.button(footer,'Repair plan',lambda:repair.launch(w,box,report,tools),'primary')
    w.button(footer,'Validate again',rerun)
    w.button(footer,'Save report',save)
    w.button(footer,'Close',box.reject)
    render()
    box.exec()
