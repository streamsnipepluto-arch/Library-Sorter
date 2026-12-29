"""Per-user Qt notification area. The existing Studio owns all scan controls."""
import os
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QApplication

import launcher


class Tray:
    def __init__(self,window):
        self.window = window
        self.hidden = False
        self.quitting = False
        root = launcher.marker().parent
        self.settings = QSettings(str(root/'tray.ini'),QSettings.IniFormat)
        self.request = root/'show-window'
        self.menu = QMenu(window)
        self.icon = QSystemTrayIcon(window.windowIcon(),window)
        self.icon.setContextMenu(self.menu)
        self.icon.setToolTip('Berserk Studios · Library Sorter')
        self.icon.activated.connect(self.activate)
        self.icon.messageClicked.connect(self.restore)
        self.menu.addAction('Open Library Sorter',self.restore)
        self.hide_action = self.menu.addAction('Hide in tray',self.hide)
        self.menu.addSeparator()
        self.status = self.menu.addAction('Ready')
        self.status.setEnabled(False)
        self.pause = self.menu.addAction('Pause scan',lambda: self.control(window.toggle_pause))
        self.stop = self.menu.addAction('Stop and save scan',lambda: self.control(window.request_stop))
        self.schedule = self.menu.addAction('Scan schedule…',self.open_schedule)
        self.menu.addSeparator()
        self.close_option = self.preference('Close to tray','close',False)
        self.messages = self.preference('Scan notifications','notify',True)
        self.startup = self.menu.addAction('Start in tray at Windows sign-in')
        self.startup.setCheckable(True)
        self.startup.triggered.connect(self.change_startup)
        self.menu.addSeparator()
        self.menu.addAction('Quit Library Sorter',self.quit)
        self.menu.aboutToShow.connect(self.refresh)
        self.icon.show()
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1500)

    def preference(self,title,key,default):
        action = self.menu.addAction(title)
        action.setCheckable(True)
        action.setChecked(self.settings.value(key,default,type=bool))
        action.triggered.connect(lambda checked:self.settings.setValue(key,checked))
        return action

    def change_startup(self,enabled):
        try: launcher.set_startup(enabled)
        except (ValueError,OSError) as exc:
            self.startup.setChecked(not enabled)
            self.restore()
            self.window.warn(str(exc))

    def available(self):
        return self.icon.isVisible() and QSystemTrayIcon.isSystemTrayAvailable() and not self.icon.icon().isNull()

    def control(self,action):
        w = self.window
        if w.background and w.worker and not w.worker.stop.stop.is_set(): action()

    def refresh(self):
        w = self.window
        self.hide_action.setEnabled(not self.hidden and self.available() and (not w.worker or w.background))
        state = 'Ready' if w.schedule_page() else 'Scheduling waits for Command center, Storage or Duplicates'
        self.status.setText(w.task_name if w.worker else state)
        active = bool(w.background and w.worker and not w.worker.stop.stop.is_set())
        self.pause.setEnabled(active)
        self.stop.setEnabled(active)
        self.pause.setText('Resume scan' if active and not w.worker.stop.go.is_set() else 'Pause scan')
        self.schedule.setEnabled(not w.worker)
        self.startup.setEnabled(os.name=='nt')
        if os.name=='nt':
            try: self.startup.setChecked(launcher.startup_value()==launcher.startup_command())
            except OSError: self.startup.setEnabled(False)

    def activate(self,reason):
        if reason in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick):
            self.restore()

    def restore(self):
        self.hidden = False
        w = self.window
        if w.isMinimized(): w.showNormal()
        else: w.show()
        w.raise_()
        w.activateWindow()

    def hide(self):
        w = self.window
        if not self.available() or (w.worker and not w.background) or QApplication.activeModalWidget():
            return False
        self.hidden = True
        w.hide()
        return True

    def poll(self):
        if self.hidden and not self.available(): self.restore()
        try:
            if self.request.exists():
                self.request.unlink()
                self.restore()
        except OSError: pass
        w = self.window
        state = 'Ready'
        if w.worker: state = 'Paused' if w.worker.stop.waiting.is_set() else w.task_name
        self.icon.setToolTip('Library Sorter · '+state)

    def open_schedule(self):
        self.restore()
        if not self.window.worker and not QApplication.activeModalWidget(): self.window.safe(self.window.schedule_dialog)

    def notify(self,task,outcome):
        if self.messages.isChecked() and self.available() and QSystemTrayIcon.supportsMessages():
            self.icon.showMessage('Library Sorter',task+' · '+outcome)

    def quit(self):
        self.restore()
        if QApplication.activeModalWidget(): return
        self.quitting = True
        try: self.window.close()
        finally: self.quitting = False

    def shutdown(self):
        self.timer.stop()
        self.icon.hide()
