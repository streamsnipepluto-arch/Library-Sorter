"""Historical drill results and an explainable next-drill estimate."""
from datetime import datetime, timezone

from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

import recovery_analytics as engine
from qt_tools import combo, fill, label, panel, row, search_shortcut, table


class Evidence(QWidget):
    """One bar per attempt. A dash marks a missing score, a short line marks zero."""
    runs = ()

    def paintEvent(self,event):
        if not self.runs:
            return
        painter = QPainter(self)
        step = self.width()/engine.WINDOW
        bottom = self.height()-4
        for i,r in enumerate(self.runs):
            x,width = int(i*step)+2,max(1,int(step)-5)
            painter.fillRect(x,2,width,bottom-2,QColor('#303038'))
            if r.score is None:
                painter.fillRect(x+width//4,bottom//2,max(1,width//2),2,QColor('#aaaab4'))
            else:
                height = max(2,min(bottom-2,round((bottom-2)*r.score/75)))
                color = '#f7f7f8' if r.current else '#e6ac68' if r.restored else '#e47a75'
                painter.fillRect(x,bottom-height,width,height,QColor(color))
        painter.end()


def pct(item):
    return '—' if item.forecast is None else f'{item.forecast:.0%}'


def details(item):
    lines = [item.action,'',item.source,item.vault,'']
    if item.signals:
        lines.extend(['  ·  '.join(item.signals),''])
    lines.append('NEXT DRILL   /   '+pct(item))
    if item.withheld:
        lines.append(item.withheld)
    else:
        lines.append(f'({sum(r.current for r in item.sample)} latest-copy passes + 1) / ({len(item.sample)} results + 2)')
        lines.append('Smoothed rate over the last 12 schedule intervals.')
    lines.append(f'{sum(r.restored for r in item.runs)} restores passed, including {sum(r.restored and not r.current for r in item.runs)} with older or uncertain coverage.')
    lines.extend(['','MEDIANS   /   PREVIOUS 3 → LATEST 3'])
    for name,pair,unit in [('Full successful drill',item.duration,' s'),('Evidence',item.scores,'/75')]:
        lines.append(name+'   '+(' → '.join(f'{n:g}{unit}' if unit=='/75' else f'{n:.1f}{unit}' for n in pair)
                                 if pair else 'Need 6 observations'))
    lines.extend(['','ATTEMPTS   /   NEWEST FIRST   ·   UTC'])
    for r in reversed(item.attempts):
        stamp = datetime.fromtimestamp(r.started,timezone.utc).strftime('%Y-%m-%d %H:%M')
        lines.append(f'{stamp}   {r.status}'+(f'   {r.elapsed:.1f} s' if r.elapsed is not None else ''))
        lines.append('  ·  '.join(v for v in (f'{r.score}/75' if r.score is not None else '',r.coverage,r.finding) if v))
    return '\n'.join(lines)


def launch(w,parent):
    parent.accept()
    directory = w.directory
    w.job('Review recovery trends',lambda p,c:engine.scan(directory,p,c),lambda rows:show(w,rows),True)


def show(w,rows):
    import qt_recovery_drills as drills
    box = QDialog(w)
    box.setWindowTitle('Recovery analytics')
    box.resize(min(w.width(),1250),min(w.height(),820))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20,16,20,16)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.43','eyebrow')
    heading = row(layout)
    label(heading,'Recovery analytics','title')
    heading.addStretch()
    import qt_adaptive_recovery as adaptive
    w.button(heading,'Adaptive scheduling',lambda:adaptive.launch(w,box))
    w.button(heading,'Refresh',lambda:launch(w,box))
    cards = row(layout)
    for title,n in [('SCHEDULES',len(rows)),('ACT NOW',sum(r.priority=='Act now' for r in rows)),
                    ('REVIEW',sum(r.priority=='Review' for r in rows)),
                    ('LONGER DRILLS',sum('Longer drills' in r.signals for r in rows))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(n),'metric')
    label(layout,'Latest shows passes on the latest verified copy out of completed drills. Next drill estimates that outcome from recent history.')
    filters = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search project, vault or warning')
    search_shortcut(search)
    filters.addWidget(search,1)
    priority = combo(filters,['All priorities',*engine.PRIORITIES])
    panels = row(layout)
    left,right = panel(panels,6),panel(panels,5)
    label(left,'RECOVERY PRIORITIES','eyebrow')
    view = table(left,['Project','Priority','Latest','Next drill','Finding'],'No schedules match. Check Recovery drills or clear filters.')
    label(right,'DRILL EVIDENCE   /   75 POINTS   ·   OLDEST FIRST','eyebrow')
    plot = Evidence()
    plot.setFixedHeight(76)
    right.addWidget(plot)
    label(right,'White · latest pass     Amber · other pass     Red · issue     – · unscored')
    info = QPlainTextEdit()
    info.setReadOnly(True)
    right.addWidget(info,1)
    footer = row(layout)
    visible = []

    def current():
        i = view.currentRow()
        return visible[i] if 0<=i<len(visible) else None

    def history():
        item = current()
        box.accept()
        drills.show(w,item.key if item else None)

    def select():
        item = current()
        plot.runs = item.attempts if item else ()
        plot.update()
        info.setPlainText(details(item) if item else '')

    def refresh():
        term = search.text().strip().casefold()
        visible[:] = [r for r in rows if (not priority.currentIndex() or priority.currentText()==r.priority)
                      and term in ' '.join((r.source,r.vault,*r.signals)).casefold()]
        fill(view,[(r.name,r.priority,r.ratio,pct(r),r.signals[0] if r.signals else '—') for r in visible])
        if visible:
            view.selectRow(0)
        select()

    w.button(footer,'Recovery drills',history,'primary')
    footer.addStretch()
    label(footer,'Estimates assume similar conditions. Live edits, package availability and builds are outside this check.')
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(select)
    priority.currentIndexChanged.connect(refresh)
    search.textChanged.connect(refresh)
    refresh()
    box.exec()
