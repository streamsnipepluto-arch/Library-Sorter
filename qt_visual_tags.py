"""Opt-in local inference and reversible per-preview corrections."""
from importlib import metadata

from PySide6.QtWidgets import QDialog,QVBoxLayout,QCheckBox
import qt_media
from qt_tools import label,row
import visual_tags as tags


def start(w,complete):
    directory = w.directory
    required = []
    for package,version in tags.PACKAGES.items():
        try:
            if metadata.version(package)==version: continue
        except metadata.PackageNotFoundError: pass
        required.append(package+'=='+version)
    if not w.confirm('Auto-tag cached previews?',
            'Analyze all new photo and video previews in your library, including offline drives? '
            'Video uses one frame. Suggestions stay separate from manual tags. '
            'Completed results are kept if you stop.\n\n'
            'First use downloads a verified CLIP model (156 MB) from Hugging Face. '
            'Missing or damaged model files will be downloaded again. '
            +('Install required packages from PyPI in the app environment? '+', '.join(required)+'. ' if required else '')
            +'No media is uploaded.'): return

    def work(progress,cancel):
        def setup():
            for package in required:
                tags.checkpoint(cancel)
                qt_media.install_optional(progress,'visual tagging',package)
        return tags.analyze(directory,progress,cancel,setup=setup)
    w.job('Auto-tagging previews',work,complete,True)


def edit(w,item,refresh):
    box = QDialog(w)
    box.setWindowTitle('Berserk Studios   /   Review visual tags')
    layout = QVBoxLayout(box)
    label(layout,'Visual suggestions','title')
    label(layout,item['rel'])
    label(layout,'Checked suggestions appear in searches for this file version. Uncheck to hide. '
          'Check again to restore. Manual tags stay unchanged.')
    choices = []
    for name in item['predictions'].split(','):
        option = QCheckBox(name)
        option.setChecked(name not in item['hidden'].split(','))
        layout.addWidget(option)
        choices.append(option)
    footer = row(layout)
    w.button(footer,'Cancel',box.reject)
    w.button(footer,'Save changes',box.accept,'primary')
    if box.exec()==QDialog.Accepted:
        tags.review(w.directory,item,[c.text() for c in choices if not c.isChecked()])
        refresh()
    box.deleteLater()
