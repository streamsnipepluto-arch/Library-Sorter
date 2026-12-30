"""Inspect, search and correct timestamped suggestions for one indexed video."""
import base64
from importlib import metadata
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication,QCheckBox,QHeaderView,QLabel,QVBoxLayout)

import berserk_brand as brand
import qt_media
import qt_video
from qt_tools import label,row,table,fill
import scene_tags
import smart_collections
import visual_tags


def requested(query):
    try: return {v for neg,k,v in smart_collections.tokens(query) if not neg and k in ('scene','visual')}
    except ValueError: return set()


def open_clip(w,item,query,refresh):
    if item['scenes'] is not None:
        review(w,item,query,refresh)
        return
    packages = []
    for name,version in {**qt_media.PACKAGES,**visual_tags.PACKAGES}.items():
        try:
            if metadata.version(name)==version: continue
        except metadata.PackageNotFoundError: pass
        packages.append(name+'=='+version)
    if not w.confirm('Scan video scenes?',f"Read the full selected video?\n{item['rel']}\n\n"
        'This may take several minutes. Save up to 48 sampled frames, times and suggestions locally. '
        'Short scenes can be missed. No media is uploaded.\n\n'
        'Missing or damaged CLIP files download from Hugging Face (up to 156 MB). '
        +('Install these packages from PyPI in the app environment? '+', '.join(packages) if packages else '')):
        return
    directory = w.directory
    def work(progress,cancel):
        for package in packages:
            visual_tags.checkpoint(cancel)
            qt_media.install_optional(progress,'scene recognition',package)
        folder = directory/'visual-model'/visual_tags.REV
        visual_tags.prepare(folder,progress,cancel)
        progress('Loading scene recognition…')
        engine = visual_tags.Classifier(folder)
        return scene_tags.scan(directory,item,qt_video.clip,engine,progress,cancel)
    w.job('Scanning video scenes',work,lambda _:review(w,item,query,refresh),True)


def review(w,item,query,refresh,*,frame_index=None):
    directory = w.directory
    revision,data,images = scene_tags.load(directory,item)
    if frame_index is not None and revision!=item['revision']:
        raise ValueError('Scene scan changed. Search again.')
    frames = data['frames']
    box,body = w.dialog('Berserk Studios   /   Scene recognition')
    box.setObjectName('sceneReview')
    heading = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(48,48,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    heading.addWidget(logo)
    label(heading,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    heading.addSpacing(16)
    label(heading,Path(item['rel']).name,'title')
    heading.addStretch()
    label(heading,'SCENE REVIEW','eyebrow').setWordWrap(False)
    label(body,f"{data['count']} estimated scenes   /   {len(frames)} frames checked   /   "
          f"{qt_video.stamp(data['duration'])}   /   Local recognition")
    middle = row(body)
    body.setStretchFactor(middle,1)
    view = table(middle,['Scene','Frame time','Suggestions'],'No frames')
    view.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeToContents)
    view.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeToContents)
    view.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
    middle.setStretchFactor(view,3)
    side = QVBoxLayout()
    middle.addLayout(side,2)
    canvas = QLabel()
    canvas.setMinimumHeight(185)
    canvas.setAlignment(Qt.AlignCenter)
    canvas.setStyleSheet('background:#070707')
    side.addWidget(canvas)
    detail = label(side,'','brand')
    options = [QCheckBox() for _ in range(3)]
    for opt in options: side.addWidget(opt)
    side.addStretch()
    def caption(frame):
        return ', '.join(t for t in frame['tags'] if t not in frame['hidden']) or (
            'All hidden' if frame['tags'] else 'No strong match')
    fill(view,[[str(f['scene']),qt_video.stamp(f['at']),caption(f)] for f in frames])
    def select():
        i = view.currentRow()
        if i<0: return
        frame = frames[i]
        canvas.setText('Preview unavailable')
        if images:
            pixmap = QPixmap()
            if pixmap.loadFromData(base64.b64decode(images[i]),'JPEG'):
                canvas.setPixmap(pixmap.scaled(280,180,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        detail.setText('Scene '+str(frame['scene'])+'   /   '+qt_video.stamp(frame['at']))
        for j,opt in enumerate(options):
            opt.setVisible(j<len(frame['tags']))
            if j<len(frame['tags']):
                opt.setText(frame['tags'][j])
                opt.setChecked(opt.text() not in frame['hidden'])
    def change():
        i = view.currentRow()
        if i<0: return
        f = frames[i]
        f['hidden'] = [t for t,opt in zip(f['tags'],options) if not opt.isChecked()]
        view.item(i,2).setText(caption(f))
        view.item(i,2).setToolTip(caption(f))
    for opt in options: opt.clicked.connect(change)
    view.itemSelectionChanged.connect(select)
    wanted = requested(query)
    first = next((i for i,f in enumerate(frames) if wanted.intersection(set(f['tags'])-set(f['hidden']))),0)
    view.selectRow(first if frame_index is None else frame_index)
    select()
    label(body,'Times are approximate. Uncheck a suggestion to hide it for this frame. '
          'Preview tags and manual tags stay separate.')
    footer = row(body)
    def remove():
        if w.confirm('Remove scene scan?','Forget saved scene frames, suggestions and corrections for this version? The video stays in place.'):
            scene_tags.update(directory,item,revision,None)
            box.accept()
    def save():
        scene_tags.update(directory,item,revision,data)
        box.accept()
    w.button(footer,'Remove scan…',remove)
    w.button(footer,'Copy time',lambda:QApplication.clipboard().setText(qt_video.stamp(frames[view.currentRow()]['at'])))
    footer.addStretch()
    w.button(footer,'Close',box.reject)
    w.button(footer,'Save changes',save,'primary')
    box.finished.connect(lambda _:w.safe(refresh))
    box.open()
