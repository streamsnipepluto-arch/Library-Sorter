"""Camera import center for the Qt desktop."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QFileDialog,QHeaderView,QLineEdit,
                               QSpinBox,QTableWidgetItem)

import camera_import as camera
from qt_tools import field,label,row,table
import volumes
import shoot_workflow as flow


def open_center(window):
    window.job('Finding camera cards',lambda p,c:camera.detect(),lambda found:configure(window,found))


def configure(window,found,*,preferred=None,checked=False):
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
        offset.setValue(s.seconds)
        offset.setSuffix(' s')
        view.setCellWidget(i,2,offset)
    def choose():
        folder = QFileDialog.getExistingDirectory(box,'Choose a camera media folder')
        if folder:
            path = Path(folder)
            add(camera.Source(path,volumes.key(path)[0],path.name),True)
    def refresh():
        for s in camera.detect(): add(s,False)
    for s in found: add(s,checked)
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
    choices = row(layout)
    window.button(choices,'Clear optional backup',backup.clear)
    choices.addStretch()
    recipe = preferred
    def choose_workflow():
        nonlocal recipe
        chosen = configure_workflow(window,box,picker,recipe)
        if chosen is False: return
        recipe = chosen
        present()
    def present():
        if recipe:
            if picker.findText(recipe.layout,Qt.MatchExactly)<0:
                raise ValueError('Workflow layout unavailable. Choose another workflow.')
            picker.setCurrentIndex(picker.findText(recipe.layout,Qt.MatchExactly))
        workflow.setText('Workflow · '+recipe.name if recipe else 'Workflow…')
        preview_button.setText('Preview workflow' if recipe else 'Preview import')
    workflow = window.button(choices,'Workflow…',choose_workflow)
    label(layout,'Choose parent folders on separate volumes. Use the same shoot, template, labels and offsets to resume. '
                 'Imports include supported media regardless of ratings. Nothing is removed from the cards.')
    footer = row(layout)
    footer.addStretch()
    window.button(footer,'Cancel',box.reject).setDefault(True)
    request = cache = None
    def preview():
        nonlocal request,cache
        selected = tuple(camera.Source(s.path,s.uid,view.cellWidget(i,1).text(),view.cellWidget(i,2).value())
                         for i,s in enumerate(sources) if view.item(i,0).checkState()==Qt.Checked)
        if not selected or not primary.text() or not camera.shoot.valid_name(name.text()):
            raise ValueError('Check a camera folder, enter a shoot name and choose a primary folder.')
        parents = tuple(Path(e.text()) for e in (primary,backup) if e.text())
        if recipe:
            if recipe.layout!=picker.currentData().name:
                raise ValueError('Template changed. Reopen Workflow to choose a layout.')
            if recipe.backup and not backup.text():
                raise ValueError('This workflow needs a backup folder on a separate volume.')
            if recipe.limit:
                path = QFileDialog.getExistingDirectory(box,'Choose proxy storage outside the shoot')
                if not path: return
                cache = Path(path)
        request = camera.Request(selected,parents,name.text(),picker.currentData())
        box.accept()
    preview_button = window.button(footer,'Preview import',preview,'primary')
    preview_button.setAutoDefault(False)
    present()
    if box.exec()==QDialog.Accepted and request:
        if recipe:
            window.job('Planning workflow',lambda p,c:flow.prepare(window.directory,request,recipe,cache,p,c),
                       lambda plan:review_workflow(window,plan),True)
            return
        window.job('Scanning cameras',lambda p,c:camera.prepare(window.directory,request,p,c),
                   lambda plan:review(window,plan),True)


def review(window,plan):
    if not plan.copies:
        window.report('No new camera files',plan.review())
    elif window.review_text('Review camera import',plan.review(),'Copy and verify import'):
        window.job('Importing cameras',lambda p,c:camera.execute(window.directory,plan,p),window.completed)


def configure_workflow(window,parent,picker,current):
    from PySide6.QtWidgets import QCheckBox,QComboBox,QInputDialog,QVBoxLayout
    dialog = QDialog(parent)
    dialog.setWindowTitle('Berserk Studios   /   Shoot workflows')
    dialog.setFixedWidth(540)
    layout = QVBoxLayout(dialog)
    label(layout,'Shoot workflow','title')
    label(layout,'Save a layout and processing choices. Pick camera folders, shoot name and destinations for each run.')
    presets = QComboBox()
    layout.addWidget(presets)
    templates = QComboBox()
    templates.addItems([picker.itemText(i) for i in range(picker.count())])
    label(layout,'Folder template','eyebrow')
    layout.addWidget(templates)
    required = QCheckBox('Require a verified backup on a separate volume')
    layout.addWidget(required)
    label(layout,'ProRes proxies from primary video copies','eyebrow')
    size = QComboBox()
    for n in (0,960,1280,1920): size.addItem(f'{n} px' if n else 'Skip proxies',n)
    layout.addWidget(size)
    label(layout,'Copies use the camera import receipt. Existing copies are checked again. Proxies stay in Media cache.','guide')
    controls = row(layout)
    def reload(active):
        presets.blockSignals(True)
        presets.clear()
        presets.addItem('Custom settings')
        for item in flow.load(window.directory): presets.addItem(item.name,item)
        presets.setCurrentIndex(max(0,presets.findText(active.name)) if active else 0)
        presets.blockSignals(False)
        select()
        if active: show(active)
    def show(item):
        templates.setCurrentIndex(templates.findText(item.layout,Qt.MatchExactly))
        required.setChecked(item.backup)
        size.setCurrentIndex(size.findData(item.limit))
    def select():
        item = presets.currentData()
        remove.setEnabled(item is not None and item not in flow.PRESETS)
        if item: show(item)
        else:
            templates.setCurrentIndex(picker.currentIndex())
            required.setChecked(False)
            size.setCurrentIndex(0)
    def build(name):
        if templates.currentIndex()<0: raise ValueError('Choose an available template.')
        return flow.Recipe(name,templates.currentText(),required.isChecked(),size.currentData())
    def save():
        name,ok = QInputDialog.getText(dialog,'Save workflow','Workflow name')
        if ok:
            item = build(name.strip())
            flow.change(window.directory,item)
            reload(item)
    def delete():
        item = presets.currentData()
        if window.confirm('Remove workflow?',f'Remove {item.name}? Existing files are unchanged.'):
            flow.change(window.directory,item,remove=True)
            reload(None)
    result = False
    def apply():
        nonlocal result
        original = presets.currentData()
        item = build(original.name if original else 'Custom')
        result = item if original==item else build('Custom')
        dialog.accept()
    def clear():
        nonlocal result
        result = None
        dialog.accept()
    window.button(controls,'Save as…',save)
    remove = window.button(controls,'Remove',delete)
    controls.addStretch()
    window.button(controls,'Import only',clear)
    window.button(controls,'Use workflow',apply,'primary')
    presets.currentIndexChanged.connect(select)
    reload(current)
    dialog.exec()
    dialog.deleteLater()
    return result


def review_workflow(window,plan):
    import qt_media
    if plan.videos and not qt_media.installed():
        raise ValueError('Install media tools in Browse footage before creating proxies.')
    if not window.review_text('Review shoot workflow',plan.review(),'Run workflow'): return
    def completed(summary):
        window.completed('Workflow complete. Review the copies before clearing any cards.')
        window.report('Shoot workflow complete',summary)
    window.job('Shoot workflow',lambda p,c:flow.run(window.directory,plan,p,c),
               completed,True,verification=True)
    window.cancel.setText('Stop workflow')
