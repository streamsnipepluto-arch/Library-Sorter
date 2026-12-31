"""Review a project's recovery steps before taking any separate action."""
from pathlib import PureWindowsPath
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

from duplicates import size_text
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import recovery_remediation as engine


def describe(plan):
    lines = [plan.source,plan.policy.name+'  ·  '+plan.priority,'','FINDINGS']
    lines.extend(detail for _,detail,*_ in plan.gaps)
    if plan.holds:
        lines.extend(['','RESOLVE FIRST',*plan.holds])
    lines.extend(['','STORAGE PER RUN  ·  includes 256 MiB reserve'])
    for kind in ('Backup','Drill'):
        rules = [r for r in plan.storage if r.kind==kind]
        if not rules:
            lines.append(kind+' · Estimate unavailable until enrollment')
        for r in rules:
            where = 'scratch' if kind=='Drill' else 'vault'
            estimate = 'Estimate unavailable'
            if r.needed is not None and r.free is not None:
                estimate = f'{size_text(r.needed)} estimated · {size_text(r.free)} free'
                if r.needed>r.free:
                    estimate += f' · short by {size_text(r.needed-r.free)}'
            lines.extend([f'{kind} {where} · {estimate}',f'Vault · {r.vault}'])
    lines.extend(['','ORDERED STEPS'])
    lines.extend(f'{i}.  {step}' for i,step in enumerate(plan.steps,1))
    return '\n'.join(lines)


def launch(w,parent,extra=()):
    directory = w.directory
    parent.accept()
    w.job('Plan policy repairs',lambda p,c:engine.scan(directory,p,c),lambda plans:show(w,plans,extra),True)


def show(w,plans,extra=()):
    import qt_adaptive_recovery as adaptive
    import qt_recovery_execution as execution
    import qt_recovery_drift as drift
    box = QDialog(w)
    box.setWindowTitle('Recovery policy repair plans')
    box.resize(min(w.width(),1300),min(w.height(),880))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   RECOVERY   /   05.47','eyebrow')
    header = row(layout)
    label(header,'Recovery repair plans','title')
    header.addStretch()
    w.button(header,'Receipts',lambda:execution.launch(w,box))
    w.button(header,'Compliance',lambda:drift.launch(w,box,extra))
    w.button(header,'Adaptive scheduling',lambda:adaptive.launch(w,box))
    w.button(header,'Refresh',lambda:launch(w,box,extra))
    cards = row(layout)
    for title,value in [('PROJECTS',len(plans)),('FINDINGS',sum(len(p.gaps) for p in plans)),
                        ('BLOCKED',sum(bool(p.holds) for p in plans)),('APPROVED',sum(p.approved for p in plans))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Filter by project, policy or finding')
    search_shortcut(search)
    bar.addWidget(search,1)
    scope = combo(bar,['All plans','Pending','Blocked','Approved'])
    columns = row(layout)
    left,right = panel(columns,5),panel(columns,7)
    label(left,'PROJECT QUEUE','eyebrow')
    view = table(left,['Project','Priority','Gaps','Status'],'No matching plans. Check policy assignments and compliance.')
    label(right,'PLAN REVIEW','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail,1)
    footer = row(layout)
    label(footer,'Approval records this plan only. Each schedule change or repair requires separate action.')
    footer.addStretch()
    items = []
    def current():
        i = view.currentRow()
        return items[i] if 0<=i<len(items) else None
    def select():
        plan = current()
        detail.setPlainText(describe(plan) if plan else '')
        approve.setEnabled(bool(plan and not plan.holds))
        execute.setEnabled(bool(plan and execution.engine.actions(plan)))
        approve.setText('Revoke approval' if plan and plan.approved else 'Approve plan')
    def refresh():
        term = search.text().casefold().strip()
        items[:] = [p for p in plans if (not scope.currentIndex() or p.state==scope.currentText())
                    and term in ' '.join([p.source,p.policy.name,*(detail for _,detail,*_ in p.gaps)]).casefold()]
        fill(view,[(PureWindowsPath(p.source).name,p.priority,len(p.gaps),p.state) for p in items])
        if items:
            view.selectRow(0)
        select()
    def review():
        plan = current()
        if not plan or plan.holds or not w.confirm(approve.text()+'?',plan.source+'\n\nOnly the review record changes. No repairs will run.'):
            return
        directory = w.directory
        box.accept()
        def done(updated):
            show(w,tuple(updated if p.source==updated.source else p for p in plans),extra)
        w.job('Review recovery plan',lambda p,c:engine.review(directory,plan,not plan.approved,p,c,confirmed=True),done,True)
    approve = w.button(footer,'Approve plan',review,'primary')
    execute = w.button(footer,'Review changes',lambda:execution.launch(w,box,current()))
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(select)
    scope.currentIndexChanged.connect(refresh)
    search.textChanged.connect(refresh)
    refresh()
    box.exec()
