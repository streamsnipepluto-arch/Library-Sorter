"""Local tracked copies, validation timeline and verified recovery handoff."""
from datetime import datetime, timezone
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import migration_history as engine
import migration_health as health


def reload_monitor(w):
    if hasattr(w,'migration_monitor'):
        w.migration_monitor.reload()


def timestamp(value):
    return datetime.fromtimestamp(value,timezone.utc).strftime('%b %d, %H:%M UTC')


def remember(w,report,action,receipt=None):
    # History is supplemental. A logging failure must never mask a completed operation.
    if hasattr(w,'directory'):
        try:
            engine.record(w.directory,report,action,receipt)
            reload_monitor(w)
        except (OSError,ValueError,engine.sqlite3.Error) as exc:
            w.warn(f'The project check finished. History could not be updated. {exc}')


def track(w,box,report,action):
    if w.confirm('Track this migration?',
            f'{report.root}\n\nSave the project and ZIP paths, fingerprint, timestamps, result counts '
            'and receipt paths in local history? Opening history checks these locations. '
            'Use Forget to remove the saved entry.'):
        engine.record(w.directory,report,action,track=True)
        box.accept()
        launch(w)


def launch(w,focus=None):
    directory = w.directory
    reload_monitor(w)
    w.job('Load migration history',lambda p,c:(engine.dashboard(directory,p,c),health.snapshot(directory)),
          lambda result:show(w,*result,focus=focus),True)


def show(w,entries,states=None,*,focus=None):
    states = states or {}
    import qt_migration_execution as execution
    import qt_migration_retention as retention
    import qt_migration_lifecycle as lifecycle
    import qt_migration_handoff as handoff
    import qt_migration_validation as validation
    box = QDialog(w)
    box.setWindowTitle('Migration history & recovery')
    box.resize(min(w.width(),1160),min(w.height(),825))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.35','eyebrow')
    heading = row(layout)
    label(heading,'Migration history & recovery','title').setWordWrap(False)
    heading.addStretch()

    def refresh():
        selected = current()
        box.accept()
        launch(w,selected.key if selected else None)

    def add():
        box.accept()
        validation.launch(w)

    import qt_migration_knowledge as knowledge
    w.button(heading,'Repair knowledge',lambda:knowledge.launch(w))
    w.button(heading,'Receive handoff',lambda:handoff.receive(w,box))
    w.button(heading,'Lifecycle',lambda:lifecycle.launch(w,box))
    w.button(heading,'Refresh',refresh)
    w.button(heading,'Validate copy',add,'primary')
    cards = row(layout)
    for title,n in [('TRACKED COPIES',len(entries)),('PENDING REVIEW',sum(bool(e.pending) for e in entries)),
                    ('HEALTH ALERTS',sum(bool(v.alert) for v in states.values())),
                    ('UNAVAILABLE',sum(e.status not in ('Available','Recovery review') for e in entries))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,f'{n:,}','metric')
    import qt_migration_preventative_history as preventative
    filters = row(layout)
    w.button(filters,'Preventative history',lambda:preventative.launch(w,box))
    search = QLineEdit()
    search.setPlaceholderText('Search project, ZIP or fingerprint')
    search_shortcut(search)
    filters.addWidget(search,1)
    scope = combo(filters,['All copies','Pending recovery','Repair receipts','Unavailable','Warnings','Health alerts','Monitored'])
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'TRACKED PROJECTS','eyebrow')
    view = table(left,['Project','Last health check','Access'],'Validate a copy and choose Track migration.')
    label(right,'RECOVERY DETAILS','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    receipts = combo(right,[])
    receipts.setMinimumContentsLength(20)
    receipts.setSizeAdjustPolicy(receipts.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    controls = row(layout)
    label(controls,'HEALTH CHECKS','eyebrow')
    interval = combo(controls,list(health.INTERVALS))
    schedule = label(controls,'')
    controls.addStretch()
    label(layout,'LOCAL TIMELINE   /   UTC','eyebrow')
    timeline = table(layout,['Event','Time','Files matched','Result'],'Select a tracked project.')
    timeline.setMaximumHeight(135)
    info = label(layout,'Health reflects the last check. Access checks paths only. Revalidate before recovery.')
    footer = row(layout)
    matches = []

    def current():
        i = view.currentRow()
        return matches[i] if 0<=i<len(matches) else None

    def configure():
        entry = current()
        minutes = health.INTERVALS[interval.currentText()]
        if entry and (not minutes or w.confirm('Schedule migration checks?',
                f'{entry.root}\n\nRead the ZIP, project files and repair backups {interval.currentText().lower()} '
                'while Library Sorter is open? The first check runs when free. Only local summaries are saved.')):
            health.configure(w.directory,entry.key,minutes)
            refresh()

    def run_now():
        entry = current()
        if entry:
            directory = w.directory
            box.accept()
            w.job('Check migration health',lambda p,c:health.check(directory,entry.key,p,c),
                  lambda _:launch(w,entry.key),True)

    def dismiss():
        entry = current()
        if entry and entry.key in states:
            health.acknowledge(w.directory,entry.key,states[entry.key].alert)
            refresh()

    apply = w.button(controls,'Set interval',configure)
    now = w.button(controls,'Check now',run_now)
    ack = w.button(controls,'Acknowledge',dismiss)

    def forget():
        entry = current()
        if entry and w.confirm('Forget migration?',f'{entry.root}\n\nRemove its local timeline, build repair history and linked lifecycle records? Their snapshot pins will be released. '
                              'Project files, ZIP, receipts and backups will remain.'):
            engine.forget(w.directory,entry.key)
            refresh()

    def check():
        entry = current()
        if not entry:
            return
        def done(report):
            remember(w,report,'Validated')
            validation.show(w,report)
        box.accept()
        w.job('Revalidate tracked copy',lambda p,c:engine.validate(entry,p,c),done,True)

    def undo():
        entry,receipt = current(),receipts.currentData()
        if not entry or not receipt or receipt not in entry.candidates or entry.pending:
            return
        if not w.confirm('Check this trusted repair receipt?',
                f'{receipt.path}\n\nVerify the project, ZIP and backups before choosing files? '
                'Only continue if you trust this receipt. No files will change during this check.'):
            return
        box.accept()
        w.job('Verify rollback availability',lambda p,c:engine.rollback(entry,receipt,p,c),
              lambda plan:execution.show(w,plan),True)

    import qt_migration_build_history as builds
    attempts = w.button(footer,'Build history',lambda:builds.launch(w,box,current()))
    remove = w.button(footer,'Forget',forget)
    footer.addStretch()
    cleanup = w.button(footer,'Evidence retention',lambda:retention.options(w,box,current()))
    rollback = w.button(footer,'Check rollback',undo)
    review = w.button(footer,'Revalidate',check,'primary')
    w.button(footer,'Close',box.reject)

    def receipt_changed():
        entry,receipt = current(),receipts.currentData()
        rollback.setEnabled(bool(entry and entry.status=='Available' and not entry.pending
                                 and receipt and receipt.kind=='Repair'))
        receipts.setToolTip(str(receipt.path) if receipt else '')

    def selection():
        entry = current()
        state = states.get(entry.key,health.Health()) if entry else health.Health()
        for control in (apply,now,interval):
            control.setEnabled(bool(entry))
        ack.setEnabled(bool(state.alert))
        interval.setCurrentText(next(k for k,v in health.INTERVALS.items() if v==state.minutes))
        schedule.setText(('Next '+timestamp(state.due) if state.due else 'Due when free')
                         if state.minutes else 'Manual only')
        attempts.setEnabled(bool(entry))
        remove.setEnabled(bool(entry))
        cleanup.setEnabled(bool(entry and entry.status=='Available' and entry.receipts
                                and not entry.pending and not entry.warnings))
        cleanup.setToolTip('Requires a tracked copy, ZIP and closed receipts without recovery warnings.')
        review.setEnabled(bool(entry and entry.status in ('Available','Recovery review')))
        review.setText('Revalidate for recovery' if entry and entry.pending else 'Revalidate')
        detail.clear()
        receipts.clear()
        timeline.setRowCount(0)
        if entry:
            lines = []
            if state.checked:
                lines = [state.status+'   ·   '+timestamp(state.checked),state.detail,'']
            lines.extend([str(entry.root),str(entry.archive),'SHA-256   '+entry.digest[:20]+'…',''])
            lines.extend(entry.warnings)
            if entry.pending:
                lines.append('Pending work · revalidate before recovery')
                lines.extend(str(path) for path in entry.pending)
            elif entry.status!='Available':
                lines.append('Reconnect the original location or validate a new copy.')
            else:
                lines.append('No pending journal detected.')
            lines.extend(f'{i:02}   {r.kind} · {r.path}' for i,r in enumerate(entry.receipts,1))
            detail.setPlainText('\n'.join(lines))
            for i,r in enumerate(entry.receipts,1):
                receipts.addItem(f'{i:02}   {r.kind}   ·   {r.count:,} files   ·   {r.stamp[:16].replace("T"," ")} UTC',r)
            fill(timeline,[(e.action,e.stamp[:19].replace('T',' '),f'{e.matched:,} / {e.expected:,}',e.integrity)
                           for e in entry.events])
            for i,e in enumerate(entry.events):
                if e.receipt:
                    timeline.item(i,0).setToolTip(e.receipt)
        if not receipts.count():
            receipts.addItem('No receipts found')
        receipts.setEnabled(bool(entry and entry.receipts))
        receipt_changed()

    def render():
        term = search.text().strip().casefold()
        mode = scope.currentIndex()
        matches[:] = [e for e in entries if term in f'{e.root} {e.archive} {e.digest}'.casefold()
                      and (True,e.pending,e.candidates,e.status not in ('Available','Recovery review'),e.warnings,
                           states.get(e.key,health.Health()).alert,states.get(e.key,health.Health()).minutes)[mode]]
        fill(view,[(e.root.name,('● ' if states.get(e.key,health.Health()).alert else '')
                    +states.get(e.key,health.Health()).status,e.status) for e in matches])
        if matches:
            view.selectRow(next((i for i,e in enumerate(matches) if e.key==focus),0))
        selection()
        if not entries:
            info.setText('Choose Validate copy, then Track migration in the validation report to start a timeline.')

    receipts.currentIndexChanged.connect(receipt_changed)
    view.itemSelectionChanged.connect(selection)
    scope.currentIndexChanged.connect(render)
    search.textChanged.connect(render)
    render()
    box.exec()
