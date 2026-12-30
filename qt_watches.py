"""Manage idle video indexing schedules without moving source material."""
from datetime import datetime
from pathlib import Path
import time

from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFileDialog,QLabel

import berserk_brand as brand
import media_batch as batch
import volumes
from qt_tools import combo,fill,label,row,selected,table


def status(job,mounts,now):
    if job.get('paused'): return 'Paused'
    if job['state'] in ('stopped','attention'): return 'Stopped' if job['state']=='stopped' else 'Needs attention'
    if job['uid'] not in mounts: return 'Offline'
    if batch.due(job,now): return 'Due when idle'
    return 'In '+str(int((job['due']-now+59)//60))+' min'


def show(w):
    if w.worker: return
    box,body = w.dialog('Berserk Studios   /   Watched folders')
    box.setObjectName('watchFolders')
    box.resize(min(1040,w.width()-32),min(615,w.height()-32))
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(12)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(45,45,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(16)
    label(head,'Watched folders','title')
    head.addStretch()
    count = label(head,'','eyebrow')
    count.setWordWrap(False)
    label(body,'Each folder includes its subfolders. Checks run one at a time after five minutes without input. Close this window to allow idle checks.')
    view = table(body,['Folder','Status','Monitor','Priority','Interval','Last pass','New','Review'],
                 'Add a folder to index new footage while the PC is idle.')
    live = label(body,'')
    def update_live():
        snapshot = w.video_monitor.snapshot()
        pending = ready = 0
        for i,j in enumerate(jobs):
            mode,n,r = snapshot.get(j['id'],('—',0,0))
            pending += n
            ready += r
            cell = view.item(i,2)
            if cell:
                cell.setText(mode+(f' · {n}' if n else ''))
                cell.setToolTip(f'{n-r} settling · {r} queued for idle indexing')
        live.setText(f'{pending-ready} settling    /    {ready} queued    ·    Live checks wait for 20 seconds of stability and a closed writer.')
    detail = label(body,'')
    detail.setTextFormat(Qt.PlainText)
    detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
    options = row(body)
    label(options,'Priority')
    priority = combo(options,batch.PRIORITIES)
    priority.setCurrentText('Normal')
    label(options,'Check every')
    interval = combo(options,[str(n)+' min' if n<60 else str(n//60)+' hr' for n in batch.INTERVALS])
    interval.setCurrentIndex(1)
    def settings():
        return priority.currentText(),batch.INTERVALS[interval.currentIndex()]
    jobs = []
    def update(action):
        job = selected(view,jobs)
        if action=='remove' and not w.confirm('Stop watching this folder?',job['path']+
                '\n\nRemove its schedule only. Keep all indexed results and originals.'): return
        batch.change_watch(w.directory,job,action,*settings())
        refresh(job['id'])
    save = w.button(options,'Save schedule',lambda:update('schedule'))
    options.addStretch()
    def add():
        path = QFileDialog.getExistingDirectory(box,'Choose a video folder')
        if not path: return
        level,minutes = settings()
        if not w.confirm('Watch this video folder?',f'{path}\n\n{level} priority · every {minutes} minutes while idle. '
            'Read this folder and subfolders, save local previews and search data, and resume when the original drive returns. '
            'No files will be moved. Use Check now to install missing tools.'): return
        job = batch.add_watch(w.directory,Path(path),level,minutes)
        refresh(job['id'])
    w.button(options,'Add folder…',add,'primary')
    label(body,'High priority gets a 15-minute head start over Normal. Older checks move up the queue. Offline folders wait for their original drive.','guide')
    footer = row(body)
    w.button(footer,'Close',box.reject)
    w.button(footer,'Refresh',lambda:refresh())
    footer.addStretch()
    remove = w.button(footer,'Remove…',lambda:update('remove'))
    toggle = w.button(footer,'Pause watch',lambda:update('resume' if suspended(selected(view,jobs)) else 'pause'))
    def run():
        import qt_batch
        job = selected(view,jobs)
        box.accept()
        qt_batch.launch(w,job,job,managed=True)
    check = w.button(footer,'Check now…',run)
    def suspended(job):
        return job.get('paused') or job['state'] in ('stopped','attention')
    def select():
        i = view.currentRow()
        job = jobs[i] if 0<=i<len(jobs) else None
        for button in (save,remove,toggle,check): button.setEnabled(bool(job))
        if not job:
            detail.setText('Choose a priority and interval, then add a folder.')
            return
        priority.setCurrentText(job.get('priority','Normal'))
        interval.setCurrentIndex(batch.INTERVALS.index(job.get('minutes',15)))
        toggle.setText('Resume watch' if suspended(job) else 'Pause watch')
        check.setEnabled(job['uid'] in mounts)
        detail.setText(job['path']+'\n'+job['note'][:130]+' · '+batch.summary(job))
        detail.setToolTip('\n'.join(job['issues']))
    mounts = {}
    def refresh(keep=None):
        nonlocal mounts
        mounts = volumes.online()
        records = batch.watches(w.directory)
        view.clearSelection()
        view.setCurrentCell(-1,-1)
        jobs[:] = records
        now = time.time()
        count.setText(f'{len(jobs)} WATCHED   /   {sum(j["uid"] in mounts for j in jobs)} ONLINE')
        fill(view,[(str(volumes.resolve(j['uid'],j['rel'],mounts)) if j['uid'] in mounts else j['path'],
                    status(j,mounts,now),'—',j.get('priority','Normal'),interval.itemText(batch.INTERVALS.index(j.get('minutes',15))),
                    datetime.fromtimestamp(j['last']).strftime('%b %d  %H:%M') if j.get('last') else '—',
                    j['new'],j['failed']) for j in jobs])
        if jobs: view.selectRow(next((i for i,j in enumerate(jobs) if j['id']==keep),0))
        select()
        update_live()
    timer = QTimer(box)
    timer.timeout.connect(update_live)
    timer.start(1500)
    view.itemSelectionChanged.connect(select)
    refresh()
    box.open()
