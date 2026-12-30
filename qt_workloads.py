"""Operations window for the local, single-worker queue."""
import json
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog,QInputDialog,QListWidget,QPlainTextEdit
from qt_tools import label,row
import edit_proxies as px
import production_archive as archive
import production_projects as projects
import qt_media
import sorter as fs
import workload_queue as jobs


def describe(job):
    data = json.loads(job['payload'])
    kind = job['kind']
    if kind=='Inventory': return 'All connected drives'
    if kind=='Duplicates': return f"Indexed files · {data['minimum']>>20} MiB minimum"
    if kind=='Backups': return f"Production revision #{data['revision']}"
    if kind in ('Archive','Proxies'):
        folder = data['folder']
        name = folder['rel']+' · '+folder['uid'][-8:]
        if kind=='Proxies': return f"{len(data['items'])} clips · {data['limit']} px → "+name
        return name
    return 'Unsupported entry'


def show(w):
    directory = w.directory
    jobs.recover(directory)
    box,layout = w.dialog('Berserk Studios   /   Operations')
    label(layout,'Workload queue','title')
    label(layout,'Run jobs in order. Interrupted work resumes on the next run. Failed jobs wait for Retry. Removing a job keeps its files.')
    bar = row(layout)
    listing = QListWidget()
    layout.addWidget(listing,1)
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    detail.setMaximumHeight(110)
    layout.addWidget(detail)
    controls = row(layout)
    actions = row(layout)
    state = []

    def current():
        i = listing.currentRow()
        return state[i] if 0<=i<len(state) else None

    def display():
        entry = current()
        if not entry:
            detail.setPlainText('Add a job above to get started.')
            return
        try:
            data = json.loads(entry['payload'])
            text = describe(entry)
            if 'folder' in data: text += '\nVolume · '+data['folder']['uid']
            text += '\n'+entry['note']
            if 'items' in data: text += '\n'+'\n'.join(item['rel'] for item in data['items'])
        except (ValueError,KeyError,TypeError,AttributeError):
            text = 'Unreadable job. Remove it and add again.'
        detail.setPlainText(text)

    def refresh(token=None):
        run.setEnabled(not w.worker)
        entries = jobs.rows(directory)
        if entries==state and token is None: return
        if token is None and current(): token = current()['id']
        state[:] = entries
        listing.blockSignals(True)
        listing.clear()
        selected = 0
        for i,entry in enumerate(state):
            if token==entry['id']: selected = i
            try: summary = describe(entry)
            except (ValueError,KeyError,TypeError,AttributeError): summary = 'Unreadable job'
            listing.addItem(f"{entry['state']}     /     {entry['kind']}     ·     {summary}")
        listing.setCurrentRow(selected)
        listing.blockSignals(False)
        display()

    def add(kind):
        data = {}
        if kind=='Duplicates':
            sizes = ['0','1','10','100','1024']
            size,ok = QInputDialog.getItem(box,'Compare indexed files','Minimum MiB',sizes,2,False)
            if not ok: return
            data['minimum'] = int(size)<<20
        elif kind=='Archive':
            chosen = QFileDialog.getExistingDirectory(box,'Verify folder containing production.json')
            if not chosen: return
            path = Path(chosen)
            data = dict(folder=jobs.folder(path),manifest=list(fs.stamp(path/archive.MANIFEST)))
        elif kind=='Backups':
            choices = {f'#{r} · {name} · {date}':r for r,name,date in projects.history(directory)}
            if not choices: raise ValueError('Save a production revision first.')
            name,ok = QInputDialog.getItem(box,'Verify tracked backups','Revision',list(choices),0,False)
            if not ok: return
            data['revision'] = choices[name]
        elif kind=='Proxies':
            if not qt_media.installed(): raise ValueError('Install media tools in Browse footage first.')
            clips,_ = QFileDialog.getOpenFileNames(box,'Choose originals',filter='Video (*.mov *.mp4 *.m4v *.mkv *.avi *.mts *.m2ts *.mxf *.webm)')
            if not clips: return
            size,ok = QInputDialog.getItem(box,'ProRes Proxy','Maximum pixels',['960','1280','1920'],1,False)
            if not ok: return
            chosen = QFileDialog.getExistingDirectory(box,'Proxy storage outside weekly sources')
            if not chosen: return
            data = dict(folder=jobs.folder(Path(chosen)),items=[px.location(Path(p)) for p in clips],limit=int(size))
        refresh(jobs.add(directory,kind,data))

    def edit(action):
        if not current(): return
        if action=='Remove' and not w.confirm('Remove queue entry?', 'Remove this job record? Files and verified outputs will stay on disk.'): return
        jobs.edit(directory,current()['id'],action)
        refresh()

    def start():
        if w.worker: return
        if not any(r['state'] in ('Pending','Interrupted') for r in jobs.rows(directory)):
            raise ValueError('Add a job or retry a failed job first.')
        box.accept()
        w.job('Workload queue',lambda p,c:jobs.drain(directory,p,c),
              lambda summary:w.status.setText(summary),True,verification=True)
        w.cancel.setText('Stop queue')

    listing.currentRowChanged.connect(display)
    for kind in jobs.KINDS:
        w.button(bar,'+ '+kind,lambda k=kind:add(k))
    for action in ('Up','Down','Retry','Remove'):
        w.button(controls,action,lambda a=action:edit(a))
    controls.addStretch()
    w.button(controls,'Session history',w.session_history)
    actions.addStretch()
    w.button(actions,'Close',box.reject)
    run = w.button(actions,'Run queue',start,'primary')
    refresh()
    timer = QTimer(box)
    timer.timeout.connect(lambda:w.safe(refresh))
    timer.start(1500)
    box.exec()
