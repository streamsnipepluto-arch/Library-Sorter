"""Mounted cameras and drives in the Qt sidebar."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox,QDialog,QLineEdit,QSpinBox

import camera_devices as devices
import camera_import as camera
from duplicates import size_text
import qt_camera
from qt_tools import label,row
import shoot_workflow as flow


def update(window):
    monitor = window.devices
    cards = {d.uid for d in monitor.latest if d.hint}
    window.devices_button.setText(f'Devices · {len(cards)} cards' if cards else 'Devices')
    window.devices_button.setToolTip(monitor.status)
    if cards-window.seen_cards and window.tray:
        window.tray.notify('Camera media detected','Open Devices to review your import.')
    window.seen_cards = cards


def show(window):
    if window.worker: raise ValueError('Finish the current task before reviewing devices.')
    monitor = window.devices
    saved = devices.profiles(window.directory)
    recipes = flow.load(window.directory)
    box,layout = window.dialog('Berserk Studios   /   Devices')
    top = row(layout)
    label(top,'Cameras & drives','title')
    top.addStretch()
    window.button(top,'Refresh devices',monitor.wake.set)
    status = label(layout,monitor.status)
    drives = QComboBox()
    layout.addWidget(drives)
    summary = label(layout,'','guide')
    fields = row(layout)
    label(fields,'Camera')
    name = QLineEdit()
    fields.addWidget(name)
    label(fields,'Clock')
    clock = QSpinBox()
    clock.setRange(-86400,86400)
    clock.setSuffix(' s')
    fields.addWidget(clock)
    label(fields,'Workflow')
    choice = QComboBox()
    choice.addItem('Standard import',None)
    for recipe in recipes: choice.addItem(recipe.name,recipe)
    fields.addWidget(choice)
    info = label(layout,'')
    label(layout,'Suggestions use folder and file names. Counts include companions. New or changed is an estimate from camera receipts. Preview checks the selected destinations before approval.')
    layout.addStretch()
    bar = row(layout)
    request = None

    def values():
        d = drives.currentData()
        source = camera.Source(d.check(),d.uid,name.text().strip(),clock.value())
        if not camera.shoot.valid_name(source.label): raise ValueError('Enter a valid camera name.')
        return source,choice.currentData()

    def save():
        devices.remember(window.directory,drives.currentData(),*values())
        saved.update(devices.profiles(window.directory))
        info.setText('Saved for this card. A different card needs its own settings.')

    def forget():
        d = drives.currentData()
        devices.remember(window.directory,d)
        saved.pop(d.uid,None)
        select()

    def review():
        nonlocal request
        request = values()
        box.accept()

    keep = window.button(bar,'Remember card',save)
    reset = window.button(bar,'Forget settings',forget)
    bar.addStretch()
    window.button(bar,'Close',box.reject).setDefault(True)
    start = window.button(bar,'Review import…',review,'primary')
    start.setAutoDefault(False)

    def select():
        d = drives.currentData()
        active = bool(d and d.hint)
        for control in (name,clock,choice,keep,reset,start): control.setEnabled(active)
        info.clear()
        if not active:
            name.clear()
            clock.setValue(0)
            choice.setCurrentIndex(0)
            summary.setText((d.error or 'No root DCIM folder. Use Organize → Camera import to choose a folder manually.') if d else 'Waiting for a mounted local drive.')
            return
        fresh = 'History unavailable' if d.fresh is None else f'{d.fresh:,} new or changed'
        summary.setText(f'{d.root / "DCIM"} · {d.total:,} files · {size_text(d.size)} · {fresh} · {d.skipped:,} scan notes')
        title,seconds,preset = saved.get(d.uid,(d.hint+' '+d.uid[-8:],0,d.workflow))
        name.setText(title)
        clock.setValue(seconds)
        index = next((i for i,r in enumerate(recipes,1) if r.name==preset),0)
        choice.setCurrentIndex(index)
        info.setText('Saved workflow unavailable. Choose a workflow.' if preset and not index else
                     'Saved card settings' if d.uid in saved else 'Suggested settings · check the camera and workflow')
        start.setEnabled(bool(d.total))

    snapshot = None
    def tick():
        nonlocal snapshot
        status.setText(monitor.status)
        if snapshot==monitor.latest: return
        old = drives.currentData()
        snapshot = monitor.latest
        drives.blockSignals(True)
        drives.clear()
        for d in snapshot:
            title = d.hint or ('Check failed' if d.error else 'Local drive')
            drives.addItem(f'{d.root}    {title}    ·    {d.uid[-8:]}',d)
            if old and old.uid==d.uid: drives.setCurrentIndex(drives.count()-1)
        drives.blockSignals(False)
        if old and old.uid not in {d.uid for d in snapshot}: drives.setCurrentIndex(-1)
        if not old or old!=drives.currentData(): select()

    drives.currentIndexChanged.connect(select)
    timer = QTimer(box)
    timer.timeout.connect(tick)
    timer.start(500)
    tick()
    if box.exec()==QDialog.Accepted and request:
        source,recipe = request
        qt_camera.configure(window,[source],preferred=recipe,checked=True)
