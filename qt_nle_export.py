"""Editor interchange options for the current production group."""
from fractions import Fraction
from pathlib import Path
import re

from PySide6.QtWidgets import (QComboBox,QDialog,QDialogButtonBox,QFileDialog,
                               QFormLayout,QLineEdit,QVBoxLayout)
import nle_export as nle
from qt_tools import label


def show(view):
    view.pause()
    group = view.group.currentIndex()+1
    dialog = QDialog(view)
    dialog.setWindowTitle('Berserk Studios   /   Export timeline')
    dialog.resize(530,330)
    body = QVBoxLayout(dialog)
    label(body,f'Group {group}   /   {len(view.rows)} recordings','title')
    form = QFormLayout()
    body.addLayout(form)
    name = QLineEdit((view.project_name or 'Production')+f' - Group {group}')
    name.setMaxLength(150)
    form.addRow('Sequence name',name)
    target = QComboBox()
    target.addItem('Premiere Pro / DaVinci Resolve · XML','.xml')
    target.addItem('Final Cut Pro · FCPXML','.fcpxml')
    form.addRow('Editor',target)
    speed = QComboBox()
    speed.addItems(list(nle.RATES))
    form.addRow('Timeline fps',speed)
    camera = next((view.descriptions[i] for i,_ in view.rows if 'width' in view.descriptions[i]),{})
    native = Fraction(camera.get('rate') or '30')
    speed.setCurrentText(min(nle.RATES,key=lambda k:abs(nle.RATES[k]-native)))
    w,h = nle.dimensions(camera)
    label(body,f'{w} × {h}   ·   Stacked tracks   ·   Favorites become markers')
    label(body,'Starts round to the nearest timeline frame. The file includes full source paths. '
               'Keep the originals connected and relink them if editing on another computer. '
               'Check sync and mute unwanted microphones after import.','guide')
    if any(view.descriptions[i].get('skipped_audio') for i,_ in view.rows):
        label(body,'Extra audio tracks could not be decoded. Check the editor’s channel mapping against the stereo mix.','guide')
    controls = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
    controls.button(QDialogButtonBox.Save).setText('Choose destination…')
    controls.accepted.connect(dialog.accept)
    controls.rejected.connect(dialog.reject)
    body.addWidget(controls)
    try:
        if not dialog.exec() or not view.decoder: return
        title = name.text().strip()
        if not title or not title.isprintable(): raise ValueError('Enter a printable sequence name.')
        suffix = target.currentData()
        rate = nle.RATES[speed.currentText()]
        filename = re.sub(r'[<>:"/\\|?*]','_',title)+suffix
        path,_ = QFileDialog.getSaveFileName(view,'Export to a new file',filename,
                    f'Timeline (*{suffix})',options=QFileDialog.DontConfirmOverwrite)
        if not path or not view.decoder: return
        path = Path(path)
        if path.suffix.lower()!=suffix: path = Path(str(path)+suffix)
        try: nle.write(path,view.state(),view.descriptions,title,rate)
        except FileExistsError:
            view.status.setText('File already exists. Export again with a new name.')
            return
        view.status.setText(f'Exported group {group} · {speed.currentText()} fps · {path}')
    finally: dialog.deleteLater()
