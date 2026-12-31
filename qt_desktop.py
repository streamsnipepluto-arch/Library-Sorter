"""Berserk Studios / Library Sorter. Qt desktop, sharing the classic file engine."""
import os
from pathlib import Path
import shutil
import sys
import time
from contextlib import closing
from datetime import datetime

ROOT = Path(__file__).resolve().parent
if sys.flags.isolated:
    sys.path.insert(0,str(ROOT))

from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QPushButton,
    QHBoxLayout,QVBoxLayout,QFrame,QTableWidget,QTableWidgetItem,QHeaderView,
    QMessageBox,QFileDialog,QComboBox,QLineEdit,QInputDialog,QProgressBar,
    QAbstractItemView,QSplitter,QDialog,QPlainTextEdit)

from operations import ScanControl
from operation_metrics import WorkMeter
import adaptive_performance as performance
from workload_schedule import IdleGate
import import_sessions
import qt_camera
import qt_batch, media_batch
import qt_ingest
import camera_devices, qt_devices
import live_sources
import qt_tray
import scan_jobs, scan_schedule as schedule
import manual_bin
import project_schedule
import recovery_drills
import recovery_drift
import qt_recovery_drift
import sorter as fs
import weekly, volumes, pipelines, receipts, filing_rules, archive_index
import universal_index as index
import universal_duplicates as matches
import berserk_brand as brand
import transfer_plan, transfer_recovery, reclamation, cleanup_activity, purge_audit
import duplicate_cleanup, quarantine, qt_space, launcher
from duplicates import size_text, Cancelled

STYLE = """
QWidget {background:#101011;color:#f3f3f3;font:14px 'Segoe UI';}
QFrame#rail,QFrame#rail QLabel {background:#080809;}
QFrame#panel,QFrame#panel QLabel {background:#1b1b1d;border-radius:10px;}
QLabel#brand {font-size:15px;font-weight:700;}
QLabel#guide {background:#1c1c1f;border:1px solid #313134;border-radius:8px;padding:13px;color:#e0e0e3;}
QLabel#title {font-size:29px;font-weight:650;}
QLabel#metric {font-size:24px;font-weight:600;}
QLabel#sub {color:#b7b7bc;font-size:13px;}
QLabel#eyebrow {color:#aeafb4;font-size:11px;font-weight:600;letter-spacing:1px;}
QPushButton,QLineEdit,QComboBox {border:1px solid #39393c;background:#1c1c1e;padding:9px 13px;border-radius:6px;}
QPushButton:hover {background:#363639;}
QPushButton:focus,QLineEdit:focus {border:1px solid #aaa;}
QPushButton#nav {text-align:left;background:transparent;border:none;padding:10px;color:#bcbcc0;}
QPushButton#nav:hover,QPushButton#nav:checked {background:#29292c;color:white;}
QPushButton#primary {background:#f0f0f1;color:#101011;border:none;font-weight:600;}
QPushButton#primary:disabled {color:#999;background:#242426;}
QPushButton#primary:hover {background:#ccc;}
QPushButton:disabled,QPushButton#primary:disabled {color:#808085;background:#242426;}
QTableWidget::item:hover,QTreeWidget::item:hover {background:#2c2c30;}
QTableWidget::item:selected,QTreeWidget::item:selected {background:#434348;color:white;}
QTableWidget::item {padding:0 8px;}
QTableWidget,QTreeWidget,QPlainTextEdit {alternate-background-color:#19191c;background:#161618;border:1px solid #2b2b2e;border-radius:6px;selection-background-color:#404044;selection-color:white;}
QHeaderView::section {background:#222224;color:#bdbdc1;text-align:left;border:none;padding:10px;}
QProgressBar {border:none;background:#28282a;max-height:5px;}
QProgressBar::chunk {background:#eee;}
QScrollBar {background:#19191a;}
QScrollBar::handle {background:#454548;min-height:28px;}
"""


from qt_tools import Tools, label, row, panel, combo, table, fill, selected, chosen, field, search_shortcut
import app_cleanup, deep_storage, storage, live_transfer
from PySide6.QtWidgets import QCheckBox
from PySide6.QtCore import QTimer


class Worker(QThread):
    progress = Signal(str)

    def __init__(self,fn,transfer=False):
        super().__init__()
        self.meter = live_transfer.Meter()
        self.work = WorkMeter()
        self.batch_snapshot = None
        self.scheduled_backup = False
        self.fn = fn
        self.stop = ScanControl()
        self.transfer = transfer_recovery.Controls(self.notify,self.meter) if transfer else None
        self.error = None
        self.stamp = 0.

    def notify(self,msg):
        if time.monotonic()-self.stamp>.12:
            self.progress.emit(str(msg))
            self.stamp = time.monotonic()

    def run(self):
        try:
            def progress(message): self.notify(message)
            progress.meter = self.meter
            progress.work = self.work
            progress.batch = lambda snapshot:setattr(self,"batch_snapshot",snapshot)
            if (not self.scheduled_backup and self.stop.gate
                    and not isinstance(self.stop.gate,media_batch.WatchGate) and self.stop.is_set()):
                raise Cancelled()
            self.result = self.fn(self.transfer or progress,self.stop)
        except Exception as exc:
            self.error = exc
        finally:
            if self.stop.pacer: self.stop.pacer.close()


def commit_week(rows,settings,notify):
    if settings is None or not rows:
        raise ValueError('Build a weekly plan first.')
    sources = {r.src for r in rows}
    for r in rows:
        if (not r.checked or r.status!='Ready' or r.operation not in ('Copy','Move') or
                r.origin is None or (r.partner and (r.operation!='Copy' or r.partner not in sources))):
            raise ValueError('Invalid selection. Keep Live Photo pairs together and rebuild the plan.')
    batch = sorted(rows,key=lambda r:(fs.timeline.group(r),r.naming.number) if r.naming else (('~',''),0))
    return fs.execute_batch(batch,{r.src for r in batch if r.operation=='Move'},settings,'WEEKLY',notify)


class Studio(Tools,QMainWindow):
    pages = ('Command center','Organize','Storage','Duplicates','Archives','Transfers','Recovery','Rules','Cleanup','Reclaim')

    def __init__(self):
        super().__init__()
        self.setWindowTitle(brand.TITLE)
        self.setWindowIcon(QIcon(str(brand.LOGO)))
        self.setMinimumSize(1000,650)
        self.resize(1320,820)
        self.directory = fs.logdir()
        self.tray = None
        self.worker = None
        self.background = False
        self.exit_after_scan = False
        self.staged = None
        self.sources = weekly.sources(self.directory,fs.defaults())
        root = QWidget()
        self.setCentralWidget(root)
        container = QHBoxLayout(root)
        container.setContentsMargins(0,0,0,0)
        self.sidebar = QFrame()
        self.sidebar.setObjectName('rail')
        self.sidebar.setFixedWidth(202)
        rail = QVBoxLayout(self.sidebar)
        rail.setContentsMargins(14,18,14,16)
        rail.setSpacing(4)
        container.addWidget(self.sidebar)
        logo = row(rail)
        badge = QLabel()
        badge.setPixmap(QPixmap(str(brand.LOGO)).scaled(57,57,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        logo.addWidget(badge)
        label(logo,'BERSERK\nS T U D I O S','brand')
        rail.addSpacing(14)
        self.tabs = []
        for i,name in enumerate(self.pages):
            btn = self.button(rail,f'{i:02}    {name}',lambda n=i:self.page(n),'nav')
            btn.setCheckable(True)
            btn.setShortcut('Ctrl+'+str(i))
            self.tabs.append(btn)
        rail.addStretch()
        self.devices = camera_devices.Monitor(self.directory)
        self.seen_cards = set()
        self.devices_button = self.button(rail,'Devices',lambda:qt_devices.show(self))
        self.schedule_button = self.button(rail,'Scan schedule',self.schedule_dialog)
        self.button(rail,'Open reports',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.directory))))
        label(rail,'LIBRARY SORTER   /   '+brand.VERSION,'eyebrow')
        body = QVBoxLayout()
        container.addLayout(body,1)
        body.setContentsMargins(22,20,24,16)
        body.setSpacing(14)
        header = row(body)
        self.title = label(header,'','title')
        header.addStretch()
        import qt_projects
        import qt_index_dashboard
        self.index_button = self.button(header,'Indexing dashboard',lambda:qt_index_dashboard.show(self))
        self.production_button = self.button(header,'Production dashboard',lambda:qt_projects.launch(self))
        self.live_button = self.button(header,'Smart Inbox',self.live_dialog)
        self.tray_button = QPushButton('System tray')
        header.addWidget(self.tray_button)
        self.tray_button.hide()
        self.host = QVBoxLayout()
        body.addLayout(self.host,1)
        self.loader = QProgressBar()
        self.loader.setRange(0,0)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.meter_update)
        self.loader.hide()
        body.addWidget(self.loader)
        foot = row(body)
        self.status = label(foot,'Ready   /   Local files only')
        foot.addStretch()
        self.activity = []
        self.mode = performance.load(self.directory)
        self.idle_only = performance.idle_enabled(self.directory)
        self.speed = self.button(foot,'Performance',self.performance_dialog)
        self.speed.setToolTip('Background scans and proxies · '+self.mode)
        self.run_now = self.button(foot,'Run now',self.override_idle)
        self.run_now.hide()
        self.button(foot,'Operations',self.operations)
        self.pause = self.button(foot,'Pause',self.toggle_pause)
        self.pause.hide()
        self.cancel = self.button(foot,'Stop scan',self.request_stop)
        self.cancel.hide()
        self.content = None
        self.scheduled = None
        self.page(0)
        self.scheduler = QTimer(self)
        self.scheduler.timeout.connect(self.check_schedule)
        self.scheduler.start(30000)
        self.schedule_caption()

        import project_monitor, migration_health
        self.migration_monitor = migration_health.Monitor(self.directory)
        self.project_monitor = project_monitor.Monitor(self.directory)
        import video_events
        self.video_monitor = video_events.Monitor(self.directory)
        self.monitor = None
        self.live_timer = QTimer(self)
        self.live_timer.timeout.connect(self.live_update)
        self.live_timer.timeout.connect(self.check_projects)
        self.live_timer.start(2000)
        self.restart_live()

    def check_projects(self):
        monitor = self.project_monitor
        busy = bool(self.worker or QApplication.activeModalWidget() or QApplication.activePopupWidget())
        health = self.migration_monitor
        message = health.tick(busy or monitor.thread is not None)
        if message and self.tray:
            self.tray.notify('Migration health',message)
        notice = monitor.tick(busy or health.thread is not None)
        if notice and self.tray:
            self.tray.notify('Project registry', notice)
        tab = self.tabs[2]
        total = monitor.pending+health.pending
        tab.setText('02    Storage' + (f' · {total:,}' if total else ''))
        tab.setToolTip(monitor.error or health.error or f'{health.pending} migration alerts · {len(monitor.rules)} monitored folders · '
                       f'{monitor.pending} projects to review')

    def restart_live(self):
        if self.monitor: self.monitor.stop.set()
        self.monitor = None
        self.reported = {}
        if (self.directory/'live-enabled').is_file():
            self.monitor = live_sources.Monitor(self.directory,self.sources,fs)
            self.monitor.thread.start()
        self.live_update()

    def live_update(self):
        events = self.video_monitor.snapshot()
        queued = sum(item[1] for item in events.values())
        self.index_button.setText('Indexing dashboard'+(f' · {queued:,}' if queued else ''))
        self.index_button.setToolTip(f'{queued:,} file changes detected · {sum(i[2] for i in events.values()):,} ready for idle indexing')
        qt_devices.update(self)
        if not self.monitor:
            self.live_button.setText('Smart Inbox · Off')
            self.live_button.setToolTip('Monitor weekly source folders')
            return
        status,changes = self.monitor.latest
        self.live_button.setText(f'Smart Inbox · {len(changes):,}')
        self.live_button.setToolTip(status)
        if changes is self.reported: return
        new = sum(self.reported.get(k)!=v for k,v in changes.items())
        self.reported = changes
        if new and self.tray: self.tray.notify('Smart Inbox',f'{len(changes):,} files to review')

    def live_dialog(self):
        box,layout = self.dialog('Smart Inbox')
        label(layout,'Smart Inbox','title')
        label(layout,'New and changed files from Organize. Monitoring saves local metadata between sessions. '
              'Wait for imports to finish. Review and dismissal apply to all matching pages.','guide')
        status = label(layout,'')
        filters = row(layout)
        groups = combo(filters,['All imports'])
        groups.setMinimumContentsLength(18)
        groups.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        search = field(filters,'Search names and folders')
        view = table(layout,['File','Import folder','Size'],'No matching files. Add sources in Organize or clear the filters.')
        view.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        paging = row(layout)
        previous = self.button(paging,'Previous',lambda:draw(offset-200))
        position = label(paging,'')
        following = self.button(paging,'Next',lambda:draw(offset+200))
        bar = row(layout)
        def toggle():
            marker = self.directory/'live-enabled'
            if self.monitor: marker.unlink(missing_ok=True)
            else: marker.touch()
            self.restart_live()
            update()
        def dismiss():
            batch = shown
            if self.monitor and self.confirm('Dismiss inbox items?',
                    f'Dismiss {len(batch):,} matching files across all pages? Originals stay on disk. '
                    'Edited versions can appear again. The full weekly plan remains available.'):
                self.monitor.dismiss(batch)
                self.live_update()
                update()
        switch = self.button(bar,'',toggle)
        clear = self.button(bar,'Dismiss changes',dismiss)
        bar.addStretch()
        self.button(bar,'Close',box.reject)
        review = self.button(bar,'Review changes',box.accept,'primary')
        cached,shown,offset = None,{},0
        grouped = {}
        def draw(start=0):
            nonlocal offset
            offset = max(0,min(start,((len(shown)-1)//200)*200))
            from itertools import islice
            rows = list(islice(shown.items(),offset,offset+200))
            fill(view,[(path.name,str(path.parent),size_text(sig[2])) for (_,path),sig in rows])
            previous.setEnabled(offset>0)
            following.setEnabled(offset+200<len(shown))
            total = sum(sig[2] for sig in shown.values())
            position.setText(f'{offset+1 if shown else 0:,}–{offset+len(rows):,} of {len(shown):,} matching · {size_text(total)}')
            review.setEnabled(bool(shown) and not self.worker)
            clear.setEnabled(bool(shown))
        def apply_filter(*_):
            nonlocal shown
            query = search.text().strip().casefold()
            selected = groups.currentData()
            shown = {key:sig for key,sig in (cached or {}).items()
                     if (selected is None or grouped[key]==selected) and query in str(key[1]).casefold()}
            draw()
        def update():
            nonlocal cached,grouped
            message,changes = self.monitor.latest if self.monitor else ('Monitoring off · Saved history resumes when enabled.',{})
            switch.setText('Stop monitoring' if self.monitor else 'Start monitoring')
            status.setText(message)
            if cached==changes: return
            chosen = groups.currentData()
            modes = pipelines.sources(self.sources,volumes.online(),pipelines.load(self.directory))
            grouped = {key:str(live_sources.inbox.group(key[1],key[0],modes)) for key in changes}
            cached = dict(sorted(changes.items(),key=lambda item:(grouped[item[0]].casefold(),str(item[0][1]).casefold())))
            groups.blockSignals(True)
            try:
                groups.clear()
                groups.addItem('All imports')
                names = set(grouped.values())
                if chosen: names.add(chosen)
                for name in sorted(names,key=str.casefold):
                    groups.addItem(f'{Path(name).name}  ·  {name}',name)
                if chosen: groups.setCurrentIndex(groups.findData(chosen))
            finally: groups.blockSignals(False)
            apply_filter()
        search.textChanged.connect(apply_filter)
        groups.currentIndexChanged.connect(apply_filter)
        timer = QTimer(box)
        timer.timeout.connect(lambda:self.safe(update))
        timer.start(1500)
        update()
        if box.exec()==QDialog.Accepted and shown and not self.worker:
            self.week(changes=shown)

    def launch(self,hidden=False):
        if os.name=='nt' and self.devices.thread.ident is None:
            self.devices.thread.start()
        self.tray = qt_tray.Tray(self)
        QTimer.singleShot(1200,self.check_batch)
        self.tray_button.setMenu(self.tray.menu)
        self.tray_button.show()
        if not hidden or not self.tray.hide():
            self.show()

    def schedule_caption(self):
        try:
            plan = schedule.load(self.directory)
            text = ('Next · '+plan.due if plan.enabled else 'Scheduling off')
            self.schedule_button.setText('Scan schedule' + ('  ·  On' if plan.enabled else ''))
            self.schedule_button.setToolTip(text+'\n'+plan.last)
        except (OSError,ValueError) as exc:
            self.schedule_button.setText('Check schedule')
            self.schedule_button.setToolTip(str(exc))

    def schedule_dialog(self):
        from PySide6.QtWidgets import QTimeEdit
        from PySide6.QtCore import QTime
        dialog = QDialog(self)
        dialog.setWindowTitle('Berserk Studios   /   Scan schedule')
        dialog.setMinimumWidth(480)
        layout = QVBoxLayout(dialog)
        try:
            plan = schedule.load(self.directory)
        except ValueError as exc:
            label(layout,str(exc),'guide')
            plan = schedule.Plan()
        label(layout,'Scan schedule','title')
        label(layout,'Scan all connected drives while Library Sorter is open. Missed scans run once when available. No files are moved or deleted.','guide')
        def check(text,value):
            box = QCheckBox(text)
            box.setChecked(value)
            layout.addWidget(box)
            return box
        enabled = check('Enable automatic inventory',plan.enabled)
        line = row(layout)
        day = combo(line,schedule.DAYS)
        day.setCurrentIndex(plan.day)
        clock = QTimeEdit(QTime(plan.minute//60,plan.minute%60))
        clock.setDisplayFormat('HH:mm')
        line.addWidget(clock)
        label(line,'Local time')
        idle = check('Wait for 5 minutes without keyboard or mouse input',plan.idle)
        idle.setEnabled(os.name=='nt')
        low = check('Use low CPU priority',plan.low)
        compare = check('Check duplicate files after inventory',plan.compare)
        line = row(layout)
        label(line,'Minimum file size')
        minimum = combo(line,[str(n)+' MiB' for n in schedule.MINIMUMS])
        minimum.setCurrentIndex(schedule.MINIMUMS.index(plan.minimum))
        minimum.setEnabled(plan.compare)
        compare.toggled.connect(minimum.setEnabled)
        label(layout,'Leave Command center, Storage or Duplicates open, including in the tray. Active jobs, dialogs and saved scans take priority.')
        label(layout,('Next due · '+plan.due if plan.enabled else 'Currently off')+
              ('\nLast run · '+plan.last if plan.last else ''),'eyebrow')
        buttons = row(layout)
        self.button(buttons,'Cancel',dialog.reject)
        self.button(buttons,'Save schedule',dialog.accept,'primary')
        if dialog.exec()!=QDialog.Accepted: return
        t = clock.time()
        new = schedule.Plan(False,day.currentIndex(),t.hour()*60+t.minute(),compare.isChecked(),
                            schedule.MINIMUMS[minimum.currentIndex()],idle.isChecked(),low.isChecked(),last=plan.last)
        if enabled.isChecked():
            new = new.advance(datetime.now())
            if plan.enabled and (new.day,new.minute)==(plan.day,plan.minute):
                new = schedule.replace(new,due=plan.due)
        schedule.save(self.directory,new)
        self.schedule_caption()
        self.status.setText('Next scan due · '+new.due if new.enabled else 'Scan scheduling off')

    def schedule_page(self):
        return self.current_page in (0,2,3) and self.title.text()==self.pages[self.current_page]

    def check_batch(self):
        if (self.worker or not (self.isVisible() or (self.tray and self.tray.hidden))
                or not self.schedule_page() or QApplication.activeModalWidget() or QApplication.activePopupWidget()):
            return False
        return qt_batch.resume_if_ready(self)

    def check_schedule(self):
        if self.check_batch(): return
        if (self.worker or not (self.isVisible() or (self.tray and self.tray.hidden))
                or not self.schedule_page()
                or QApplication.activeModalWidget() or QApplication.activePopupWidget()): return
        try:
            plan = schedule.load(self.directory)
            started = schedule.claim(self.directory,plan,datetime.now())
        except (ValueError,OSError) as exc:
            self.status.setText('Scheduling paused · '+str(exc))
            return
        if started is None:
            import qt_project_schedule
            if qt_project_schedule.dispatch(self): return
            import qt_recovery_drills
            if qt_recovery_drills.dispatch(self): return
            if qt_recovery_drift.dispatch(self): return
            qt_batch.watch_if_ready(self)
            return
        self.scheduled = started
        self.schedule_caption()
        def finished(skipped):
            if skipped:
                self.status.setText('Scheduled inventory skipped drives. See Operations.')
                self.activity.extend(skipped)
        self.job('Scheduled scan',lambda p,c:schedule.execute(self.directory,fs,p,c,started),
                 finished,True,background=True)

    def safe(self,fn):
        try: fn()
        except Exception as ex: self.warn(str(ex))

    def warn(self,msg):
        QMessageBox.warning(self,'Library Sorter',msg)

    def confirm(self,title,msg):
        box = QMessageBox(QMessageBox.Question,title,'',QMessageBox.Yes|QMessageBox.No,self)
        box.setTextFormat(Qt.PlainText)
        box.setText(msg)
        box.setDefaultButton(QMessageBox.No)
        return box.exec()==QMessageBox.Yes

    def button(self,layout,name,fn,kind=''):
        btn = QPushButton(name)
        btn.setObjectName(kind)
        btn.clicked.connect(lambda _=False:self.safe(fn))
        layout.addWidget(btn)
        return btn

    def override_idle(self):
        if self.worker and self.worker.stop.gate:
            self.worker.stop.gate.override.set()
            self.run_now.hide()
            self.status.setText('Idle wait bypassed for this job')

    def set_performance(self,mode,idle=False):
        performance.save(self.directory,mode,idle)
        self.idle_only = idle
        self.mode = mode
        self.speed.setToolTip('Background scans and proxies · '+mode)
        if self.worker and self.worker.stop.pacer: self.worker.stop.pacer.mode = mode

    def performance_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Berserk Studios   /   Performance')
        dialog.setFixedWidth(490)
        layout = QVBoxLayout(dialog)
        label(layout,'Background performance','title')
        label(layout,'Auto slows scans and proxy creation when Windows reports high CPU, memory, GPU or disk use. '
              'Editing keeps them slower. Full speed removes these delays.','guide')
        modes = QComboBox()
        modes.addItems(performance.MODES)
        modes.setCurrentText(self.mode)
        layout.addWidget(modes)
        from PySide6.QtWidgets import QCheckBox
        idle = QCheckBox('Wait for 5 idle minutes and available resources')
        idle.setEnabled(os.name=='nt')
        idle.setChecked(self.idle_only)
        layout.addWidget(idle)
        label(layout,'For new drive scans, proxy batches and archive checks. Input pauses work at checkpoints. Run now bypasses the wait for one job.')
        text = label(layout,'')
        def refresh():
            pacer = self.worker and self.worker.stop.pacer
            gate = self.worker and self.worker.stop.gate
            text.setText((gate and gate.status) or (pacer.status if pacer else 'No managed job running.'))
        refresh()
        timer = QTimer(dialog)
        timer.timeout.connect(refresh)
        timer.start(500)
        label(layout,'Speed applies immediately. Idle settings apply to future jobs. Playback and file transfers are unchanged.')
        def apply():
            self.set_performance(modes.currentText(),idle.isChecked())
            dialog.accept()
        self.button(layout,'Apply',apply)
        dialog.exec()
        dialog.deleteLater()

    def operations(self):
        import qt_workloads
        qt_workloads.show(self)

    def session_history(self):
        lines = list(reversed(self.activity))
        if self.worker: lines.insert(0,self.task_name+'   '+self.status.text())
        self.report('Operations this session','\n'.join(lines) or 'No operations yet.')

    def request_stop(self):
        if not self.worker: return
        self.pause.setEnabled(False)
        self.cancel.setEnabled(False)
        self.status.setText('Stopping at the next safe checkpoint…')
        if self.worker.transfer: self.worker.transfer.cancel()
        else: self.worker.stop.set()

    def toggle_pause(self):
        if not self.worker: return
        control = self.worker.transfer
        if control:
            if control.go.is_set(): control.pause()
            else: control.resume()
        else: self.worker.stop.toggle()
        paused = not (control or self.worker.stop).go.is_set()
        self.pause.setText('Resume' if paused else 'Pause')
        self.status.setText('Pausing at next checkpoint…' if paused else 'Resuming…')

    def scan_job(self,kind,args=(),resume=None):
        if self.worker: return
        if resume is None and scan_jobs.read(self.directory) is not None:
            self.page(0)
            self.status.setText('Resume or discard the saved scan first.')
            return
        def finished(result):
            if kind=='index' and result:
                if self.tray and self.tray.hidden:
                    self.activity.extend(result)
                    self.status.setText('Drives skipped · See Operations')
                    return
                self.report('Drives skipped · previous snapshots retained','\n'.join(result))
        name = 'Indexing drives' if kind=='index' else 'Comparing indexed files'
        self.job(name,lambda p,c:scan_jobs.run(self.directory,fs,p,c,kind,args,resume),
                 finished,True,background=True)

    def scan_view(self):
        if self.current_page in (2,3):
            for button in self.content.findChildren(QPushButton):
                if button.text() not in ('Parent','Previous','Next','Paths','Scan notes'):
                    button.setEnabled(False)
        else:
            self.content.setEnabled(False)

    def job(self,name,fn,done,cancellable=False,transfer=False,background=False,verification=False,watch_pass=False,backup_idle=False):
        if self.worker: return
        self.project_monitor.interrupt()
        self.migration_monitor.interrupt()
        self.background = background
        self.sidebar.setEnabled(background)
        self.production_button.setEnabled(False)
        self.live_button.setEnabled(False)
        self.devices_button.setEnabled(False)
        self.schedule_button.setEnabled(False)
        if background: self.scan_view()
        else: self.content.setEnabled(False)
        self.status.setText(name+'…')
        self.loader.setRange(0,0)
        self.loader.show()
        self.tick.start(220)
        self.task_name = name
        self.started = time.monotonic()
        self.cancel.setText("Stop transfer" if transfer else "Stop scan")
        self.pause.setEnabled(True)
        self.cancel.setEnabled(True)
        self.pause.setVisible(cancellable or transfer)
        self.pause.setText('Pause')
        self.cancel.setVisible(cancellable or transfer)
        self.worker = Worker(fn,transfer)
        self.worker.scheduled_backup = name in (project_schedule.TASK,recovery_drills.TASK)
        if self.worker.scheduled_backup: self.cancel.setText('Stop backup')
        if name==recovery_drills.TASK: self.cancel.setText('Stop drill')
        if background or verification:
            control = self.worker.stop
            if verification: self.cancel.setText('Stop check')
            if watch_pass:
                control.gate = media_batch.WatchGate()
            elif backup_idle or self.idle_only or (self.scheduled and self.scheduled.idle):
                control.gate = IdleGate()
                self.run_now.show()
            control.pacer = performance.Manager(self.mode,wait=control.stop.wait)
        self.worker.progress.connect(self.status.setText)
        self.complete = done
        self.worker.finished.connect(self.finish)
        if watch_pass or (self.scheduled and self.scheduled.low):
            self.worker.start(QThread.LowPriority)
        else: self.worker.start()

    def meter_update(self):
        if self.worker and self.worker.stop.pacer:
            gate = self.worker.stop.gate
            waiting = gate and gate.status
            if waiting: self.status.setText(waiting)
            elif getattr(self,'idle_waiting',False): self.status.setText(self.task_name+'…')
            self.idle_waiting = bool(waiting)
            state = self.worker.stop.pacer.status
            self.speed.setText('Easing off' if state.startswith('Easing off') else 'Performance')
            self.speed.setToolTip(self.mode+' · '+state)
        frame = self.worker and self.worker.meter.latest
        if self.worker and self.worker.stop.waiting.is_set(): self.status.setText('Paused')
        if not frame: return
        self.loader.setRange(0,1000)
        self.loader.setValue(min(1000,int(1000*frame.staged/max(1,frame.total))))
        self.status.setText(f'{frame.source} → {frame.target}   {frame.operation}   {frame.phase}   {size_text(frame.staged)} / {size_text(frame.total)}   {size_text(int(frame.speed))}/s   ETA {live_transfer.duration(frame.eta)}')

    def finish(self):
        if self.task_name in ("Importing cameras","Shoot workflow"): self.devices.wake.set()
        self.tick.stop()
        w,self.worker = self.worker,None
        self.run_now.hide()
        self.idle_waiting = False
        self.speed.setText('Performance')
        self.speed.setToolTip('Background scans and proxies · '+self.mode)
        self.sidebar.setEnabled(True)
        self.production_button.setEnabled(True)
        self.live_button.setEnabled(True)
        self.devices_button.setEnabled(True)
        self.schedule_button.setEnabled(True)
        self.content.setEnabled(True)
        self.loader.hide()
        self.cancel.hide()
        self.pause.hide()
        outcome = ('Cancelled' if w.stop.stop.is_set() or (w.transfer and w.transfer.cancelled.is_set()) else 'Failed') if w.error else 'Finished'
        self.activity.append(f'{self.task_name}   {outcome}   {time.monotonic()-self.started:.1f}s')
        w.deleteLater()
        done,self.complete = self.complete,None
        if self.scheduled:
            plan,self.scheduled = self.scheduled,None
            if not w.error and w.result: outcome = 'Drives skipped' + (' · comparison skipped' if plan.compare else '')
            try: schedule.complete(self.directory,plan,outcome,datetime.now())
            except (ValueError,OSError) as exc: self.activity.append('Schedule status unavailable · '+str(exc))
            self.schedule_caption()
        if self.background:
            batch_active = self.task_name==media_batch.TASK
            if batch_active and not w.error:
                if w.result['state']!='complete': outcome = w.result['state'].capitalize()
                elif w.result['failed']: outcome = 'Finished with issues'
                self.activity[-1] = self.task_name+'   '+outcome
            drill = self.task_name==recovery_drills.TASK
            if drill and not w.error:
                outcome = w.result
            if self.tray:
                if not w.error and isinstance(w.result,list) and w.result: outcome = 'Drives skipped'
                quiet_watch = (batch_active and not w.error and w.result.get('watch_pass')
                               and not w.result['new'] and w.result['state'] in ('complete','waiting'))
                if self.task_name==recovery_drift.TASK and not w.error:
                    outcome = qt_recovery_drift.summary(w.result)
                    quiet_watch = not (w.result.new or w.result.warnings)
                if not quiet_watch: self.tray.notify(self.task_name,outcome)
            self.background = False
            self.safe(lambda:self.page(self.current_page))
            saved = scan_jobs.read(self.directory) is not None or batch_active
            if drill:
                self.status.setText('Drill stopped · review Recovery drills' if w.error else outcome)
            elif w.scheduled_backup:
                self.status.setText('Backup stopped · review Backup schedules' if w.error else 'Backup complete')
            else:
                self.status.setText(('Scan saved · Resume in Command center' if saved else 'Scan stopped') if w.error
                                else self.task_name+' complete')
            if batch_active and w.error:
                self.status.setText('Video indexing stopped. Check Batch index in Command center.')
            if self.exit_after_scan:
                self.exit_after_scan = False
                if not w.error or ((saved or w.scheduled_backup) and isinstance(w.error,Cancelled)):
                    if self.tray: self.tray.quit()
                    else: self.close()
                    return
            if w.error:
                if not isinstance(w.error,Cancelled):
                    if self.tray and self.tray.hidden: self.activity.append(str(w.error))
                    else: self.warn(str(w.error))
            else: self.safe(lambda:done(w.result))
            return
        if w.error:
            self.status.setText('Copy imported. Validation stopped. Use Storage → Validate copy.' if self.task_name=='Copy imported · validating files'
                                else 'Workflow stopped. Check Recovery and the workflow report.' if self.task_name=='Shoot workflow'
                                else 'Queue stopped. Open Operations to resume.' if self.task_name=='Workload queue'
                                else 'Stopped. Check Recovery if any transfers started.')
            if not isinstance(w.error,(Cancelled,InterruptedError)): self.warn(str(w.error))
            return
        self.status.setText('Complete')
        self.safe(lambda:done(w.result))

    def closeEvent(self,event):
        if (self.tray and not self.tray.quitting and not self.exit_after_scan
                and self.tray.close_option.isChecked() and self.tray.hide()):
            event.ignore()
            return
        if self.worker:
            event.ignore()
            if self.background:
                worker = self.worker
                prompt = ('Stop the current backup and close? The schedule will retry next interval.'
                          if worker.scheduled_backup else 'Stop at a safe checkpoint and close? Resume later in Command center.')
                if self.task_name==recovery_drills.TASK:
                    prompt = 'Stop the recovery drill and close after temporary cleanup?'
                if not self.exit_after_scan and self.confirm('Save and close?', prompt):
                    if self.worker is worker:
                        self.exit_after_scan = True
                        self.request_stop()
                    elif not self.worker: self.shutdown(event)
                return
            self.warn('Finish the current operation or stop the scan before closing.')
        else:
            self.shutdown(event)

    def shutdown(self,event):
        self.devices.close()
        self.live_timer.stop()
        self.project_monitor.interrupt()
        self.migration_monitor.interrupt()
        self.video_monitor.stop.set()
        if self.monitor: self.monitor.stop.set()
        self.scheduler.stop()
        if self.tray: self.tray.shutdown()
        event.accept()

    def page(self,n,*,catalog=False,assets=False):
        if self.worker and not self.background: return
        self.current_page = n
        if self.content:
            self.host.removeWidget(self.content)
            self.content.hide()
            self.content.deleteLater()
        self.content = QWidget()
        self.host.addWidget(self.content)
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0,0,0,0)
        self.body.setSpacing(12)
        self.title.setText(self.pages[n])
        for j,btn in enumerate(self.tabs): btn.setChecked(n==j)
        if assets:
            import qt_assets
            qt_assets.show(self)
            return
        if catalog:
            import qt_catalog
            qt_catalog.show(self)
            return
        (self.home,self.organize,self.storage,self.duplicates,self.archives,self.transfers,
         self.recovery,self.rules,self.cleanup,self.reclaim)[n]()
        if self.background: self.scan_view()

    def home(self):
        drives = volumes.online()
        history = receipts.history(self.directory)
        pending = transfer_recovery.pending(self.directory)
        cards = row(self.body)
        for name,value in [('ONLINE VOLUMES',len(drives)),('WEEKLY SOURCES',len(self.sources)),
                           ('INTERRUPTED',len(pending)),('RECEIPTS',len(history))]:
            box = panel(cards)
            label(box,name,'eyebrow')
            label(box,f'{value:,}','metric')
        middle = row(self.body)
        visual = panel(middle,3)
        top = row(visual)
        label(top,'STORAGE   /   LIVE CAPACITY','eyebrow')
        top.addStretch()
        self.button(top,'Asset library',lambda:self.page(4,assets=True))
        self.button(top,'Ingest center',lambda:qt_ingest.show(self),'primary')
        self.button(top,'Explore drives  →',lambda:self.page(2))
        graph = qt_space.explorer()
        visual.addWidget(graph,1)
        data = []
        drive_ids = []
        for uid,mount in drives.items():
            try: usage = shutil.disk_usage(mount)
            except OSError: continue
            data.append((str(mount),usage.used))
            drive_ids.append(uid)
            line = row(visual)
            label(line,str(mount),'brand')
            gauge = QProgressBar()
            gauge.setRange(0,1000)
            gauge.setValue(int(1000*usage.used/max(usage.total,1)))
            gauge.setTextVisible(False)
            line.addWidget(gauge,1)
            label(line,f'{size_text(usage.free)} free of {size_text(usage.total)}')
        graph.populate(data)
        def explore(i):
            self.requested_drive = drive_ids[i] if i>=0 else None
            self.page(2)
        graph.chosen.connect(lambda i:self.safe(lambda:explore(i)))
        side = panel(middle,2)
        side.parentWidget().setStyleSheet('QPushButton {padding:5px 10px;}')
        label(side,'WEEKLY ROUTINE','eyebrow')
        label(side,'Organize my files','metric')
        label(side,'Prepare a verified plan from saved folders. Review every move before it starts.')
        if self.staged:
            self.button(side,'Continue preview  →',self.preview,'primary')
        elif self.sources:
            self.button(side,'Build weekly plan  →',self.week,'primary')
        else:
            self.button(side,'Add your first folder  →',self.add,'primary')
        self.button(side,'Configure sources',lambda:self.page(1))
        side.addSpacing(12)
        label(side,'NEXT ACTIONS','eyebrow')
        if pending: self.button(side,'Review interrupted transfers',lambda:self.page(6),'primary')
        import qt_incoming
        import qt_cut_projects
        shoots = row(side)
        self.button(shoots,'Incoming shoots…',lambda:qt_incoming.show(self))
        self.button(shoots,'Production studio',lambda:qt_cut_projects.show(self),'primary')
        import qt_content_calendar
        planning = row(side)
        self.button(planning,'Batch index…',lambda:qt_batch.show(self))
        self.button(planning,'Content calendar…',lambda:qt_content_calendar.show(self))
        self.button(side,'Review storage savings',lambda:self.page(9))
        self.button(side,'Check quarantine',lambda:self.page(8))
        self.updates = self.button(side,'',self.toggle_updates)
        self.update_caption()
        side.addStretch()
        label(side,'LAST RECEIPT','eyebrow')
        label(side,history[0]['batch'] if history else 'No recorded file operations')
        self.button(side,'Operation history',lambda:self.page(6))
        self.body.setStretch(1,1)
        batch = media_batch.read(self.directory)
        if batch and not self.worker and batch['state']!='complete':
            bar = row(self.body)
            caption = 'Reconnect the original drive' if batch['uid'] not in drives else batch['note'][:85]
            label(bar,'Video batch · '+caption+' · '+media_batch.summary(batch))
            self.button(bar,'View batch',lambda:qt_batch.show(self))
        job = scan_jobs.read(self.directory)
        if job is not None and not self.worker:
            bar = row(self.body)
            if job:
                description = (f"Inventory · {len(job['completed'])} drives saved" if job['kind']=='index'
                               else f"Duplicates · {job['args'][0]} · {job['args'][1]>>20} MiB" +
                               (' · Rehash from start' if job['args'][2] else ' · Reuse fingerprints'))
                label(bar,description+'\n'+job['progress'][:100])
                self.button(bar,'Resume scan',lambda:self.scan_job(job['kind'],resume=job),'primary')
            else: label(bar,'Unreadable scan checkpoint')
            def discard():
                if self.confirm('Discard saved scan?','Remove pending scan progress? Completed reports and your files stay in place.'):
                    scan_jobs.discard(self.directory,job)
                    self.page(0)
                    self.status.setText('Saved scan discarded')
            self.button(bar,'Discard scan',discard)

    def update_caption(self):
        self.updates.setText('Automatic updates   /   '+('On' if launcher.marker().exists() else 'Off'))

    def toggle_updates(self):
        enable = not launcher.marker().exists()
        if enable and not self.confirm('Enable automatic updates?',
                'At startup Git will contact GitHub and fast-forward a clean main branch. '
                'New code runs automatically. Close other copies and tests before launching.'):
            return
        launcher.set_updates(enable)
        self.update_caption()

    def organize(self):
        online = volumes.online()
        moves = weekly.moves(self.directory)
        modes = pipelines.load(self.directory)
        count = sum(u in online for u,_ in self.sources)
        bar = row(self.body)
        label(bar,f'01   /   SOURCE FOLDERS      {count} online   ·   {len(self.sources)-count} offline','eyebrow').setWordWrap(False)
        bar.addStretch()
        self.button(bar,'Ingest center',lambda:qt_ingest.show(self),'primary')
        self.button(bar,'Camera import…',lambda:qt_camera.open_center(self))
        self.button(bar,'Add folder',self.add,'' if self.sources else 'primary')
        if self.staged: self.button(bar,'Continue preview',self.preview,'primary')
        if self.sources:
            self.button(bar,'Build weekly plan',self.week,'' if self.staged else 'primary').setEnabled(bool(count))
        label(self.body,'Choose a folder below to adjust its settings. Building a plan leaves your originals in place until you approve it.' if count else
              'Reconnect a saved drive or add another folder.' if self.sources else
              'Start with Downloads or a camera folder. You can review every destination before copying.','guide')
        view = self.source_table = table(self.body,['Source folder','Drive','Pipeline','Action'],
                                        'Add a folder to start your weekly routine.')
        fill(view,[(str(online[u]/rel) if u in online else rel,'Online' if u in online else 'Offline',
            modes.get((u,Path(rel)),pipelines.WEEKLY),'Move' if (u,Path(rel)) in moves else 'Copy')
            for u,rel in self.sources])
        bar = row(self.body)
        buttons = [self.button(bar,'Set pipeline',lambda:self.configure(True)),
                   self.button(bar,'Copy or move',lambda:self.configure(False)),
                   self.button(bar,'Choose subfolders',self.scope),
                   self.button(bar,'My folders',self.mappings)]
        bar.addStretch()
        buttons.append(self.button(bar,'Remove source',self.remove))
        buttons[-1].setToolTip('Remove from this list only. Files stay on disk.')
        def availability():
            i = view.currentRow()
            active = bool(view.selectionModel().selectedRows())
            for button in buttons: button.setEnabled(active)
            buttons[2].setEnabled(active and self.sources[i][0] in online)
        view.itemSelectionChanged.connect(availability)
        availability()
        bar = row(self.body)
        label(bar,'MANUAL TOOLS','eyebrow')
        full = QCheckBox('Include filed copies')
        bar.addWidget(full)
        self.button(bar,'Manual preview',lambda:self.week(False,full.isChecked())).setEnabled(bool(count))
        bar.addStretch()
        def setup():
            if not all(r.parent.is_dir() for r in fs.ROOTS): raise ValueError('Connect both C: and D: first.')
            if self.confirm('Create Library folders?',', '.join(map(str,fs.ROOTS))):
                self.job('Creating folders',lambda p,c:fs.setup(fs.ROOTS),self.completed)
        self.button(bar,'Create library folders',setup)

    def save(self):
        weekly.save(self.directory,self.sources)
        if not self.monitor and (self.directory/live_sources.inbox.CACHE).exists():
            live_sources.inbox.prune(self.directory,self.sources)
        self.restart_live()
        self.staged = None
        self.page(1)

    def add(self):
        name = QFileDialog.getExistingDirectory(self,'Choose a source')
        if not name: return
        p = Path(name)
        if p==Path(p.anchor): raise ValueError('Choose a folder inside a drive.')
        fs.ensure(p)
        key = volumes.key(p)
        if key not in self.sources:
            self.sources.append(key)
            self.save()

    def remove(self):
        choice = selected(self.source_table,self.sources)
        if not self.confirm('Remove source from weekly scans?',choice[1]+'\nFiles stay on disk. This clears any open preview.'): return
        self.sources.remove(choice)
        self.save()

    def configure(self,pipeline):
        key = selected(self.source_table,self.sources)
        values = pipelines.MODES if pipeline else ['Copy','Move']
        choice,ok = QInputDialog.getItem(self,'Weekly settings','Pipeline' if pipeline else
            'Move removes originals after verification. Keep an independent backup.',values,0,False)
        if ok:
            (pipelines.save if pipeline else weekly.set_action)(self.directory,[key],choice)
            self.restart_live()
            self.staged = None
            self.page(1)

    def week(self,automatic=True,full=False,changes=None):
        if not self.sources:
            self.page(1)
            self.status.setText('Add a source folder first.')
            return
        if self.staged and not self.confirm('Replace current preview?','A new preview replaces your checks and staged names.'): return
        def ready(result):
            self.staged = result
            self.preview()
        sources = list(self.sources)
        def prepare(p,c):
            result = fs.build_preview(sources,p,c,automatic,full)
            return live_sources.review(result,changes) if changes is not None else result
        self.job('Preparing preview',prepare,ready,True)

    def preview(self,session=None):
        for i,tab in enumerate(self.tabs): tab.setChecked(i==1)
        self.content.hide()
        self.host.removeWidget(self.content)
        self.content.deleteLater()
        self.content = QWidget()
        self.host.addWidget(self.content)
        layout = QVBoxLayout(self.content)
        rows,settings,note = self.staged
        self.title.setText('Weekly preview' if settings is not None else 'Manual preview')
        bar = row(layout)
        self.button(bar,'← Sources',lambda:self.page(1))
        count = label(bar,'','eyebrow')
        count.setWordWrap(False)
        bar.addStretch()
        if session:
            self.button(bar,'All files',self.preview)
        media_button = self.button(bar,'Media browser',lambda:open_media())
        self.button(bar,'Import sessions',lambda:self.recognize(rows))
        self.button(bar,'Scan summary',lambda:self.report('Original scan results',note))
        if session: label(layout,f'{session.suggested}    /    {session.clock}    /    Session filter only','eyebrow')
        view = table(layout,['File','Destination folder','Action','Status','Size'],
                     'No files to organize. Check your sources or open Scan summary.')
        view.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        detail = label(layout,'Select a file to see its full path and the reason for its destination.','guide')
        detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        page = []
        def update(total,offset):
            if total is None:
                count.setText('Filtering…')
                for btn in actions: btn.setEnabled(False)
                return
            checked = moves = size = 0
            for r in rows:
                if r.checked:
                    checked += 1
                    size += r.sig[2]
                    moves += r.operation=='Move'
            hidden = checked-sum(r.checked for r in page)
            shown = f'{offset+1:,}–{offset+len(page):,}' if page else '0'
            count.setText(f'{shown} of {total:,}    /    {checked:,} checked    /    {size_text(size)}')
            summary = f'Move   {moves:,}     /     Copy   {checked-moves:,}' if settings is not None else 'Choose Copy or Move for all checked files.'
            if hidden: summary += f'   /   Checked but hidden by filters or paging   {hidden:,}'
            notice.setText(summary if checked else 'Check ready files to continue.')
            for btn in actions: btn.setEnabled(bool(checked))
        def toggle(cell):
            if cell.column()==0:
                page[cell.row()].checked = cell.checkState()==Qt.Checked
                checked_changed()
        def show():
            if not view.selectionModel().selectedRows():
                detail.setText('Select a file to see its paths and filing reason.')
                return
            r = page[view.currentRow()]
            capture = ''
            if r.media:
                name,evidence = import_sessions.device(r)
                capture = '   /   '+' · '.join(filter(None,(name,evidence,r.media.date,r.media.source,r.media.status,r.media.alternative)))
            detail.setText(f'{r.src}\n→ {r.dst if r.folder else "No destination"}   /   {r.reason}{capture}')
        def draw():
            view.blockSignals(True)
            try:
                fill(view,[(r.src.name,r.dst.parent if r.folder else '—',r.operation or 'Manual',r.status,size_text(r.sig[2])) for r in page])
                for i,r in enumerate(page):
                    if r.status=='Ready': view.item(i,0).setCheckState(Qt.Checked if r.checked else Qt.Unchecked)
            finally: view.blockSignals(False)
            show()
        checked_changed,refresh,open_media = self.preview_tools(layout,view,rows,page,draw,update,session,media_button)
        notice = label(layout,'','guide')
        bar = row(layout)
        actions = [self.button(bar,'Copy and verify',lambda:self.manual(False),'primary' if settings is None else ''),
                   self.button(bar,'Move checked',lambda:self.manual(True))]
        if settings is not None:
            label(bar,'Overrides weekly actions').setWordWrap(False)
            bar.addStretch()
            actions.append(self.button(bar,'Review checked files  →',self.approve,'primary'))
        view.itemChanged.connect(toggle)
        view.itemSelectionChanged.connect(show)
        refresh()

    def manual(self,move):
        rows,settings,_ = self.staged
        batch = [r for r in rows if r.checked]
        sources = {r.src for r in batch}
        if not batch or any(r.status!='Ready' or (r.partner and (move or r.partner not in sources)) for r in batch):
            raise ValueError('Check ready files. Live Photos require both files and Copy.')
        action = 'MOVE' if move else 'COPY'
        batch.sort(key=lambda r:(fs.timeline.group(r),r.naming.number) if r.naming else (('~',''),0))
        note = 'This overrides weekly actions across all pages and filters. Close editors. '
        note += 'Moves remove originals and can break links. Confirm an independent backup.' if move else 'Copies keep originals.'
        if not self.review_text(f'{action} {len(batch)} checked files?',note+'\n\n'+'\n'.join(f'{r.src} → {r.dst}' for r in batch),action+' checked files'): return
        self.staged = None
        self.page(1)
        self.job('Organizing',lambda p,c:fs.execute_batch(batch,sources if move else set(),settings,action,p),lambda text:self.filed(text,batch))

    def approve(self):
        rows,settings,note = self.staged
        batch = [r for r in rows if r.checked]
        if not batch: raise ValueError('Check at least one ready file.')
        question = weekly.approval(batch,'')+'Copies keep originals. Moves remove originals and can break links. Confirm you have a backup and close open files.'
        question += '\n\nAll checked files across pages and filters\n'+'\n'.join(f'{r.operation.upper()}   {r.src} → {r.dst}' for r in batch)
        if not self.review_text('Review weekly plan',question,f'Run {len(batch):,} checked actions'): return
        self.staged = None
        self.page(1)
        self.job('Organizing',lambda p,c:commit_week(batch,settings,p),lambda text:self.filed(text,batch))

    def filed(self,text,batch):
        self.completed(text)
        if self.monitor:
            done = {(r.volume,r.src):r.sig for r in batch if r.result in ('Verified copy','Moved','Same bytes - skipped')}
            if done:
                self.monitor.dismiss(done)
                self.live_update()

    def completed(self,text):
        self.staged = None
        self.page(6)
        self.status.setText(str(text))

    def storage(self):
        import qt_development, qt_project_registry, qt_migration_import, qt_migration_validation, qt_migration_history
        bar = row(self.body)
        self.button(bar,'Scan all drives',lambda:self.scan_job('index'),'primary')
        self.button(bar,'Code projects',lambda:qt_development.launch(self))
        self.button(bar,'Project registry',lambda:qt_project_registry.open_registry(self))
        self.button(bar,"Import ZIP",lambda:qt_migration_import.launch(self))
        choice = combo(bar,[])
        drives = index.drives(self.directory)
        online = volumes.online()
        for d in drives:
            choice.addItem(str(online.get(d['uid'],d['mount']))+('  ·  Online' if d['uid'] in online else '  ·  Offline'))
        requested = getattr(self,'requested_drive',None)
        self.requested_drive = None
        if requested:
            found = next((i for i,d in enumerate(drives) if d['uid']==requested),-1)
            choice.setCurrentIndex(found)
            if found<0: self.status.setText('This drive needs a saved index. Choose Scan all drives.')
        path = Path('.')
        offset = 0
        entries = []
        def load():
            if choice.currentIndex()<0: return
            drive = drives[choice.currentIndex()]
            result = index.page(self.directory,drive['uid'],path,offset)
            entries[:] = result[:index.PAGE]
            back.setEnabled(bool(offset))
            more.setEnabled(len(result)>index.PAGE)
            address.setText(f"{Path(drive['mount'])/path}    /    Page {1+offset//index.PAGE}    /    Saved {datetime.fromtimestamp(drive['measured']):%Y-%m-%d %H:%M}")
            inventory.setText(f"{drive['files']:,} files    /    {drive['folders']:,} folders    /    {drive['reused']:,} unchanged entries    /    {drive['issues']:,} notes")
            graph.populate([(r['name'],r['size']) for r in entries])
            held = manual_bin.in_bin(self.directory,drive['uid'],path,entries)
            fill(view,[(r['name'],size_text(r['size']),'In bin' if r['name'] in held else r['kind']) for r in entries])
            detail.setText('Click a sphere or double-click a folder. The center goes up one level.')
        def browse(i):
            nonlocal path,offset
            if i<0: path = path.parent
            elif i>=len(entries): return
            elif entries[i]['kind']=='Directory': path = path/entries[i]['name']
            else:
                view.selectRow(i)
                return
            offset = 0
            load()
        def shift(n):
            nonlocal offset
            offset = max(0,offset+n)
            load()
        def reset():
            nonlocal path
            path = Path('.')
            browse(-1)
        def show():
            i = view.currentRow()
            if 0<=i<len(entries):
                r = entries[i]
                graph.selected = i
                graph.update()
                detail.setText(f"{r['name']}   /   {size_text(r['size'])}   {r['issue']}")
        self.button(bar,'Parent',lambda:browse(-1))
        back = self.button(bar,'Previous',lambda:shift(-index.PAGE))
        more = self.button(bar,'Next',lambda:shift(index.PAGE))
        bar.addStretch()
        tools = row(self.body)
        self.button(tools,'Time Machine and sources',lambda:self.job('Reading sources',lambda p,c:storage.collect(self.directory,self.sources,fs,p,c),self.snapshot,True))
        self.button(tools,'Deep analysis',lambda:self.job('Reviewing index',lambda p,c:deep_storage.analyze(self.directory,c,p),self.deep,True))
        def current():
            if choice.currentIndex()<0: raise ValueError('Select an indexed drive.')
            return drives[choice.currentIndex()]['uid']
        def notes():
            uid = current()
            offset = 0
            while True:
                rows = index.page(self.directory,uid,path,offset,True)
                lines = [str(Path(r['parent'])/r['name'])+'   '+r['issue'] for r in rows[:index.PAGE]]
                if len(rows)<=index.PAGE: return self.report('Scan notes','\n'.join(lines) or 'No notes.')
                if not self.review_text('Scan notes','\n'.join(lines),'Next page'): return
                offset += index.PAGE
        self.button(tools,'Scan notes',notes)
        self.button(tools,'Move files to bin',lambda:self.bin_files(current(),path,chosen(view,entries)))
        def transfer():
            uid = current()
            folder = volumes.resolve(uid,path,volumes.online())
            self.transfer_source = transfer_plan.endpoint(folder,fs,uid)
            self.page(5)
        self.button(tools,'Plan current folder',transfer)
        self.button(tools,'Validate copy',lambda:qt_migration_validation.launch(self))
        self.button(tools,'Migrations',lambda:qt_migration_history.launch(self))
        import qt_project_recovery_center
        address_row = row(self.body)
        address = label(address_row,'No saved index. Scan all drives for a read-only inventory.')
        address_row.addStretch()
        import qt_development_hub
        self.button(address_row,'Development hub',lambda:qt_development_hub.launch(self))
        self.button(address_row,'Recovery center',lambda:qt_project_recovery_center.launch(self))
        inventory = label(self.body,'','eyebrow')
        split = QSplitter()
        graph = qt_space.explorer()
        split.addWidget(graph)
        right = QWidget()
        view = table(QVBoxLayout(right),['Name','Size','Type'])
        view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        split.addWidget(right)
        split.setSizes([580,405])
        self.body.addWidget(split,1)
        detail = label(self.body,'The map uses saved metadata. Scanning never selects files to move.')
        graph.chosen.connect(lambda i:self.safe(lambda:browse(i)))
        view.cellDoubleClicked.connect(lambda i,j:self.safe(lambda:browse(i)))
        view.itemSelectionChanged.connect(show)
        choice.currentIndexChanged.connect(lambda _:self.safe(reset))
        load()

    def duplicates(self):
        bar = row(self.body)
        mode = combo(bar,['Both','File','Directory'])
        size = combo(bar,['0 MiB','1 MiB','10 MiB','100 MiB','1024 MiB'])
        fresh = QCheckBox('Rehash')
        bar.addWidget(fresh)
        def scan():
            args = mode.currentText(),int(size.currentText().split()[0])<<20,fresh.isChecked()
            self.scan_job('compare',args)
        self.button(bar,'Compare indexed',scan,'primary')
        def share():
            if not matches.summary(self.directory): raise ValueError('Run a comparison first.')
            self.export(matches.share(self.directory),duplicate=True)
        self.button(bar,'Export',share)
        self.button(bar,'Review cleanup',lambda:self.page(9))
        bar = row(self.body)
        def sources():
            include = self.confirm('Include filed copies?','Yes includes recorded destinations. No compares sources only.')
            self.job('Comparing sources',lambda p,c:fs.duplicate_scan(self.sources,self.directory,include,p,c),self.source_matches,True)
        self.button(bar,'Compare sources',sources)
        threshold = combo(bar,[str(n)+' MiB' for n in duplicate_cleanup.MINIMUMS])
        def prepare():
            minimum = int(threshold.currentText().split()[0])<<20
            self.job('Checking protections',lambda p,c:duplicate_cleanup.prepare(self.directory,fs,p,c,minimum),self.duplicate_plan,True)
        self.button(bar,'Plan quarantine',prepare)
        kind = combo(bar,['File','Directory'])
        note = label(self.body,'Use Storage to index drives first. Comparisons may take hours. No files are removed.')
        view = table(self.body,['Group','Copies','Drives','Extra','Protection'],'No matching groups. Compare indexed files or change the match type.')
        paths = QPlainTextEdit()
        paths.setReadOnly(True)
        paths.setMaximumHeight(135)
        self.body.addWidget(paths)
        groups = []
        offset = 0
        def load(n):
            nonlocal offset
            summary = matches.summary(self.directory)
            if not summary: return
            offset = max(0,n)
            data = matches.groups(self.directory,kind.currentText(),offset,51)
            groups[:] = data[:50]
            prev.setEnabled(offset>0)
            nxt.setEnabled(len(data)>50)
            note.setText(f"{summary['mode']} · {summary['groups'].get(kind.currentText(),0):,} groups · Page {1+offset//50} · {summary['counts'].get('hashed',0):,} hashed · {sum(summary['skipped'].values()):,} skipped. Saved file excess {size_text(summary['extra'])} includes protected copies. Folder sizes overlap.")
            paths.clear()
            fill(view,[(r['id'],r['copies'],r['drives'],size_text(r['extra']),r['guard'] or 'Review') for r in groups])
        def more_paths():
            group = selected(view,groups)
            for i in range(0,group['copies'],100):
                text = '\n'.join(matches.paths(self.directory,group,i))
                if i+100>=group['copies']: return self.report('Saved paths',text)
                if not self.review_text('Saved paths',text,'Next paths'): return
        self.button(bar,'Paths',more_paths)
        def show():
            if 0<=view.currentRow()<len(groups):
                paths.setPlainText('\n'.join(matches.paths(self.directory,groups[view.currentRow()])))
        prev = self.button(bar,'Previous',lambda:load(offset-50))
        nxt = self.button(bar,'Next',lambda:load(offset+50))
        summary = matches.summary(self.directory)
        if summary and (summary['mode'] in ('Selected folder','Directory') or summary['groups'].get('Directory')): kind.setCurrentIndex(1)
        kind.currentIndexChanged.connect(lambda _:self.safe(lambda:load(0)))
        view.itemSelectionChanged.connect(lambda:self.safe(show))
        load(0)

    def archives(self):
        bar = row(self.body)
        query = QLineEdit()
        query.setPlaceholderText('Search saved names, paths and batches')
        bar.addWidget(query,1)
        state = combo(bar,['All','Online','Offline','Missing','History'])
        options,actions = self.archive_filters()
        saved = []
        def find(n=0):
            filters = options()
            term,scope = query.text(),state.currentText()
            def search(p,c):
                drives,mounts,_ = archive_index.inventory(self.directory)
                total,items = archive_index.search(self.directory,mounts,query=term,status=scope,page=n,**filters)
                return [(str(mounts.get(r['uid'],Path(drives[r['uid']]['mount']) if r['uid'] in drives else Path('Offline'))/r['rel']),size_text(r['bytes']),
                         r['origin'],r['uid'][-8:],'Missing' if r['missing'] else 'Online' if r['uid'] in mounts else 'Offline') for r in items],total,items
            def show(result):
                rows,total,saved[:] = result
                fill(view,rows)
                note.setText(f'{total:,} matches   /   Page {n+1}')
                prev.setEnabled(n>0)
                nxt.setEnabled((n+1)*100<total)
                self.archive_page = n
            self.job('Searching',search,show)
        def add():
            name = QFileDialog.getExistingDirectory(self,'Index archive folder')
            if name: self.job('Indexing archive',lambda p,c:archive_index.index_folder(self.directory,Path(name),fs,p,c),lambda _:find(),True)
        self.button(bar,'Search',find,'primary')
        self.button(bar,'Index folder',add)
        self.button(bar,'Media catalog',lambda:self.page(4,catalog=True))
        self.button(bar,'Asset library',lambda:self.page(4,assets=True),'primary')
        self.archive_page = 0
        prev = self.button(bar,'Previous',lambda:find(self.archive_page-1))
        nxt = self.button(bar,'Next',lambda:find(self.archive_page+1))
        prev.setEnabled(False)
        nxt.setEnabled(False)
        note = label(self.body,'Search your local archive records, including disconnected drives.')
        view = table(self.body,['Saved location','Size','Source','Volume','Status'],'Search the archive or index a folder to begin.')
        def path(): return archive_index.locate(selected(view,saved),fs)
        self.button(actions,'Show folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(path().parent))))
        def copy_path():
            selected(view,saved)
            QApplication.clipboard().setText(view.item(view.currentRow(),0).text())
        self.button(actions,'Copy path',copy_path)
        search_shortcut(query)
        query.returnPressed.connect(lambda:self.safe(find))

    def transfers(self):
        label(self.body,'Choose a complete source folder and a parent on another drive. Linked projects remain copy-only.')
        sources = []
        if getattr(self,'transfer_source',None):
            sources.append(self.transfer_source)
            self.transfer_source = None
        view = table(self.body,['Source folder','Volume'],'Add a source folder, then choose a destination on another drive.')
        def draw(): fill(view,[(x.path,x.uid[-8:]) for x in sources])
        draw()
        bar = row(self.body)
        def add():
            name = QFileDialog.getExistingDirectory(self,'Choose source folder')
            if name:
                sources.append(transfer_plan.endpoint(Path(name),fs))
                draw()
        def remove():
            sources.remove(selected(view,sources))
            draw()
        self.button(bar,'Add folder',add)
        self.button(bar,'Remove',remove)
        copy_only = getattr(self,'archive_copy_only',False)
        self.archive_copy_only = False
        action = combo(bar,['Copy'] if copy_only else ['Copy','Move'])
        if copy_only: label(self.body,'Archive review · Copy only. Retain all existing paths.')
        def plan():
            if not sources: raise ValueError('Add a folder first.')
            name = QFileDialog.getExistingDirectory(self,'Choose destination parent')
            if not name: return
            dest = transfer_plan.endpoint(Path(name),fs)
            move = action.currentIndex()==1
            def ready(route):
                if not route.allowed: raise ValueError('Insufficient destination space including reserve.')
                if move and route.copy_only: raise ValueError('This project requires Copy.')
                if route.nodes and not self.dependencies(route.nodes,'Review before transfer',True): return
                left,right = route.remaining(move)
                message = (f'{size_text(route.size)}   /   Estimated free after transfer   {size_text(left)} source · {size_text(right)} destination\n'
                           'External links are not rewritten. Close editing apps.\n'
                           +('Move removes originals. Verify your independent backup first.' if move else 'Original files stay in place.'))
                message += '\n\n'+'\n'.join(f'{x.source} → {x.target}' for x in route.items)
                if self.review_text('Approve transfer?',message,action.currentText()+' listed folders'):
                    self.staged = None
                    self.job('Transferring',lambda p,c:transfer_plan.execute(route,move,self.directory,fs,p),self.completed,transfer=True)
            self.job('Inspecting folders',lambda p,c:transfer_plan.inspect(sources,dest,fs,self.directory),ready)
        self.button(bar,'Choose destination and inspect',plan,'primary')
        bar = row(self.body)
        def editors():
            import qt_editors
            qt_editors.open_review(self)
        self.button(bar,'Editor handoff',editors)
        self.button(bar,'Dependency map',lambda:self.project(False))
        self.button(bar,'Copy project',lambda:self.project(True))
        self.button(bar,'Receipts and recovery',lambda:self.page(6))

    def recovery(self):
        pending = transfer_recovery.pending(self.directory)
        history = receipts.history(self.directory)
        label(self.body,f'{len(pending)} interrupted transfers   /   Select a batch to inspect the receipt before restoring.')
        view = table(self.body,['Batch','Undoable','Restored','Uncertain'],'Completed operations and interrupted transfers appear here.')
        fill(view,[(r['batch'],r['ready'],r['restored'],r['uncertain']) for r in history])
        bar = row(self.body)
        def batch(): return selected(view,history)['batch']
        def inspect():
            with closing(receipts.connect(self.directory)) as db:
                lines = [f"{r['state']}   {r['kind']}\n{r['source']}\n→ {r['target']}\n{r['detail'] or ''}" for r in
                         db.execute('SELECT * FROM entries WHERE batch=? ORDER BY id LIMIT 500',(batch(),))]
            self.report('Receipt · first 500 entries','\n\n'.join(lines))
        def undo():
            key = batch()
            if self.confirm('Undo batch?',key+'\nUndo every eligible entry, including entries outside the preview? Close affected applications.'):
                self.job('Restoring',lambda p,c:receipts.undo(self.directory,key,fs.restore_entry),
                         lambda counts:self.completed(f'{counts[0]} restored · {counts[1]} skipped'))
        def resume():
            key = batch()
            item = next((r for r in pending if r['batch']==key),None)
            if not item: raise ValueError('Choose an interrupted transfer.')
            move = item['kind']=='drive_move'
            if self.confirm('Resume transfer?',f"{item['source']} → {item['target']}\n"+('Move can remove originals.' if move else 'Keep originals.')):
                self.job('Resuming',lambda p,c:transfer_recovery.resume(self.directory,key,fs,p,confirm_move=move),self.completed,transfer=True)
        self.button(bar,'View receipt',inspect,'primary')
        self.button(bar,'Resume selected',resume)
        self.button(bar,'Undo batch',undo)
        if pending: label(self.body,'Interrupted   /   '+', '.join(r['batch'] for r in pending[:4]))

    def report(self,title,text):
        box = QDialog(self)
        box.finished.connect(box.deleteLater)
        box.resize(790,520)
        box.setWindowTitle(title)
        layout = QVBoxLayout(box)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(text)
        layout.addWidget(view)
        self.button(layout,'Close',box.accept)
        box.exec()

    def media_cache(self):
        import qt_cache
        qt_cache.show(self)

    def cleanup(self):
        bar = row(self.body)
        self.button(bar,'Media cache',self.media_cache)
        self.button(bar,'Run purge check',lambda:self.job('Testing disposable files',lambda p,c:purge_audit.run(self.directory),
                    lambda result:self.report(result.message,result.report or result.message)))
        self.button(bar,'Audit report',lambda:self.report('Windows purge check',purge_audit.latest(self.directory).report or 'Run the check first.'))
        self.button(bar,'Recovery',lambda:self.page(6))
        self.button(bar,'Installed apps',lambda:self.job('Reviewing installed apps',lambda p,c:app_cleanup.scan(),self.apps))
        bar = row(self.body)
        note = label(self.body,'Review quarantine receipts. Restoring checks file identity and contents.')
        batches = combo(self.body,[])
        view = table(self.body,['Original path','Status','Size','Protection'],'No quarantined files in this batch. Scans alone never remove files.')
        selection_note = label(self.body,'Select a row to see the original and retained paths.','guide')
        selection_note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        mode = combo(bar,['All','In bin','Review','Restored','Skipped','Purged'])
        search = field(bar,'Search paths')
        search_shortcut(search)
        def filter_items():
            view.clearSelection()
            if not self.bin_report: return
            review = {x.key for x in self.bin_report.review}
            category = mode.currentText()
            for i,x in enumerate(self.bin_report.items):
                match = (category=='All' or category==x.status or (category=='In bin' and x.present)
                         or (category=='Review' and x.key in review))
                view.setRowHidden(i,not match or search.text().casefold() not in ' '.join((x.source,x.status,x.keeper,x.detail,x.caution)).casefold())
            view.filtered = bool(view.rowCount()) and all(view.isRowHidden(i) for i in range(view.rowCount()))
            view.viewport().update()
            availability()
        mode.currentIndexChanged.connect(filter_items)
        search.textChanged.connect(filter_items)
        self.bin_report = None
        def show(report):
            self.bin_report = report
            batches.blockSignals(True)
            batches.clear()
            batches.addItems(report.batches)
            batches.setCurrentText(report.batch)
            batches.blockSignals(False)
            fill(view,[(i.source,i.status,size_text(i.size),i.caution) for i in report.items])
            filter_items()
            purged = sum(x.size for x in report.items if x.status=='Purged')
            space = ' → '.join('Unknown' if n is None else size_text(n) for n in (report.before,report.after))
            note.setText(f'{size_text(purged)} purged (logical) · Drive free at cleanup {space} · {len(report.held)} in bin   /   {size_text(sum(i.size for i in report.held))} held   /   {len(report.review)} need review. Quarantine frees 0 B. {report.comparison}')
        def load(key=None):
            self.job('Checking receipts',lambda p,c:cleanup_activity.load(self.directory,fs,key),show)
        def restore():
            report = self.bin_report
            if not report: return
            items = chosen(view,report.items)
            if len(items)!=1: raise ValueError('Select one file or use Restore batch.')
            item = items[0]
            if item.eligible and self.confirm('Restore selected?',item.source+'\nExisting files will not be overwritten.'):
                self.job('Restoring',lambda p,c:receipts.undo_bin(self.directory,report.batch,fs.restore_entry,item.key),
                         lambda counts:self.completed(f'{counts[0]} restored · {counts[1]} skipped'))
        def inspect():
            if not self.bin_report: return
            i = selected(view,self.bin_report.items)
            self.report('Cleanup entry',f'{i.source}\nBin   {i.target}\nKept   {i.keeper}\n{i.reason}\n{i.detail}')
        batches.activated.connect(lambda _:load(batches.currentText()))
        inspect_button = self.button(bar,'Inspect',inspect)
        restore_button = self.button(bar,'Restore selected',restore,'primary')
        def restore_batch():
            report = self.bin_report
            if report and report.batch and self.confirm('Restore entire batch?',report.batch+'\nIncludes hidden entries. Existing files will not be overwritten.'):
                self.job('Restoring',lambda p,c:receipts.undo_bin(self.directory,report.batch,fs.restore_entry),
                         lambda counts:self.completed(f'{counts[0]} restored · {counts[1]} skipped'))
        batch_button = self.button(bar,'Restore batch',restore_batch)
        def preview_purge():
            report = self.bin_report
            if not report: return
            items = chosen(view,report.items)
            self.job('Verifying keeper and bin contents',
                     lambda p,c:quarantine.preview(self.directory,report.batch,items,fs,p),review_purge)
        def review_purge(plan):
            if not plan.ready:
                return self.report('Purge blocked','\n'.join(f'{path}  /  {why}' for path,why in plan.blocked))
            audit = purge_audit.latest(self.directory)
            warning = '' if audit.status=='Passed' else 'Keep the file until the purge check passes.\n'
            box = QDialog(self)
            box.finished.connect(box.deleteLater)
            box.setWindowTitle('Permanent purge')
            box.resize(680,420)
            layout = QVBoxLayout(box)
            label(layout,'Bypasses the Recycle Bin. Cannot be undone.','metric')
            label(layout,f'{len(plan.ready)} eligible · {size_text(sum(x.signature[2] for x in plan.ready))} logical · {len(plan.blocked)} blocked · {plan.batch}')
            label(layout,audit.message+'\n'+warning)
            text = QPlainTextEdit()
            text.setReadOnly(True)
            text.setPlainText('\n\n'.join(f'Original   {candidate.source}\nBin   {candidate.target}\nKEEP   {candidate.keeper}\nLogical size   {size_text(candidate.signature[2])}' for candidate in plan.ready)+'\n\n'+'\n'.join(f'BLOCKED   {path}   {why}' for path,why in plan.blocked))
            layout.addWidget(text)
            field = QLineEdit()
            field.setPlaceholderText('Type '+plan.phrase+' to confirm')
            layout.addWidget(field)
            buttons = row(layout)
            cancel = self.button(buttons,'Cancel',box.reject)
            cancel.setDefault(True)
            delete = self.button(buttons,'Permanently delete',box.accept)
            delete.setAutoDefault(False)
            delete.setEnabled(False)
            field.textChanged.connect(lambda value:delete.setEnabled(value==plan.phrase))
            if box.exec()!=QDialog.Accepted or field.text()!=plan.phrase: return
            phrase = field.text()
            def finished(message):
                self.report('Purge result',message)
                load(plan.batch)
            self.job('Rechecking selected duplicates',lambda p,c:quarantine.execute(self.directory,plan,phrase,fs,p),finished)
        footer = row(self.body)
        label(footer,'Select up to 100 duplicates past their review date. No automatic deletion.')
        purge_button = self.button(footer,'Preview purge…',preview_purge)
        def availability():
            report = self.bin_report
            indices = [idx.row() for idx in view.selectionModel().selectedRows() if not view.isRowHidden(idx.row())]
            items = [report.items[i] for i in indices if i<len(report.items)] if report else []
            inspect_button.setEnabled(len(items)==1)
            restore_button.setEnabled(len(items)==1 and items[0].eligible)
            batch_button.setEnabled(bool(report and any(x.eligible for x in report.items)))
            purge_button.setEnabled(0<len(items)<=100)
            if len(items)==1:
                item = items[0]
                selection_note.setText(f'Original   {item.source}\nKept   {item.keeper or "No keeper recorded"}   /   {item.reason}')
            elif items:
                selection_note.setText(f'{len(items):,} selected · {size_text(sum(x.size for x in items))} logical. Preview checks eligibility before deletion.')
            else: selection_note.setText('Select a row to see the original and retained paths.')
        view.itemSelectionChanged.connect(availability)
        availability()
        if not self.worker and receipts.history(self.directory): load(getattr(self,'pending_batch',None))
        self.pending_batch = None

    def reclaim(self):
        bar = row(self.body)
        note = label(self.body,'Rank saved scans by risk. Quarantine and protected sizes stay separate from estimated savings.')
        view = table(self.body,['File or batch','Category','Priority','Size'],'Analyze saved scans to review potential savings.')
        details = label(self.body,'Select a result to inspect its evidence.')
        rows = []
        result = None
        risk = combo(bar,['All',*reclamation.ORDER])
        search = field(bar,'Search')
        largest = QCheckBox('Largest first')
        bar.addWidget(largest)
        def redraw():
            if result is None: return
            rows[:] = result.ranked(risk.currentText(),search.text(),largest.isChecked())
            details.clear()
            fill(view,[(r.name,r.category,r.risk,size_text(r.size)) for r in rows])
        for signal in (risk.currentIndexChanged,search.textChanged,largest.toggled): signal.connect(redraw)
        def ready(out):
            nonlocal result
            result = out
            redraw()
            note.setText('Potential   '+(size_text(out.potential) if out.potential is not None else 'unknown')+'   /   '+'  '.join(out.notes))
        def review():
            item = selected(view,rows)
            if item.action=='Review batch':
                self.pending_batch = item.payload
                self.page(8)
            elif item.action=='Review group':
                self.duplicate_plan(duplicate_cleanup.Plan((item.payload,),(),0,0))
            elif item.action=='Open Whole PC': self.page(2)
            elif item.action=='Inspect matches': self.page(3)
            elif item.action=='Deep analysis':
                self.job('Reviewing index',lambda p,c:deep_storage.analyze(self.directory,c,p),lambda out:self.deep(out,item.payload),True)
            else:
                self.report(item.category,item.detail)
        self.button(bar,'Analyze saved scans',lambda:self.job('Reviewing storage',
                    lambda p,c:reclamation.analyze(self.directory,fs,p,c),ready,True),'primary')
        self.button(bar,'Review selected',review)
        view.itemSelectionChanged.connect(lambda:details.setText(rows[view.currentRow()].detail) if 0<=view.currentRow()<len(rows) else None)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = Studio()
    window.launch('--tray' in sys.argv)
    return app.exec()


if __name__=='__main__':
    sys.exit(main())
