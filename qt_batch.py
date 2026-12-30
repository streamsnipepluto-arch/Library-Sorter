"""Qt controls for a single background video folder."""
from importlib import metadata
from pathlib import Path
import time
import scan_schedule

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox,QFileDialog,QLabel,QPlainTextEdit

import berserk_brand as brand
import media_batch as batch
import qt_media
import qt_video
from qt_tools import label,panel,row
import visual_tags
import volumes


def launch(w,job,previous,automatic=False,managed=False,changes=None):
    if w.worker: return
    packages = []
    for name,version in {**qt_media.PACKAGES,**visual_tags.PACKAGES}.items():
        try:
            if metadata.version(name)==version: continue
        except metadata.PackageNotFoundError: pass
        packages.append(name+'=='+version)
    if not automatic and not w.confirm('Index videos in this folder?',
        job['path']+'\n\nRefresh the local archive inventory including subfolders. Read new and changed videos '
        'to save scene times, previews and search data. Existing scene scans stay intact. '
        'No originals are moved or modified.\n\n'
        'Missing or damaged model files download from Hugging Face (up to 156 MB). '
        +('Install required packages from PyPI? '+', '.join(packages) if packages else 'No media is uploaded.')):
        return
    watch_pass = automatic and job.get("watch") is True
    directory = w.directory
    def setup(progress,cancel):
        if automatic and packages: raise ValueError('Resume manually to set up missing media tools.')
        for package in packages:
            visual_tags.checkpoint(cancel)
            qt_media.install_optional(progress,'video indexing',package)
        folder = directory/'visual-model'/visual_tags.REV
        visual_tags.prepare(folder,progress,cancel,download=not automatic)
        visual_tags.checkpoint(cancel)
        progress('Loading recognition model…')
        return visual_tags.Classifier(folder)
    def work(progress,cancel):
        return batch.run(directory,job,previous,progress,cancel,setup,qt_video.clip,
                         closing_app=lambda:w.exit_after_scan,watch_pass=watch_pass,managed=managed,changes=changes)
    def finish(result):
        if changes and result['state']=='complete':
            w.video_monitor.acknowledge(job['id'],changes)
        text = result['note']+' · '+batch.summary(result)
        w.status.setText(text)
        w.activity.append('Video batch · '+text)
    if not automatic: w.page(0)
    w.job(batch.TASK,work,finish,True,background=True,watch_pass=watch_pass)


def resume_if_ready(w):
    job = batch.read(w.directory)
    if not job or job.get('watch') or not job['auto'] or job['state'] not in ('running','waiting'): return False
    if job['uid'] not in volumes.online(): return False
    launch(w,job,job,True)
    return True


def watch_if_ready(w):
    if w.worker: return False
    try:
        jobs = batch.watches(w.directory)
        now = time.time()
        if not jobs or not scan_schedule.idle_enough(): return False
        mounts = volumes.online()
        job = batch.next_watch(jobs,mounts,now)
        changes = None
        if not job:
            info = w.video_monitor.snapshot()
            ready = [j for j in jobs if j['state']=='complete' and not j.get('paused')
                     and j['uid'] in mounts and info.get(j['id'],('',0,0))[2]]
            if not ready: return False
            job = min(ready,key=lambda j:(j.get('last_event',0),batch.PRIORITIES.index(j.get('priority','Normal'))))
            changes = w.video_monitor.take(job['id'])
            if not changes: return False
    except (ValueError,OSError,AttributeError) as exc:
        w.status.setText('Check watched folders · '+str(exc))
        return False
    if not job: return False
    launch(w,job,job,True,managed=True,changes=changes)
    return True


def show(w):
    if w.worker: return
    saved = batch.read(w.directory)
    box,body = w.dialog('Berserk Studios   /   Batch media indexing')
    box.setObjectName('batchIndex')
    heading = row(body)
    badge = QLabel()
    badge.setPixmap(QPixmap(str(brand.LOGO)).scaled(48,48,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    heading.addWidget(badge)
    label(heading,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    heading.addSpacing(16)
    label(heading,'Batch video indexing','title')
    heading.addStretch()
    label(heading,'LOCAL   /   READ ONLY MEDIA','eyebrow').setWordWrap(False)
    label(body,'Choose a folder once. Library Sorter checks subfolders and scans videos that have no saved scene results. '
          'Use Find footage in Asset library to search completed clips.','guide')
    state = {None:'No folder selected','running':'Interrupted','waiting':'Waiting for drive',
             'complete':'Finished','stopped':'Stopped','attention':'Needs attention'}
    label(body,state[saved['state'] if saved else None] if saved!={} else 'Unreadable checkpoint','metric')
    if saved:
        if saved.get('watch'):
            label(body,'Watching this folder while idle. Choosing another folder keeps this watch in Watched folders.')
        label(body,saved['path'],'brand')
        cards = row(body)
        for caption,key in [('VIDEOS','total'),('NEW SCANS','new'),('REUSED','reused'),('REVIEW','failed')]:
            part = panel(cards)
            label(part,caption,'eyebrow')
            label(part,f'{saved[key]:,}','metric')
        label(body,saved['note']+f"   /   {saved['skipped']:,} inventory entries skipped")
        if saved['issues']:
            label(body,'Items for review · first 50','brand')
            issues = QPlainTextEdit()
            issues.setReadOnly(True)
            issues.setPlainText('\n'.join(saved['issues']))
            body.addWidget(issues)
    body.addStretch()
    auto = QCheckBox('Next run · Resume automatically on restart or when the original drive reconnects')
    auto.setChecked(saved['auto'] if saved else True)
    body.addWidget(auto)
    label(body,'Keep the PC awake. Pause or stop from the main window or tray. Stop saves finished clips and waits for manual resume.')
    footer = row(body)
    w.button(footer,'Close',box.reject)
    def manage():
        import qt_watches
        box.accept()
        qt_watches.show(w)
    w.button(footer,'Watched folders…',manage)
    def forget():
        if w.confirm('Forget batch?','Remove this batch and its watch, if enabled? Indexed media and scene results stay available.'):
            batch.forget(w.directory,saved)
            box.accept()
            w.page(0)
    if saved is not None: w.button(footer,'Forget batch…',forget)
    footer.addStretch()
    def start(reuse):
        if reuse: job = dict(saved,auto=auto.isChecked())
        else:
            path = QFileDialog.getExistingDirectory(box,'Choose a video folder')
            if not path: return
            job = batch.choose(Path(path),auto.isChecked())
        box.accept()
        launch(w,job,saved)
    if saved:
        w.button(footer,'Check again' if saved['state']=='complete' else 'Resume batch',lambda:start(True),'primary')
    if saved is None or saved and saved['state']=='complete':
        w.button(footer,'Choose folder…',lambda:start(False),'primary' if not saved else '')
    box.open()
