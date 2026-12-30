"""Reusable searches above the asset grid."""
from datetime import date

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication,QCheckBox,QComboBox,QDialog,QInputDialog,QVBoxLayout

from qt_tools import combo,field,label,row
import smart_collections as smart


def add_filter(w,query,refresh):
    box = QDialog(w)
    box.setWindowTitle('Berserk Studios   /   Add search filter')
    layout = QVBoxLayout(box)
    label(layout,'Match media by','title')
    choices = {
        'Camera':('camera','Canon EOS R50'),'Event':('event','LA Comic Con'),
        'Video scene':('scene','workshop'),'Visual suggestion':('visual','helmet'),'Manual tag':('tag','Stage'),'Project':('project','Studio Cut'),
        'Folder or filename':('path','Interviews'),'Drive':('drive','Archive'),
        'Extension':('ext','mov'),'Capture date contains':('date','2026-10'),
        'Captured on or after':('from','2026-10-01'),'Captured on or before':('to','2026-10-31'),
        'Last N capture days':('last','30'),'Stars':('stars','4+'),'Flag':('flag','Pick or Reject'),
        'SHA-256 contains':('hash','First few characters')
    }
    option = combo(layout,list(choices))
    value = field(layout,'Canon EOS R50')
    def hint():
        value.clear()
        value.setPlaceholderText(choices[option.currentText()][1])
    option.currentIndexChanged.connect(hint)
    exclude = QCheckBox('Exclude assets with a matching location')
    layout.addWidget(exclude)
    footer = row(layout)
    w.button(footer,'Cancel',box.reject)
    def apply():
        text = value.text().strip()
        if not text or '"' in text: raise ValueError('Enter a value without double quotes.')
        prefix = '-' if exclude.isChecked() else ''
        term = prefix+choices[option.currentText()][0]+':"'+text+'"'
        updated = (query.text()+' '+term).strip()
        smart.conditions(updated)
        query.setText(updated)
        box.accept()
    w.button(footer,'Apply filter',apply,'primary').setDefault(True)
    if box.exec()==QDialog.Accepted: refresh()
    box.deleteLater()


def install(w,query,kind,scope,refresh):
    directory = w.directory
    bar = row(w.body)
    label(bar,'SMART COLLECTIONS','eyebrow').setWordWrap(False)
    picker = QComboBox()
    picker.setMinimumContentsLength(14)
    picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    bar.addWidget(picker,1)
    state = label(bar,'')
    w.button(bar,'Add filter…',lambda:add_filter(w,query,refresh))
    w.button(bar,'Save as…',lambda:save(False))
    edit = w.button(bar,'Update…',lambda:save(True))
    delete = w.button(bar,'Remove',lambda:remove())
    w.button(bar,'Clear',lambda:choose(0))
    picker.setObjectName('collections')

    def current(name):
        return smart.Rule(name,query.text().strip(),kind.currentText() if kind.currentIndex() else '',
                          scope.currentText() if scope.currentIndex() else '')

    def dirty():
        rule = picker.currentData()
        custom = bool(rule and rule not in smart.BUILTINS)
        state.setText('Modified' if rule and current(rule.name)!=rule else '')
        edit.setEnabled(custom)
        delete.setEnabled(custom)

    def reload(selected=None):
        saved = smart.load(directory)
        picker.clear()
        picker.addItem('All assets',None)
        for rule in (*smart.BUILTINS,*saved):
            picker.addItem(rule.name,rule)
            if rule==selected: picker.setCurrentIndex(picker.count()-1)
        dirty()

    def choose(index):
        picker.setCurrentIndex(index)
        rule = picker.currentData() or smart.Rule('All assets')
        query.setText(rule.query)
        kind.setCurrentText(rule.kind or smart.KINDS[0])
        scope.setCurrentText(rule.scope or smart.SCOPES[0])
        dirty()
        refresh()

    def save(update):
        old = picker.currentData() if update else None
        name,ok = QInputDialog.getText(w,'Update collection' if old else 'Save smart collection',
            'Save the current search and both filters under this name',text=old.name if old else '')
        if not ok: return
        rule = current(name.strip())
        smart.save(directory,rule,old)
        reload(rule)
        refresh()

    def remove():
        rule = picker.currentData()
        if w.confirm('Remove collection?',f'Remove the saved search “{rule.name}”? All media stays in place.'):
            smart.remove(directory,rule)
            reload()
            choose(0)

    def snapshot():
        return date.today(),tuple((d.uid,d.root) for d in w.devices.latest)

    last = snapshot()
    def watch():
        nonlocal last
        if (w.worker or not picker.isVisible() or QApplication.activeModalWidget()
                or QApplication.activePopupWidget() or query.hasFocus()): return
        now = snapshot()
        if last!=now:
            last = now
            w.safe(refresh)

    picker.activated.connect(lambda i:w.safe(lambda:choose(i)))
    query.textChanged.connect(dirty)
    kind.currentIndexChanged.connect(dirty)
    scope.currentIndexChanged.connect(dirty)
    reload()
    timer = QTimer(picker)
    timer.timeout.connect(watch)
    timer.start(3000)
