"""Source and destination reviews for a user-carried migration folder."""
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QPlainTextEdit, QVBoxLayout
from qt_project_backup import destination
from qt_tools import label, panel, row
import migration_handoff as engine


def choose(box,title):
    name,_ = QFileDialog.getOpenFileName(box,title,'','JSON record (*.json)',
                                        options=QFileDialog.DontResolveSymlinks)
    return name


def send(w,parent,plan):
    import qt_migration_lifecycle as lifecycle
    case = plan.case
    directory = w.directory
    request,_ = engine.active(directory,case)
    box = QDialog(parent)
    box.setWindowTitle('Cross-device handoff')
    box.resize(780,410)
    layout = QVBoxLayout(box)
    label(layout,'MIGRATION   /   SOURCE   /   05.26','eyebrow')
    label(layout,'Send a project copy','title')
    label(layout,str(case.archive))
    label(layout,'Transfer the entire exported folder privately. On the other PC, open Storage → Migrations '
          '→ Receive handoff. Compare the full record fingerprint through a separate trusted channel.')
    label(layout,'Active transfer   ·   '+request['transfer'] if request else 'No active transfer')
    label(layout,'Return the destination completion JSON here for review. Both records are unsigned.')
    actions = row(layout)

    def export():
        folder = destination(box,'Save the private handoff folder')
        if not folder or not w.confirm('Export unencrypted project ZIP?',
                'This creates a copy of the entire ZIP and a portable request. '
                'Any previous transfer for this lifecycle will be superseded.'):
            return
        def done(packet):
            w.report('Transfer folder ready',f'Copy this entire folder privately.\n{packet.record.parent}\n\n'
                     f'Record fingerprint · SHA-256\n{engine.fingerprint(packet.request)}')
            lifecycle.load(w,case)
        box.accept()
        parent.accept()
        w.job('Verify and export handoff',lambda p,c:engine.export(directory,case,folder,p,c),done,True)

    def returned():
        path = choose(box,'Review returned completion JSON')
        if not path:
            return
        evidence = engine.inspect(directory,case,path)
        data = evidence.data
        if not w.confirm('Trust destination evidence and sign off?',
                f'Transfer {data["transfer"]}\n{data["files"]:,} files reported matched at {data["checked"]}. '
                f'{data["omitted"]:,} files omitted.\n\nReceipt fingerprint · SHA-256\n{evidence.fingerprint}\n\n'
                'Confirm you compared this fingerprint with the recipient independently, reviewed omissions, '
                'confirmed their build and launch tests, and tested an independent backup restore. '
                'The remote copy cannot be inspected from here. Sign-off keeps the source intact.'):
            return
        box.accept()
        parent.accept()
        w.job('Recheck source and record sign-off',
              lambda p,c:engine.accept(directory,case,evidence,p,c,approved=True),
              lambda saved:lifecycle.load(w,saved),True)

    w.button(actions,'Export folder',export,'primary')
    w.button(actions,'Review returned receipt',returned).setEnabled(bool(request))
    w.button(actions,'Close',box.reject)
    box.exec()


def receive(w,parent):
    path = choose(parent,'Select handoff.json beside project.zip')
    if path:
        parent.accept()
        w.job('Verify transferred package',lambda p,c:engine.receive(path,p,c),
              lambda packet:show(w,packet),True)


def verify(w,packet,root):
    directory = w.directory
    def done(report):
        import qt_migration_history
        qt_migration_history.reload_monitor(w)
        show(w,packet,report)
    w.job('Validate handoff copy',lambda p,c:engine.verify_copy(directory,packet,root,p,c),done,True)


def show(w,packet,report=None):
    import qt_migration_import as importer
    import qt_migration_validation as validation
    directory = w.directory
    box = QDialog(w)
    box.setWindowTitle('Receive handoff')
    box.resize(min(w.width(),1080),min(w.height(),730))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    request = packet.request
    label(layout,'STORAGE   /   MIGRATIONS   /   05.26','eyebrow')
    label(layout,'Cross-device handoff','title')
    label(layout,'Transfer   ·   '+request['transfer'])
    cards = row(layout)
    for name,value in [('PACKAGE','Verified'),('FILES',f'{request["files"]:,}'),
                       ('OMITTED',f'{request["omitted"]:,}'),('DESTINATION',report.integrity if report else 'Unchecked')]:
        card = panel(cards)
        label(card,name,'eyebrow')
        label(card,value,'metric')
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'TRANSFER RECORD','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    detail.setPlainText(f'Record fingerprint · SHA-256\n{engine.fingerprint(request)}\n\n'
                        f'ZIP fingerprint · SHA-256\n{request["package"]}\n\nPackage\n{packet.archive}'
                        + (f'\n\nDestination\n{report.root}' if report else ''))
    left.addWidget(detail)
    label(right,'DESTINATION REVIEW','eyebrow')
    label(right,'Compare the record fingerprint with the sender independently. Keep both transfer files together.')
    if report:
        label(right,f'{report.matched:,} of {report.expected:,} files match. {report.pending:,} dependency checks need review.')
    else:
        label(right,'Import into a new folder or check an existing copy. Validation saves a local migration record.')
    right.addStretch()
    trust = QCheckBox('I compared the fingerprint and trust the sender.')
    tests = QCheckBox('I checked settings, dependencies, build and launch.')
    for checkbox in (trust,tests):
        checkbox.setStyleSheet('QCheckBox {padding: 6px; background: transparent;} '
                               'QCheckBox::indicator {width: 14px; height: 14px; border: 1px solid #aaa;} '
                               'QCheckBox::indicator:checked {background: #eee;}')
        right.addWidget(checkbox)
    tests.setVisible(bool(report))
    label(layout,'Records are unsigned. A completion receipt reports a point-in-time check and never deletes the source.')
    actions = row(layout)

    def existing():
        folder = destination(box,'Select the restored project itself')
        if folder and w.confirm('Track this destination?',f'Validate {folder} and save local paths and results?'):
            box.accept()
            verify(w,packet,folder)

    def complete():
        folder = destination(box,'Save completion JSON outside the restored project')
        if not folder or not w.confirm('Export destination evidence?',
                'Repeat the checks and export file counts, fingerprints, time and your manual confirmation?'):
            return
        box.accept()
        w.job('Revalidate and export receipt',
              lambda p,c:engine.complete(directory,packet,report,folder,p,c,approved=True),
              lambda result:w.report('Return this receipt',f'{result.path}\n\nShare this fingerprint independently '
                                     f'with the sender.\n\nSHA-256\n{result.fingerprint}'),True)

    if report:
        def open_report():
            box.accept()
            validation.show(w,report)
        w.button(actions,'Open validation',open_report)
        primary = w.button(actions,'Export completion receipt',complete,'primary')
    else:
        primary = w.button(actions,'Import ZIP',lambda:importer.launch(w,box,packet.archive,packet=packet),'primary')
    check = w.button(actions,'Verify existing copy',existing)
    actions.addStretch()
    w.button(actions,'Close',box.reject)

    def update():
        check.setEnabled(trust.isChecked())
        clear = not report or (tests.isChecked() and not report.issues and not report.interrupted
                               and not report.declarations.blockers and not report.declarations.gaps)
        primary.setEnabled(trust.isChecked() and clear)

    trust.toggled.connect(update)
    tests.toggled.connect(update)
    update()
    box.exec()
