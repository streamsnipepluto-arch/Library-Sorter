"""Camera import center for the Qt desktop."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QFileDialog,QHeaderView,QLineEdit,
                               QSpinBox,QTableWidgetItem)

import camera_import as camera
from qt_tools import field,label,row,table
import volumes


def open_center(window):
    window.job('Finding camera cards',lambda p,c:camera.detect(),lambda found:configure(window,found))


def configure(window,found):
    box,layout = window.dialog('Berserk Studios   /   Camera & SD card import')
    box.resize(min(980,window.width()-30),min(730,window.height()-40))
    top = row(layout)
    label(top,'Camera import','title')
    top.addStretch()
    label(layout,'Check each mounted DCIM folder to import, or add a folder. Enter a stable camera name and '
                 'add seconds to its recorded clock to align shots. Use negative values for a fast camera.')
    view = table(layout,['Camera folder','Camera name','Clock adjustment'],'No mounted DCIM folders. Add a camera folder or refresh.')
    view.setMinimumHeight(110)
    for i,width in ((1,200),(2,160)):
        view.horizontalHeader().setSectionResizeMode(i,QHeaderView.Fixed)
        view.setColumnWidth(i,width)
    sources = []
    def add(s,selected):
        if any(old.path==s.path for old in sources): return
        i = len(sources)
        sources.append(s)
        view.insertRow(i)
        cell = QTableWidgetItem(str(s.path))
        cell.setToolTip(str(s.path))
        cell.setCheckState(Qt.Checked if selected else Qt.Unchecked)
        view.setItem(i,0,cell)
        view.setCellWidget(i,1,QLineEdit(s.label))
        offset = QSpinBox()
        offset.setRange(-86400,86400)
        offset.setSuffix(' s')
        view.setCellWidget(i,2,offset)
    def choose():
        folder = QFileDialog.getExistingDirectory(box,'Choose a camera media folder')
        if folder:
            path = Path(folder)
            add(camera.Source(path,volumes.key(path)[0],path.name),True)
    def refresh():
        for s in camera.detect(): add(s,False)
    for s in found: add(s,False)
    window.button(top,'Find more cards',refresh)
    window.button(top,'Add camera folder…',choose)
    name = field(layout,'Shoot name, e.g. LA COMIC CON')
    picker = window.template_picker(layout,name)
    def destination(title):
        line = row(layout)
        edit = field(line,title)
        edit.setReadOnly(True)
        def browse():
            result = QFileDialog.getExistingDirectory(box,title)
            if result: edit.setText(result)
        window.button(line,title,browse)
        return edit
    primary = destination('Primary folder…')
    backup = destination('Backup folder…')
    window.button(layout,'Clear optional backup',backup.clear)
    label(layout,'Choose parent folders on separate volumes. Use the same shoot, template, labels and offsets to resume. '
                 'Imports include supported media regardless of ratings. Nothing is removed from the cards.')
    footer = row(layout)
    footer.addStretch()
    window.button(footer,'Cancel',box.reject).setDefault(True)
    request = None
    def preview():
        nonlocal request
        selected = tuple(camera.Source(s.path,s.uid,view.cellWidget(i,1).text(),view.cellWidget(i,2).value())
                         for i,s in enumerate(sources) if view.item(i,0).checkState()==Qt.Checked)
        if not selected or not primary.text() or not camera.shoot.valid_name(name.text()):
            raise ValueError('Check a camera folder, enter a shoot name and choose a primary folder.')
        parents = tuple(Path(e.text()) for e in (primary,backup) if e.text())
        request = camera.Request(selected,parents,name.text(),picker.currentData())
        box.accept()
    window.button(footer,'Preview import',preview,'primary').setAutoDefault(False)
    if box.exec()==QDialog.Accepted and request:
        window.job('Scanning cameras',lambda p,c:camera.prepare(window.directory,request,p,c),
                   lambda plan:review(window,plan),True)


def review(window,plan):
    if not plan.copies:
        window.report('No new camera files',plan.review())
    elif window.review_text('Review camera import',plan.review(),'Copy and verify import'):
        window.job('Importing cameras',lambda p,c:camera.execute(window.directory,plan,p),window.completed)
