"""Bulk project assignment and editable, reusable recovery requirements."""
from pathlib import PureWindowsPath

from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout,
                               QLineEdit, QPlainTextEdit, QSpinBox, QVBoxLayout)

import recovery_policies as engine
from qt_tools import combo, fill, label, panel, row, search_shortcut, table


def describe(p):
    return (f'{p.name}\nBackup · {engine.schedules.INTERVALS[p.hours]} or faster\n'
            f'Drill · {engine.drills.INTERVALS[p.days]} or faster\n'
            f'Keep newest {p.newest} and last {p.age} days\nMinimum drill evidence · {p.minimum}/75')


def editor(parent,base,creating):
    box = QDialog(parent)
    box.setWindowTitle('New recovery policy' if creating else 'Edit recovery policy')
    layout = QVBoxLayout(box)
    form = QFormLayout()
    layout.addLayout(form)
    name = QLineEdit('' if creating else base.name)
    name.setMaxLength(48)
    name.setReadOnly(not creating)
    form.addRow('Name',name)
    def interval(title,options,value):
        line = row(layout)
        label(line,title)
        field = combo(line,list(options.values()))
        field.setCurrentText(options[value])
        return field
    hours = interval('Maximum backup interval',engine.schedules.INTERVALS,base.hours)
    days = interval('Maximum drill interval',engine.drills.INTERVALS,base.days)
    def number(title,low,high,value):
        field = QSpinBox()
        field.setRange(low,high)
        field.setValue(value)
        form.addRow(title,field)
        return field
    newest = number('Keep newest snapshots',1,100000,base.newest)
    age = number('Keep recent days',0,36500,base.age)
    minimum = number('Minimum drill score / 75',0,75,base.minimum)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    if box.exec()==QDialog.Accepted:
        return engine.Policy(name.text().strip(),tuple(engine.schedules.INTERVALS)[hours.currentIndex()],
                             tuple(engine.drills.INTERVALS)[days.currentIndex()],newest.value(),age.value(),minimum.value())


def launch(w,parent,extra=(),focus=None):
    directory = w.directory
    parent.accept()
    w.job('Review recovery policies',lambda p,c:engine.scan(directory,p,c,extra=extra),
          lambda report:show(w,report,extra,focus),True)


def show(w,report,extra=(),focus=None):
    import qt_adaptive_recovery as adaptive
    import qt_recovery_drift as drift
    import qt_recovery_optimization as optimization
    box = QDialog(w)
    box.setWindowTitle('Recovery policies')
    box.resize(min(w.width(),1250),min(w.height(),830))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.45','eyebrow')
    header = row(layout)
    label(header,'Recovery policies','title')
    header.addStretch()
    w.button(header,'Optimize',lambda:optimization.launch(w,box))
    w.button(header,'Compliance',lambda:drift.launch(w,box,extra))
    w.button(header,'Adaptive scheduling',lambda:adaptive.launch(w,box))
    w.button(header,'Refresh',lambda:launch(w,box,extra))
    cat = report.catalog
    cards = row(layout)
    for title,count in [('PROJECTS',len(report.projects)),('POLICIES',len(cat.policies)),
                        ('REVIEW',sum(p.state=='Review' for p in report.projects)),
                        ('UNASSIGNED',sum(not p.policy for p in report.projects))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(count),'metric')
    if report.warnings:
        w.button(layout,'Incomplete coverage · View warnings',lambda:w.report('Coverage','\n'.join(report.warnings)))
    label(layout,'On target reflects recorded schedules and drill evidence. Use Adaptive scheduling to approve timing changes separately.')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Filter projects by path, policy or issue')
    search_shortcut(search)
    bar.addWidget(search,1)
    scope = combo(bar,['All projects','Review','Unassigned','On target'])
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'PROJECT ASSIGNMENTS','eyebrow')
    view = table(left,['Project','Assigned policy','Status'],'No matching projects. Register a project or add a backup vault in Recovery center.')
    view.setSelectionMode(QAbstractItemView.ExtendedSelection)
    selectbar = row(left)
    count = label(selectbar,'')
    selectbar.addStretch()
    w.button(selectbar,'Select visible',view.selectAll)
    label(right,'POLICY TO ASSIGN','eyebrow')
    picker = combo(right,[p.name for p in cat.policies])
    if focus:
        picker.setCurrentText(focus)
    requirements = label(right,'')
    tools = row(right)
    label(right,'SELECTION AND FINDINGS','eyebrow')
    info = QPlainTextEdit()
    info.setReadOnly(True)
    right.addWidget(info,1)
    footer = row(layout)
    visible = []

    def chosen():
        return cat.policies[picker.currentIndex()]

    def selection():
        return [visible[i.row()] for i in view.selectionModel().selectedRows() if i.row()<len(visible)]

    def update():
        selected = selection()
        p = chosen()
        custom = p not in engine.PRESETS
        edit.setEnabled(custom)
        remove.setEnabled(custom and p.name not in cat.assignments.values())
        assign.setEnabled(any(item.policy!=p for item in selected))
        clear.setEnabled(any(item.policy for item in selected))
        count.setText(f'{len(selected)} selected · {len(visible)} visible')
        requirements.setText(describe(p))
        lines = []
        for item in selected:
            lines.extend([item.source,item.policy.name if item.policy else 'Unassigned',*item.issues,*item.evidence,''])
        info.setPlainText('\n'.join(lines))

    def refresh():
        view.clearSelection()
        term = search.text().strip().casefold()
        visible[:] = [p for p in report.projects if (not scope.currentIndex() or p.state==scope.currentText())
                      and term in ' '.join((p.source,p.policy.name if p.policy else '',*p.issues)).casefold()]
        fill(view,[(PureWindowsPath(p.source).name,p.policy.name if p.policy else '—',p.state) for p in visible])
        if visible:
            view.selectRow(0)
        update()

    def commit(title,message,focus_name,**changes):
        notice = 'This changes policy requirements only. It never enrolls projects, retimes jobs or deletes backups.'
        if message.count('\n')>12 or len(message)>900:
            review = QDialog(box)
            review.setWindowTitle(title)
            review.resize(710,520)
            body = QVBoxLayout(review)
            label(body,title,'title')
            affected = QPlainTextEdit()
            affected.setReadOnly(True)
            affected.setPlainText(message)
            body.addWidget(affected)
            label(body,notice)
            buttons = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
            buttons.button(QDialogButtonBox.Cancel).setDefault(True)
            buttons.accepted.connect(review.accept)
            buttons.rejected.connect(review.reject)
            body.addWidget(buttons)
            if review.exec()!=QDialog.Accepted:
                return
        elif not w.confirm(title,message+'\n\n'+notice):
            return
        engine.save(w.directory,cat,approved=True,**changes)
        launch(w,box,extra,focus_name)

    def apply(clear_policy=False):
        p = None if clear_policy else chosen()
        paths = sorted(item.source for item in selection() if item.policy!=p)
        if not paths:
            return
        summary = describe(p) if p else 'Remove assigned limits. Manual retention settings will apply.'
        if any(cat.get(s) for s in paths):
            summary += '\nExisting requirements will be replaced, including retention limits.'
        commit(f'Change policy for {len(paths)} project(s)?',summary+'\n\n'+'\n'.join(paths),
               p.name if p else None,sources=paths,assign=p.name if p else None)

    def customize(create):
        base = chosen()
        p = editor(box,base,create)
        if p:
            if create and any(p.name.casefold()==other.name.casefold() for other in cat.policies):
                raise ValueError('Use a unique policy name.')
            affected = sorted(s for s,n in cat.assignments.items() if n==p.name)
            commit(f'Save policy for {len(affected)} existing assignment(s)?',describe(p)+'\n\n'+'\n'.join(affected),
                   p.name,profile=p)

    w.button(tools,'New from policy',lambda:customize(True))
    edit = w.button(tools,'Edit',lambda:customize(False))
    remove = w.button(tools,'Delete',lambda:commit('Delete unused policy?',chosen().name,None,remove=chosen().name))
    assign = w.button(footer,'Assign policy',apply,'primary')
    clear = w.button(footer,'Unassign',lambda:apply(True))
    footer.addStretch()
    label(footer,'One policy per exact project path across vaults. Retention limits apply at the next preview.')
    w.button(footer,'Close',box.reject)
    search.textChanged.connect(refresh)
    scope.currentIndexChanged.connect(refresh)
    view.itemSelectionChanged.connect(update)
    picker.currentIndexChanged.connect(update)
    refresh()
    box.exec()
