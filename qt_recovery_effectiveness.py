"""Project-level outcomes, separated from schedule write success."""
from pathlib import PureWindowsPath
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

from qt_recovery_execution import stamp
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import recovery_effectiveness as engine


def duration(seconds):
    if seconds is None:
        return '—'
    if seconds<60:
        return '<1 min'
    if seconds<3600:
        return f'{int(seconds//60)} min'
    if seconds<86400:
        return f'{seconds/3600:.1f} h'
    return f'{seconds/86400:.1f} d'


def details(result):
    r = result.receipt
    lines = [r.source,r.policy,r.vault,'',r.kind+' · '+r.change,
             'Applied · '+stamp(r.stamp/1e9)]
    f = result.finding
    if f:
        lines.append('Gap first seen · '+stamp(f.first))
        if f.ended is not None:
            lines.append(f.outcome+' · '+stamp(f.ended))
        else:
            lines.append('Last observed · '+stamp(f.last))
    if result.recurrence is not None:
        lines.append('Returned · '+stamp(result.recurrence))
    if result.rollback:
        lines.extend(['Rolled back · '+stamp(result.rollback.stamp/1e9),result.rollback.token])
    lines.extend(['',result.state,result.guidance,'','Receipt',r.token])
    return '\n'.join(lines)


def launch(w,parent):
    directory = w.directory
    parent.accept()
    w.job('Review remediation effectiveness',lambda p,c:engine.scan(directory,p,c),lambda items:show(w,items),True)


def show(w,items):
    import qt_recovery_execution as execution
    import qt_recovery_optimization as optimization
    import qt_recovery_drift as drift
    box = QDialog(w)
    box.setWindowTitle('Remediation effectiveness')
    box.resize(min(w.width(),1280),min(w.height(),830))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   RECOVERY   /   05.49','eyebrow')
    header = row(layout)
    label(header,'Remediation effectiveness','title').setWordWrap(False)
    header.addStretch()
    w.button(header,'Optimize',lambda:optimization.launch(w,box))
    w.button(header,'Receipts',lambda:execution.launch(w,box))
    w.button(header,'Refresh',lambda:launch(w,box))
    w.button(header,'Run compliance check',lambda:drift.launch(w,box),'primary')
    cards = row(layout)
    values = []
    for title in ('CHANGES','CLEARED / ASSESSED','RECURRING','PENDING','MEDIAN TO CLEAR'):
        card = panel(cards)
        label(card,title,'eyebrow')
        values.append(label(card,'','metric'))
    label(layout,'Assessed includes cleared, recurring and still open interval gaps. Median includes gaps that later returned.')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search project, vault or receipt')
    search_shortcut(search)
    bar.addWidget(search,1)
    policies = sorted({r.receipt.policy for r in items})
    policy = combo(bar,['All policies',*policies])
    kind = combo(bar,['All schedules','Backup','Drill'])
    state = combo(bar,['All outcomes',*engine.GUIDANCE])
    columns = row(layout)
    left,right = panel(columns,7),panel(columns,4)
    label(left,'CORRECTION HISTORY','eyebrow')
    view = table(left,['Project','Schedule','Outcome','To clear'],'No matching corrections.')
    label(right,'EVIDENCE AND NEXT STEP','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail,1)
    visible = []
    def select():
        i = view.currentRow()
        detail.setPlainText(details(visible[i]) if 0<=i<len(visible) else '')
    def refresh():
        term = search.text().strip().casefold()
        visible.clear()
        for item in items:
            r = item.receipt
            if ((not policy.currentIndex() or r.policy==policy.currentText())
                    and (not kind.currentIndex() or r.kind==kind.currentText())
                    and (not state.currentIndex() or item.state==state.currentText())
                    and term in ' '.join((r.source,r.vault,r.token)).casefold()):
                visible.append(item)
        cleared,assessed,delay = engine.metrics(visible)
        for widget,value in zip(values,(len(visible),f'{cleared} / {assessed}' if assessed else '—',
                sum(i.state=='Recurring' for i in visible),sum(i.state=='Pending' for i in visible),duration(delay))):
            widget.setText(str(value))
        fill(view,[(PureWindowsPath(i.receipt.source).name,i.receipt.kind,i.state,duration(i.elapsed)) for i in visible])
        if visible:
            view.selectRow(0)
        select()
    footer = row(layout)
    label(footer,'Based on retained project observations. A cleared interval does not verify a restore.')
    footer.addStretch()
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(select)
    for picker in (policy,kind,state):
        picker.currentIndexChanged.connect(refresh)
    search.textChanged.connect(refresh)
    refresh()
    box.exec()
