"""Ranked frame search in the Asset library."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication,QCheckBox,QHeaderView,QLabel,QVBoxLayout

import berserk_brand as brand
import qt_scenes
from qt_tools import field,fill,label,row,table
from qt_video import stamp
import semantic_video


def open_search(w,initial,refresh):
    box,body = w.dialog('Berserk Studios   /   Find footage')
    box.setObjectName('semanticSearch')
    heading = row(body)
    badge = QLabel()
    badge.setPixmap(QPixmap(str(brand.LOGO)).scaled(48,48,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    heading.addWidget(badge)
    label(heading,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    heading.addSpacing(16)
    label(heading,'Find footage','title')
    heading.addStretch()
    label(heading,'LOCAL   /   ALL SCANNED VIDEOS','eyebrow').setWordWrap(False)
    bar = row(body)
    query = field(bar,'Describe a shot, e.g. a white helmet on a workbench',initial)
    bar.setStretchFactor(query,1)
    every = QCheckBox('Include adjacent frames')
    bar.addWidget(every)
    summary = label(body,'Search saved scene scans across drives. The first search indexes any older previews locally.')
    middle = row(body)
    body.setStretchFactor(middle,1)
    grid = table(middle,['Clip','Scene','Time','Similarity'],'Select a video in Asset library and use Scan scenes to add footage.')
    grid.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
    middle.setStretchFactor(grid,3)
    side = QVBoxLayout()
    middle.addLayout(side,2)
    canvas = QLabel()
    canvas.setAlignment(Qt.AlignCenter)
    canvas.setMinimumHeight(192)
    canvas.setStyleSheet('background:#080808')
    side.addWidget(canvas)
    title = label(side,'','brand')
    detail = label(side,'')
    side.addStretch()
    label(body,'Closest visual matches first. Higher scores mean greater similarity. Even the closest shot may be unrelated.')
    footer = row(body)
    w.button(footer,'Close',box.reject)
    footer.addStretch()
    items = []
    def current():
        i = grid.currentRow()
        if not 0<=i<len(items): raise ValueError('Select a match.')
        return items[i]
    def review():
        item = current()
        box.accept()
        qt_scenes.review(w,item,'',refresh,frame_index=item['index'])
    copy = w.button(footer,'Copy time',lambda:QApplication.clipboard().setText(stamp(current()['at'])))
    open_frame = w.button(footer,'View scene',review,'primary')
    def select():
        enabled = 0<=grid.currentRow()<len(items)
        copy.setEnabled(enabled)
        open_frame.setEnabled(enabled)
        canvas.clear()
        title.clear()
        detail.clear()
        if not enabled: return
        item = current()
        canvas.setText('Preview unavailable')
        pix = QPixmap()
        if item['jpeg'] and pix.loadFromData(item['jpeg'],'JPEG'):
            canvas.setPixmap(pix.scaled(280,190,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        title.setText(f"Scene {item['scene']}   /   {stamp(item['at'])}")
        detail.setText(('Drive online' if item['online'] else 'Drive offline')+'   /   '+item['uid']+'\n'+item['rel'])
    def draw(result):
        matches,clips,frames,skipped = result
        grid.blockSignals(True)
        items[:] = matches
        fill(grid,[[Path(m['rel']).name,str(m['scene']),stamp(m['at']),f"{m['score']:.3f}"] for m in items])
        if items: grid.selectRow(0)
        grid.blockSignals(False)
        select()
        units = 'clip' if clips==1 else 'clips'
        message = f'Top {len(items)} matches   /   {frames:,} frames   /   {clips:,} {units}'
        if skipped: message += f'   /   {skipped:,} scans unavailable. Rescan clips missing previews or vectors.'
        elif not clips: message = 'No scene scans yet. Select a connected video and choose Scan scenes.'
        summary.setText(message)
        box.open()
        query.setFocus()
        query.deselect()
    def run():
        text = query.text().strip()
        if not text:
            summary.setText('Enter a short description of a shot.')
            query.setFocus()
            return
        all_frames = every.isChecked()
        directory = w.directory
        if w.worker: return
        box.hide()
        w.job('Finding footage',lambda p,c:semantic_video.search(directory,text,p,c,all_frames=all_frames),draw,True)
        worker = w.worker
        def recover():
            if worker.error:
                box.open()
                query.setFocus()
        worker.finished.connect(recover)
    def changed():
        if items: summary.setText('Showing previous results. Choose Find shots to run the new search.')
    query.textEdited.connect(changed)
    every.toggled.connect(changed)
    grid.itemSelectionChanged.connect(select)
    grid.cellDoubleClicked.connect(lambda *_:w.safe(review))
    submit = w.button(bar,'Find shots',run,'primary')
    submit.setDefault(True)
    for button in box.findChildren(type(submit)):
        if button!=submit: button.setAutoDefault(False)
    select()
    box.open()
    query.setFocus()
    query.selectAll()
