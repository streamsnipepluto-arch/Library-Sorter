"""Compare shared interval limits and preview the cost of meeting them."""
from PySide6.QtWidgets import QDialog, QInputDialog, QPlainTextEdit, QVBoxLayout

from qt_tools import combo, fill, label, panel, row, table
import recovery_optimization as engine

BACKUP = engine.adaptive.schedules.INTERVALS
DRILL = engine.adaptive.drills.INTERVALS


def launch(w,parent):
    directory = w.directory
    parent.accept()
    w.job('Evaluate recovery policies',lambda p,c:engine.scan(directory,p,c),lambda report:show(w,report),True)


def describe(group,impact):
    lines = []
    if impact.relaxed:
        lines += ['WEAKER LIMITS · '+', '.join(impact.relaxed),'Longer protection gaps would be allowed.','']
    for advice,units in ((group.backup,BACKUP),(group.drill,DRILL)):
        a = advice
        lines.extend([f'{a.kind.upper()}   /   {units[a.limit]}   →   Suggested {units[a.suggested]}',
                      f'{a.cleared} cleared · {a.recurring} recurring · {a.persistent} still open · {a.excluded} excluded',
                      a.reason,''])
    if impact.blocked:
        lines.append('EXCLUDED FROM ESTIMATES')
        for source,kind,vault,state in impact.blocked:
            lines.append(f'{kind} · {state} · {source}  {vault}')
        lines.append('')
    lines.append('SCHEDULES ABOVE PREVIEW LIMITS')
    for r,target in impact.changes:
        lines.extend([f'{r.kind} · {r.interval(r.current)} → {r.interval(target)}',r.source+'  /  '+r.vault])
    if not impact.changes:
        lines.append('No changes needed among eligible schedules.')
    return '\n'.join(lines)


def show(w,report):
    import qt_recovery_effectiveness as effectiveness
    box = QDialog(w)
    box.setWindowTitle('Recovery policy optimization')
    box.resize(min(w.width(),1280),min(w.height(),850))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   RECOVERY   /   05.50','eyebrow')
    header = row(layout)
    label(header,'Policy optimization','title').setWordWrap(False)
    header.addStretch()
    w.button(header,'Effectiveness',lambda:effectiveness.launch(w,box))
    w.button(header,'Refresh',lambda:launch(w,box))
    cards = row(layout)
    numbers = []
    for text in ('PROJECTS','SCHEDULES TO CHANGE','EXCLUDED','EXTRA BACKUPS / 30 DAYS','EXTRA DRILLS / 30 DAYS'):
        card = panel(cards)
        label(card,text,'eyebrow')
        numbers.append(label(card,'—','metric'))
    label(layout,'Estimated runs to meet the preview limits. Faster schedules stay unchanged. Missing and blocked schedules are excluded.')
    columns = row(layout)
    left,right = panel(columns,5),panel(columns,7)
    label(left,'ASSIGNED POLICIES','eyebrow')
    view = table(left,['Policy','Projects','Recurring','Open'],'Assign a policy in Recovery policies to start.')
    fill(view,[(g.policy.name,len(g.sources),g.backup.recurring+g.drill.recurring,
                g.backup.persistent+g.drill.persistent) for g in report.groups])
    label(right,'PREVIEW MAXIMUM INTERVALS','eyebrow')
    controls = row(right)
    label(controls,'Backup')
    backup = combo(controls,list(BACKUP.values()))
    label(controls,'Drill')
    drill = combo(controls,list(DRILL.values()))
    choices = row(right)
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail,1)
    footer = row(layout)
    label(footer,'Saving creates an unassigned copy. Existing schedules, retention and project assignments stay unchanged.')
    footer.addStretch()

    def current():
        i = view.currentRow()
        return report.groups[i] if i>=0 else None

    def preview():
        return engine.simulate(current(),tuple(BACKUP)[backup.currentIndex()],tuple(DRILL)[drill.currentIndex()])

    def update():
        group = current()
        if not group:
            return
        result = preview()
        for field,value in zip(numbers,(len(group.sources),len(result.changes),len(result.blocked),
                f'+{result.extra_backups:g}',f'+{result.extra_drills:.1f}')):
            field.setText(str(value))
        detail.setPlainText(describe(group,result))
        save.setEnabled(result.candidate!=group.policy)

    def choose(suggested):
        group = current()
        if group:
            backup.setCurrentText(BACKUP[group.backup.suggested if suggested else group.policy.hours])
            drill.setCurrentText(DRILL[group.drill.suggested if suggested else group.policy.days])
            update()

    def store():
        group,result = current(),preview()
        candidate = result.candidate
        name,ok = QInputDialog.getText(box,'Save policy copy','New policy name')
        if not ok:
            return
        message = (f'{name}\nBackup · {BACKUP[candidate.hours]}\nDrill · {DRILL[candidate.days]}\n'
                   f'Keep {candidate.newest} newest and {candidate.age} days · Minimum {candidate.minimum}/75\n'
                   'No projects will be assigned.')
        if result.relaxed:
            message += '\nWeaker limits · '+', '.join(result.relaxed)
        if w.confirm('Create unassigned policy?',message):
            engine.save_copy(w.directory,report,group,candidate.hours,candidate.days,name,confirmed=True)
            launch(w,box)

    w.button(choices,'Current limits',lambda:choose(False))
    w.button(choices,'Suggested limits',lambda:choose(True))
    save = w.button(footer,'Save policy copy',store,'primary')
    save.setEnabled(False)
    w.button(footer,'Close',box.reject)
    backup.currentIndexChanged.connect(update)
    drill.currentIndexChanged.connect(update)
    view.itemSelectionChanged.connect(lambda:choose(True))
    if report.groups:
        view.selectRow(0)
    else:
        backup.setEnabled(False)
        drill.setEnabled(False)
    box.exec()
