"""Search local repair outcomes without opening or executing another project."""
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

import migration_knowledge as engine
from qt_tools import combo, fill, label, panel, row, search_shortcut, table


def launch(w,current=None):
    w.job('Compare tracked failure signals',lambda p,c:engine.catalog(w.directory,current,c),
          lambda catalog:show(w,catalog),True)


def describe(item):
    reason,advice = engine.diagnostics.ADVICE[item.issue.category]
    lines = [item.issue.signal,reason,'',item.context,
             f'{len(item.archives)} distinct ZIPs   ·   Last seen {item.last}']
    if item.action:
        lines.extend(['',item.action,
                      f'Launch passed on {len(item.launched)} distinct ZIPs.',
                      '', 'COMPLETED TRIALS'])
        for outcome in (engine.FULL,engine.PARTIAL,*engine.FAILED):
            lines.append(f'{item.counts[outcome]:>3}    {outcome}')
        if item.failures:
            lines.extend(['','This action has failed. Review the cause before trying it.'])
    else:
        lines.extend(['','No completed repair trials for these observations.'])
    lines.extend(['','CHECK FIRST',advice])
    if item.action=='Prepared dependencies':
        lines.append('Prepare dependencies from this project’s own manifest and lockfile.')
    elif item.action:
        lines.append('Review a correction for this source file in a disposable copy.')
    return '\n'.join(lines)


def show(w,catalog):
    box = QDialog(w)
    box.setWindowTitle('Repair knowledge base')
    box.resize(min(w.width(),1190),min(w.height(),745))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.35','eyebrow')
    label(layout,'Repair knowledge base','title')
    label(layout,'Other migrations with the same tool family, stage and failure signal.'
          if catalog.scoped else 'Local evidence from tracked migrations. Repeated trials share the same ZIP count.')
    cards = row(layout)
    metrics = []
    for title in ('DISTINCT ZIPS','FAILURE SIGNALS','COMPLETED TRIALS','LAUNCH PASSES'):
        card = panel(cards)
        label(card,title,'eyebrow')
        metrics.append(label(card,'0','metric'))
    filters = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search signal, stage, action or outcome')
    filters.addWidget(search,1)
    search_shortcut(search)
    tool = combo(filters,['All tools',*engine.STAGES])
    scope = combo(filters,['All evidence','Multiple ZIPs','Launch passed','Mixed results','No pass','Build only','Observed only'])
    columns = row(layout)
    left,right = panel(columns,6),panel(columns,5)
    label(left,'FAILURES AND ACTIONS','eyebrow')
    view = table(left,['Tool / stage','Signal','Action','Result'],'No matching evidence from tracked migrations.')
    label(right,'EVIDENCE AND NEXT CHECK','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    visible = []

    def select():
        i = view.currentRow()
        detail.setPlainText(describe(visible[i]) if 0<=i<len(visible) else '')

    def refresh():
        visible.clear()
        records = []
        term = search.text().strip().casefold()
        for item in catalog.rows:
            i = item.issue
            if tool.currentIndex() and i.tool!=tool.currentText():
                continue
            if scope.currentIndex()==1 and len(item.archives)<2:
                continue
            if scope.currentIndex()>1 and scope.currentText()!=item.verdict:
                continue
            fields = (i.tool+' / '+i.stage,i.signal,item.action or '—',item.verdict)
            if term in ' '.join((*fields,i.category,item.context,*item.counts)).casefold():
                visible.append(item)
                records.append(fields)
        values = (len(set().union(*(r.archives for r in visible))),len({r.issue for r in visible}),
                  sum(sum(r.counts.values()) for r in visible),sum(r.counts[engine.FULL] for r in visible))
        for metric,value in zip(metrics,values):
            metric.setText(str(value))
        fill(view,records)
        if visible:
            view.selectRow(0)
        select()

    view.itemSelectionChanged.connect(select)
    search.textChanged.connect(refresh)
    tool.currentIndexChanged.connect(refresh)
    scope.currentIndexChanged.connect(refresh)
    refresh()
    actions = row(layout)
    note = f'{catalog.skipped} invalid records excluded. ' if catalog.skipped else ''
    label(actions,note+'Similar failures can have different causes. No files, patches or commands are reused.')
    actions.addStretch()
    w.button(actions,'Close',box.reject)
    box.exec()
