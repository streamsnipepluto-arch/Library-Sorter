"""One review queue for project recovery. Actions delegate to the owning workflow."""
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

import project_recovery_center as engine
from qt_project_backup import destination
from qt_tools import combo, fill, label, panel, row, search_shortcut, table


def launch(w,parent=None,locations=(),verify=False):
    if parent:
        parent.accept()
    w.job('Verify recovery vaults' if verify else 'Read project recovery records',
          lambda p,c:engine.scan(w.directory,p,c,locations=locations,verify=verify),
          lambda report:show(w,report,locations),True)


def route(w,box,item):
    if item.area=='Migration':
        import qt_migration_history
        box.accept()
        qt_migration_history.launch(w,item.ref)
    elif item.area=='Preventative':
        import qt_migration_preventative_history
        qt_migration_preventative_history.launch(w,box,item.ref)
    elif item.area=='Build':
        import qt_migration_build_history
        qt_migration_build_history.launch(w,box,*item.ref)
    elif item.ref is None:
        import qt_project_schedule
        qt_project_schedule.show(w,box)
    else:
        import qt_backup_dashboard
        box.accept()
        qt_backup_dashboard.load(w,item.ref.parent.parent,selected=item.ref)


def show(w,report,locations=()):
    box = QDialog(w)
    box.setWindowTitle('Project recovery center')
    box.resize(min(w.width(),1240),min(w.height(),800))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.40','eyebrow')
    heading = row(layout)
    label(heading,'Project recovery center','title').setWordWrap(False)
    heading.addStretch()

    def add():
        location = destination(box,'Include a backup vault or its parent in this review')
        if location:
            launch(w,box,(*locations,location))

    import qt_project_recovery_assessment as assessment
    import qt_recovery_policies as policies
    w.button(heading,'Policies',lambda:policies.launch(w,box,tuple({i.project for i in report.items if i.area=='Backup' and i.ref and i.status!='Invalid index'})))
    w.button(heading,'Assess readiness',lambda:assessment.launch(w,box))
    w.button(heading,'Add vault',add)
    verify = w.button(heading,'Verify vaults',lambda:launch(w,box,locations,True))
    verify.setEnabled(bool(report.vaults))
    w.button(heading,'Refresh',lambda:launch(w,box,locations))
    priorities = report.priorities
    cards = row(layout)
    for title,count in [('PROJECTS / ZIPS',len(priorities)),('URGENT',list(priorities.values()).count(0)),
                        ('REVIEW',list(priorities.values()).count(1)),('UNCHECKED',list(priorities.values()).count(2))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(count),'metric')
    if report.warnings:
        w.button(layout,f'Partial results · {len(report.warnings)} source warnings',
                 lambda:w.report('Recovery sources','\n'.join(report.warnings)))
    label(layout,f'Vaults in scope  {len(report.vaults)}. Each project counts once at its highest priority. '
          'Recorded outcomes can be out of date.')
    filters = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search project, path, status or fingerprint')
    search_shortcut(search)
    filters.addWidget(search,1)
    area = combo(filters,['All workflows',*engine.AREAS])
    priority = combo(filters,['All priorities',*engine.LEVELS])
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'RECOVERY QUEUE','eyebrow')
    view = table(left,['Priority','Project / ZIP','Workflow','Status'],'No matching records. Add a vault or review tracked migrations.')
    label(right,'PROJECT HEALTH AND NEXT STEP','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    footer = row(layout)
    visible = []
    related = {}
    for item in report.items:
        related.setdefault(item.project,{}).setdefault(item.area,item)

    def current():
        i = view.currentRow()
        return visible[i] if 0<=i<len(visible) else None

    def select():
        item = current()
        review.setEnabled(bool(item))
        if not item:
            detail.clear()
            review.setText('Review')
            return
        action = 'Verify snapshot' if item.area=='Backup' and item.ref else 'Backup schedules' if item.area=='Backup' else 'Review '+item.area.lower()
        review.setText(action)
        lines = [item.project,'','NEXT STEP',item.advice,'','HIGHEST PRIORITY BY WORKFLOW']
        for name in engine.AREAS:
            other = related[item.project].get(name)
            if other:
                lines.append(name+'   /   '+engine.LEVELS[other.rank]+'   ·   '+other.status)
        lines.extend(['','SELECTED RECORD',item.detail])
        detail.setPlainText('\n'.join(lines))

    def refresh():
        visible.clear()
        term = search.text().strip().casefold()
        for item in report.items:
            if area.currentIndex() and item.area!=area.currentText():
                continue
            if priority.currentIndex() and item.rank+1!=priority.currentIndex():
                continue
            if term in ' '.join((item.project,item.status,item.detail)).casefold():
                visible.append(item)
        fill(view,[(engine.LEVELS[i.rank],i.name[:26],i.area,i.status[:26]) for i in visible])
        if visible:
            view.selectRow(0)
        select()

    review = w.button(footer,'Review',lambda:route(w,box,current()),'primary')
    import qt_recovery_drills as drills
    w.button(footer,'Recovery drills',lambda:drills.show(w))
    footer.addStretch()
    label(footer,'Review opens the existing workflow. Repairs and restores require separate approval.')
    w.button(footer,'Close',box.accept)
    view.itemSelectionChanged.connect(select)
    search.textChanged.connect(refresh)
    area.currentIndexChanged.connect(refresh)
    priority.currentIndexChanged.connect(refresh)
    refresh()
    box.exec()
