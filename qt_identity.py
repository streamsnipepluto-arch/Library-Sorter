"""Content comparison before a shoot. Skips apply to one preview only."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QComboBox,QDialog,QFileDialog,QMenu,QPlainTextEdit,QVBoxLayout

import berserk_brand as brand
from duplicates import size_text
import media_identity as identity
from qt_tools import field,fill,label,panel,row,table
import volumes
import workload_queue as jobs


def controls(center,head):
    window = center.window
    button = window.button(head,'Media identity',lambda:None)
    menu = QMenu(button)
    button.setMenu(menu)
    menu.addAction('Compare selected media…',lambda:window.safe(lambda:compare(center)))
    menu.addAction('Index archive folder…',lambda:window.safe(lambda:index(center)))


def index(center):
    folder = QFileDialog.getExistingDirectory(center,'Index photos, video and audio by content')
    if not folder: return
    path = Path(folder)
    expected = volumes.key(path)
    if not center.window.confirm('Index media identities?',
            f'Read supported media in {path} and refresh its archive index? Large folders can take hours. '
            'Paths and SHA-256 hashes stay in local Reports.'): return
    center.invalidate()
    center.meter = None
    center.start('Indexing media',lambda p,c:identity.index(center.directory,path,expected,p,c),
                 center.status.setText)


def compare(center):
    sources = tuple(s for i,s in enumerate(center.sources) if center.view.item(i,0).checkState()==Qt.Checked)
    parents = tuple(jobs.resolve(t) for t in center.targets[:2] if t) if center.targets[0] else ()
    center.invalidate()
    center.meter = None
    center.start('Comparing media',lambda p,c:identity.compare(center.directory,sources,parents,p,c),
                 lambda result:show(center,*result))


def show(center,items,notes):
    box = QDialog(center)
    box.setWindowTitle('Berserk Studios   /   Media identity')
    box.resize(center.size())
    layout = QVBoxLayout(box)
    head = row(layout)
    label(head,'').setPixmap(QPixmap(str(brand.LOGO)).scaled(42,42,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    label(head,'Media identity','title')
    head.addStretch()
    button = center.window.button
    if notes: button(head,f'{len(notes):,} scan notes',lambda:center.window.report('Scan notes','\n'.join(notes)))
    stats = row(layout)
    for title,n in [('INCOMING',len(items)),('UNIQUE IDENTITIES',len({x.digest for x in items})),
                    ('VERIFIED MATCHES',sum(x.status=='Verified' for x in items)),
                    ('OFFLINE HISTORY',sum(x.status=='Offline history' for x in items))]:
        card = panel(stats)
        label(card,title,'eyebrow')
        label(card,f'{n:,}','metric')
    label(layout,'Compare exact bytes across receipts and indexed folders. Only skip standalone files already verified '
                 'under every chosen destination. Skips omit files from this shoot and its proxies. '
                 'Matching bytes do not establish backup coverage.','guide')
    controls = row(layout)
    mode = QComboBox()
    mode.addItems(['All','Verified','Offline history','Incoming repeat','Unverified','New','Can skip','Selected skips'])
    controls.addWidget(mode)
    search = field(controls,'Search incoming paths or SHA-256')
    counter = label(controls,'')
    view = table(layout,['Incoming path','Status','Size','Skip'],'No matching media')
    details = QPlainTextEdit()
    details.setReadOnly(True)
    details.setMaximumHeight(135)
    layout.addWidget(details)
    footer = row(layout)
    back = button(footer,'Previous',lambda:render(-1))
    forward = button(footer,'Next',lambda:render(1))
    footer.addStretch()
    button(footer,'Close',box.reject).setDefault(True)
    preview = button(footer,'Preview with skips',box.accept,'primary')
    preview.setAutoDefault(False)
    page = 0
    visible = []
    selected = {}

    def describe():
        i = view.currentRow()
        if 0<=i<len(visible):
            x = visible[i]
            details.setPlainText('\n'.join([str(x.path),'SHA-256 · '+x.digest,*x.details]))

    def update():
        preview.setEnabled(bool(selected))
        preview.setText(f'Preview with {len(selected):,} skips')

    def changed(cell):
        if cell.column()!=3: return
        x = visible[cell.row()]
        if cell.checkState()==Qt.Checked and x.exclusion:
            selected[x.path] = x.exclusion
        else: selected.pop(x.path,None)
        update()

    def render(step=0):
        nonlocal page,visible
        scope = mode.currentText()
        query = search.text().casefold()
        rows = [x for x in items if (scope in ('All',x.status) or scope=='Can skip' and x.exclusion
                or scope=='Selected skips' and x.path in selected)
                and (query in str(x.path).casefold() or query in x.digest)]
        page = max(0,min(page+step,(len(rows)-1)//100)) if step else 0
        visible = rows[page*100:page*100+100]
        counter.setText(f'{len(rows):,} files · Page {page+1}')
        back.setEnabled(page>0)
        forward.setEnabled((page+1)*100<len(rows))
        details.clear()
        view.blockSignals(True)
        fill(view,[(x.path,x.status,size_text(x.size),'' if x.exclusion else '—') for x in visible])
        for i,x in enumerate(visible):
            if x.exclusion: view.item(i,3).setCheckState(Qt.Checked if x.path in selected else Qt.Unchecked)
        view.blockSignals(False)
        if visible: view.selectRow(0)
        update()

    view.itemChanged.connect(changed)
    view.itemSelectionChanged.connect(describe)
    search.textChanged.connect(lambda:render())
    mode.currentIndexChanged.connect(lambda:render())
    render()
    approved = box.exec()==QDialog.Accepted
    box.deleteLater()
    if approved and selected: center.preview(tuple(selected.values()))
