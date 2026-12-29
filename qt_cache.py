"""Explicit cache review, separate from duplicate quarantine."""
import time
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView,QFileDialog,QInputDialog

import media_cache as cache
from qt_tools import row,label,field,combo,table,fill,size_text


def show(w,folder=None):
    def scan(progress,cancel):
        if folder: cache.register(w.directory,folder)
        return cache.scan(w.directory,progress)
    w.job('Checking media cache',scan,lambda entries:review(w,entries))


def review(w,entries,message=''):
    box,body = w.dialog('Berserk Studios   /   Media cache')
    box.resize(1060,630)
    head = row(body)
    label(head,'Media cache','title')
    head.addStretch()

    def refresh(folder=None):
        box.accept()
        show(w,folder)

    def add():
        folder = QFileDialog.getExistingDirectory(box,'Choose the folder containing Library Sorter Proxies')
        if folder: refresh(folder)

    def history():
        rows = cache.history(w.directory)
        w.report('Media cache activity', '\n'.join('   ·   '.join(r) for r in rows) or 'No recorded actions.')
    w.button(head,'Activity',history)
    w.button(head,'Add cache folder…',add)
    w.button(head,'Refresh',refresh)
    if message: label(body,message)
    stats = label(body,'')
    filters = row(body)
    drives = combo(filters,['All drives'])
    for uid in sorted({x.uid for x in entries}):
        item = next(x for x in entries if x.uid==uid)
        drives.addItem((item.path.anchor or 'Offline')+' · '+uid[-12:],uid)
        drives.setItemData(drives.count()-1,uid,Qt.ToolTipRole)
    mode = combo(filters,['All states']+sorted({x.status for x in entries}))
    age = combo(filters,['Any age','30+ days old','90+ days old','180+ days old'])
    age.setToolTip('Age since proxy modification, independent of last use.')
    search = field(filters,'Filter by path, source or project')
    filters.setStretchFactor(search,1)
    view = table(body,['Proxy or folder','Drive','State','Size'],
                 'Generate proxies or add a cache folder. Clear the filters to see all entries.')
    view.setSelectionMode(QAbstractItemView.ExtendedSelection)
    note = label(body,'','guide')
    note.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label(body,'Unlinked means no protected Library Sorter revision references the proxy. Check external editors before cleanup. '
               'Hold frees no space. Only held proxies with a local creation hash can be permanently purged.','guide')
    actions = row(body)
    buttons = {}
    visible = []

    def selection():
        return [visible[i.row()] for i in view.selectionModel().selectedRows() if i.row()<len(visible)]

    def update():
        items = selection()
        for action,btn in buttons.items():
            btn.setEnabled(bool(items) and all(cache.eligible(x,action) for x in items))
        if len(items)==1:
            x = items[0]
            note.setText(f'{x.path}\n{x.detail}')
        else:
            note.setText(f'{len(items)} selected · {size_text(sum(i.size for i in items))}')

    def render():
        term = search.text().strip().casefold()
        days = (0,30,90,180)[age.currentIndex()]
        cutoff = time.time_ns()-days*86400*10**9
        visible[:] = [x for x in entries if (not drives.currentIndex() or x.uid==drives.currentData()) and
                      (not mode.currentIndex() or x.status==mode.currentText()) and
                      (not days or 0<x.modified<=cutoff) and term in (str(x.path)+' '+x.detail).casefold()]
        online = [x for x in visible if x.status not in ('Offline','Unavailable')]
        stats.setText(f'{len(visible)} entries   /   {size_text(sum(x.size for x in online))} verified paths   /   '
                      f'{size_text(sum(x.size for x in visible if x.status=="Protected"))} protected   /   '
                      f'{size_text(sum(x.size for x in visible if cache.eligible(x,"Purge")))} ready for purge review   /   '
                      f'{size_text(sum(x.size for x in visible if x.status in ('Offline','Unavailable')))} last known offline')
        fill(view,[(x.path.name,x.path.anchor or x.uid[-12:],x.status+(' · Held' if x.held and x.status!='Held' else ''),
                    size_text(x.size) if x.status!='Review' else 'Unknown') for x in visible])
        update()

    def run(action):
        items = selection()
        total = size_text(sum(x.size for x in items))
        info = {'Hold':'Move these generated packages to reversible holding on the same drive. This frees no space.',
                'Restore':'Return these packages to their recorded paths without overwriting existing files.',
                'Purge':'Permanently delete these generated MOVs. This cannot be undone. Originals and receipts stay in place.'}
        text = info[action]+'\nCheck external editing projects first.\n\n'+str(len(items))+' selected · '+total+'\n\n'
        if not w.review_text(action+' proxies',text+'\n'.join(str(x.path) for x in items),action): return
        phrase = ''
        if action=='Purge':
            phrase,ok = QInputDialog.getText(box,'Permanent proxy purge',f'Type PURGE {len(items)} to confirm deletion.')
            if not ok: return
            if phrase!=f'PURGE {len(items)}': raise ValueError('Confirmation did not match.')
        box.accept()
        def work(progress,cancel):
            result = cache.execute(w.directory,items,action,phrase,progress)
            return cache.scan(w.directory,progress),result
        def done(result):
            rows,amount = result
            summary = (f'Purged {size_text(amount)} of logical proxy data. Actual free space may differ.'
                       if action=='Purge' else f'{action} completed for {len(items)} proxies.')
            review(w,rows,summary)
        w.job(action+' proxies',work,done)

    for action in ('Hold','Restore','Purge'):
        buttons[action] = w.button(actions,action+'…',lambda a=action:run(a))
        buttons[action].setAutoDefault(False)
    actions.addStretch()
    w.button(actions,'Close',box.reject)
    drives.currentIndexChanged.connect(render)
    mode.currentIndexChanged.connect(render)
    age.currentIndexChanged.connect(render)
    search.textChanged.connect(render)
    view.itemSelectionChanged.connect(update)
    render()
    box.exec()
