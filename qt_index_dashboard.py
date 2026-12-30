"""Live local video coverage. No database reads or drive probes on the GUI thread."""
from datetime import datetime,timedelta
from queue import Empty,SimpleQueue
from threading import Event,Thread
from time import monotonic,time

from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel,QProgressBar,QHeaderView,QWidget,QHBoxLayout

import berserk_brand as brand
import index_dashboard as stats
from live_transfer import duration
import media_batch
import qt_batch
from qt_tools import label,panel,row,table,fill


def meter():
    bar = QProgressBar()
    bar.setRange(0,1000)
    bar.setTextVisible(False)
    bar.setStyleSheet('QProgressBar{background:#38383b;max-height:7px;border-radius:3px;}'
                      'QProgressBar::chunk{background:#eeeeef;border-radius:3px;}')
    return bar


def show(w):
    existing = getattr(w,'index_view',None)
    if existing:
        existing.raise_()
        existing.activateWindow()
        return
    box,body = w.dialog('Berserk Studios   /   Indexing dashboard')
    w.index_view = box
    box.setObjectName('indexDashboard')
    box.resize(min(1080,w.width()-30),min(685,w.height()-30))
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(12)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(48,48,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(16)
    label(head,'Indexing dashboard','title')
    head.addStretch()
    updated = label(head,'Reading catalog…')
    cards = row(body)
    metrics = []
    for title in ('CATALOGED VIDEOS','SEARCHABLE','SEARCHABLE FOOTAGE','NOT READY'):
        part = panel(cards)
        part.setSpacing(4)
        label(part,title,'eyebrow')
        metrics.append((label(part,'—','metric'),label(part,'')))
    metrics[1][0].setObjectName('searchable')
    metrics[1][0].setStyleSheet('font-size:24px;font-weight:600')
    strip = row(body)
    main = panel(strip,5)
    line = row(main)
    state = label(line,'VIDEO BATCH','brand')
    state.setObjectName('batchState')
    line.addStretch()
    done = label(line,'')
    bar = meter()
    main.addWidget(bar)
    note = label(main,'')
    note.setWordWrap(False)
    note.setMinimumWidth(1)
    counts = label(main,'')
    pace = panel(strip,2)
    label(pace,'PROCESSING SPEED','eyebrow')
    rate = label(pace,'—','metric')
    label(pace,'Clips per minute')
    estimate = panel(strip,2)
    label(estimate,'ESTIMATED FINISH','eyebrow')
    eta = label(estimate,'—','metric')
    eta.setObjectName('batchETA')
    eta.setStyleSheet('font-size:24px;font-weight:600')
    remaining = label(estimate,'')
    state.setStyleSheet('font-size:15px;font-weight:600')
    title = row(body)
    label(title,'Drive coverage','brand')
    title.addStretch()
    label(title,'Each location counts separately, including offline copies.').setWordWrap(False)
    view = table(body,['Drive','Status','Searchable','Coverage','To scan','To prepare','Review'],
                 'No cataloged videos. Choose Batch index to start with a folder.')
    view.setObjectName('driveCoverage')
    view.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
    view.verticalHeader().setDefaultSectionSize(43)
    view.setMinimumHeight(110)
    legend = label(body,'To prepare · Find footage can build search records from older previews. '
                        'Review · Check unsupported formats or scans missing usable search data.')
    background = row(body)
    label(background,'Background indexing','brand')
    watch_note = label(background,'')
    background.addStretch()
    def toggle_watch():
        nonlocal saved,deadline
        if w.worker or pending or not saved: return
        enable = not saved.get('watch')
        if enable and not w.confirm('Watch this folder while idle?',saved['path']+
            '\n\nCheck this folder and subfolders every '+str(saved.get('minutes',15))+' minutes after five minutes without input. '
            'Save local previews and search data for new and changed videos. Keep Library Sorter open. '
            'This also enables idle resume on restart and drive reconnection. No originals are changed.'): return
        saved = media_batch.set_watch(directory,saved,enable)
        deadline = 0
        tick()
    watch = w.button(background,'Watch folder…',toggle_watch)
    def manage_watches():
        if w.worker: return
        import qt_watches
        box.accept()
        qt_watches.show(w)
    manager = w.button(background,'Watched folders…',manage_watches)
    actions = row(body)
    w.button(actions,'Close',box.reject)
    actions.addStretch()
    def control(fn):
        if w.worker and w.worker is previous and w.task_name==media_batch.TASK: fn()
    pause = w.button(actions,'Pause',lambda:control(w.toggle_pause))
    stop = w.button(actions,'Stop scan',lambda:control(w.request_stop))
    def manage():
        if not w.worker:
            box.accept()
            qt_batch.show(w)
    def search():
        if not w.worker:
            import qt_semantic
            box.accept()
            qt_semantic.open_search(w,'',lambda:None)
    find = w.button(actions,'Find footage…',search)
    batch = w.button(actions,'Batch index…',manage,'primary')
    directory = w.directory
    results = SimpleQueue()
    closed = Event()
    pending = False
    deadline = 0
    previous = None
    saved = None

    def read():
        try:
            data = stats.coverage(directory,closed)
            results.put((data,media_batch.read(directory),None))
        except Exception as exc:
            results.put((None,media_batch.read(directory),str(exc)))

    def draw(drives):
        total = sum(d.total for d in drives)
        ready = sum(d.ready for d in drives)
        frames = sum(d.frames for d in drives)
        seconds = sum(d.duration for d in drives)
        online = sum(d.online for d in drives)
        values = [(f'{total:,}',f'{online} of {len(drives)} drives online'),
                  (f'{ready:,}',f'{100*ready/total:.1f}% coverage' if total else 'No videos yet'),
                  (duration(seconds) if seconds else '—',f'{frames:,} frames indexed'),
                  (f'{total-ready:,}',f'{sum(d.unscanned for d in drives):,} to scan')]
        for (value,hint),(a,b) in zip(metrics,values):
            value.setText(a)
            hint.setText(b)
        view.setRowCount(0)
        fill(view,[[d.name,'Online' if d.online else 'Offline',f'{d.ready:,} / {d.total:,}',
                    '',f'{d.unscanned:,}',f'{d.legacy:,}',f'{d.review:,}'] for d in drives])
        for i,d in enumerate(drives):
            view.item(i,0).setToolTip(d.name+' · '+d.uid)
            cell = QWidget()
            layout = QHBoxLayout(cell)
            layout.setContentsMargins(10,0,10,0)
            progress = meter()
            progress.setValue(int(1000*d.ready/d.total))
            layout.addWidget(progress,1)
            label(layout,f'{100*d.ready/d.total:.1f}%').setWordWrap(False)
            view.setCellWidget(i,3,cell)

    def tick():
        nonlocal deadline,pending,previous,saved
        worker = w.worker
        active = bool(worker and w.task_name==media_batch.TASK)
        if previous is not worker:
            previous = worker
            deadline = 0
        try:
            drives,saved,error = results.get_nowait()
            pending = False
            if error is None:
                draw(drives)
                updated.setText('Catalog   /   '+datetime.now().strftime('%H:%M:%S'))
                updated.setToolTip('')
            else:
                updated.setText('Catalog unavailable · retrying')
                updated.setToolTip(error)
        except Empty: pass
        if not pending and monotonic()>=deadline:
            pending = True
            deadline = monotonic()+10
            Thread(target=read,daemon=True,name='Video coverage').start()
        job = worker.batch_snapshot if active else saved
        manager.setEnabled(not worker)
        watching = bool(job and job.get('watch'))
        watch.setVisible(bool(job and not active and (watching or job['state']=='complete')))
        watch.setText('Stop watching' if watching else 'Watch folder…')
        watch.setEnabled(bool(not worker and not pending and job and (watching or job['state']=='complete')))
        watch.setToolTip(job['path'] if job else '')
        if not watching:
            message = 'Manage idle schedules in Watched folders.' if not job or job['state']!='complete' else 'This batch folder is not watched.'
        elif job.get('paused'): message = 'This watch is paused'
        elif active: message = f"{job.get('priority','Normal')} priority · Every {job.get('minutes',15)} min while idle"
        elif job['state'] in ('stopped','attention'): message = 'Suspended · Resume in Batch index'
        elif job['state']=='waiting' and job['note'].startswith('Reconnect'): message = 'Waiting for original drive'
        else:
            minutes = int((job.get('due',0)-time()+59)//60)
            message = f'On · Next idle check in {minutes} min' if minutes>0 else 'On · Waiting for idle time'
        watch_note.setText(message)
        paused = active and not worker.stop.go.is_set()
        stopping = active and worker.stop.stop.is_set()
        pause.setVisible(active)
        stop.setVisible(active)
        pause.setText('Resume' if paused else 'Pause')
        pause.setEnabled(not stopping)
        stop.setEnabled(not stopping)
        find.setEnabled(not worker)
        batch.setEnabled(not worker)
        rate.setText('—')
        eta.setText('—')
        remaining.setText('No active batch')
        if not job:
            state.setText('Preparing batch' if active else 'No saved batch' if job is None else 'Unreadable checkpoint')
            done.clear()
            bar.setValue(0)
            note.setText('Choose a video folder in Batch index.' if not active else 'Starting…')
            counts.clear()
            return
        total = job['total']
        deferred = job.get('deferred',0)
        processed = job['reused']+job['new']+job['failed']+deferred
        left = max(0,total-processed)
        if active:
            status = 'Stopping' if stopping else 'Paused' if paused else {
                'inventory':'Checking folder','setup':'Loading model'}.get(job.get('stage'),'Indexing')
        else:
            status = {'waiting':job['note'] if job['note'].startswith('Waiting for') else 'Waiting for drive','running':'Interrupted','stopped':'Stopped',
                      'attention':'Needs attention','complete':'Finished with issues' if job['failed'] else 'Finished'}[job['state']]
        state.setText(status)
        done.setText(f'{processed:,} / {total:,} '+('checked' if deferred else 'processed'))
        bar.setValue(int(1000*processed/total) if total else 0)
        text = job['path']+'   /   '+job['note']
        note.setText(note.fontMetrics().elidedText(text,Qt.ElideMiddle,max(note.width(),175)))
        note.setToolTip(text)
        counts.setText(f"{job['new']:,} new   ·   {job['reused']:,} reused   ·   {job['failed']:,} failed   ·   {left:,} left")
        elapsed = 0
        if active and job.get('started'):
            start,generation = job['started']
            if worker.stop.pause_generation==generation: elapsed = max(0,monotonic()-start)
        waiting = active and worker.stop.gate and worker.stop.gate.status
        if waiting and not paused and not stopping:
            state.setText(waiting)
        if deferred: counts.setText(counts.text()+f" · {deferred:,} deferred")
        speed,seconds = stats.performance(dict(job,total=total-deferred),active,paused or stopping or waiting,elapsed)
        if speed: rate.setText(f'{speed:,.1f}')
        if seconds is not None:
            finish = datetime.now()+timedelta(seconds=min(seconds,31536000))
            eta.setText(finish.strftime('%H:%M' if finish.date()==datetime.now().date() else '%d %b %H:%M'))
            remaining.setText('~'+duration(seconds)+' left')
        elif active:
            remaining.setText(status if paused or stopping else 'After 3 timed clips' if job.get('measured',0)<3 else 'Recalculating…')

    timer = QTimer(box)
    timer.timeout.connect(tick)
    def finish(*_):
        timer.stop()
        closed.set()
        w.index_view = None
    box.finished.connect(finish)
    tick()
    timer.start(400)
    box.show()
