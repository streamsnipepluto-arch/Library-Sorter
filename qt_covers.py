"""Select a cover from a finished delivery and preview its exact JPEG layout."""
import json
import base64
import brand_kit
from pathlib import Path
import tempfile

from PySide6.QtCore import Qt,QBuffer,QIODevice,QSize,QRect
from PySide6.QtGui import QFont,QImage,QPainter,QPixmap,QIcon,QColor
from PySide6.QtWidgets import QComboBox,QLineEdit,QLabel,QSpinBox,QCheckBox,QListWidget,QListWidgetItem
import berserk_brand as brand
import content_calendar as calendar
from qt_speakers import dialog
from qt_tools import label,row,panel


def compose(source,square,title,logo,kit=brand_kit.DEFAULT):
    if kit.uppercase: title = title.upper()
    image = source.copy(0,420,1080,1080) if square else source.copy()
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        if logo:
            painter.fillRect(48,48,132,132,QColor(0,0,0,195))
            mark = QImage.fromData(base64.b64decode(kit.image)) if kit.image else QImage(str(brand.LOGO))
            mark = mark.scaled(112,112,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            painter.drawImage(114-mark.width()//2,114-mark.height()//2,mark)
        if title:
            font = QFont(kit.font)
            font.setBold(True)
            flags = Qt.AlignCenter|Qt.TextWordWrap
            for size in range(86,19,-2):
                font.setPixelSize(size)
                painter.setFont(font)
                rect = painter.boundingRect(QRect(0,0,900,320),flags,title)
                if rect.width()<=900 and rect.height()<=310: break
            else: raise ValueError('Shorten the headline to fit the cover.')
            y = image.height()-rect.height()-145
            if kit.headline=='Upper': y = 230
            if kit.headline=='Middle': y = (image.height()-rect.height())//2
            painter.fillRect(0,y-32,1080,rect.height()+64,QColor(0,0,0,208))
            painter.setPen(Qt.white)
            painter.drawText(QRect(90,y,900,rect.height()),flags,title)
    finally: painter.end()
    return image


def show(w,parent,post,refresh):
    import qt_audio_review,qt_media,qt_shorts
    assets = json.loads(post['assets'])
    box,body,head = dialog(parent,'Cover frames')
    box.w = w
    box.resize(min(w.width()-35,1090),min(w.height()-35,780))
    kit = brand_kit.active(w.directory)
    label(head,kit.name+'   /   JPEG','eyebrow')
    controls = row(body)
    source = QComboBox()
    for a in assets: source.addItem(' / '.join(a['targets'])+'   ·   '+next(iter(a['files'])))
    controls.addWidget(source,1)
    main = row(body)
    left = panel(main,3)
    label(left,'Suggested frames','brand')
    choices = QListWidget()
    choices.setStyleSheet("QListWidget::item:selected { background: #454545; color: white; }")
    choices.setViewMode(QListWidget.IconMode)
    choices.setMovement(QListWidget.Static)
    choices.setResizeMode(QListWidget.Adjust)
    choices.setIconSize(QSize(88,156))
    choices.setGridSize(QSize(140,194))
    left.addWidget(choices,1)
    manual = row(left)
    label(manual,'Frame')
    number = QSpinBox()
    number.setRange(0,2699)
    manual.addWidget(number)
    right = panel(main,2)
    preview = QLabel('Choose Find frames')
    preview.setAlignment(Qt.AlignCenter)
    preview.setMinimumSize(185,210)
    right.addWidget(preview,1)
    settings = row(right)
    shape = QComboBox()
    shape.addItems(brand_kit.SHAPES)
    shape.setCurrentText(kit.shape)
    settings.addWidget(shape)
    logo = QCheckBox('Studio logo')
    logo.setChecked(kit.logo)
    settings.addWidget(logo)
    headline = QLineEdit(post['title'][:70])
    headline.setMaxLength(70)
    headline.setPlaceholderText('Optional headline')
    right.addWidget(headline)
    note = label(body,'','guide')
    actions = row(body)
    images = {}
    def asset(): return assets[source.currentIndex()]
    def reset(*_):
        choices.clear()
        images.clear()
        preview.clear()
        preview.setText('Choose Find frames')
        save.setEnabled(False)
        number.setRange(0,2699)
        number.setValue(0)
        cover = asset().get('cover')
        detach.setEnabled(bool(cover))
        note.setText(('Attached · '+cover['name']+'   /   Frame '+str(cover['frame'])) if cover else
                     'Find frames ranks sharpness, brightness and contrast. Check for baked-in captions before saving.')
    def frame(): return choices.currentItem().data(Qt.UserRole)
    def result():
        return compose(images[frame()],shape.currentIndex()==1,headline.text().strip(),logo.isChecked(),kit)
    def draw(*_):
        save.setEnabled(False)
        if not choices.currentItem(): return
        number.setValue(frame())
        try: image = result()
        except ValueError as exc:
            note.setText(str(exc))
            return
        preview.setPixmap(QPixmap.fromImage(image).scaled(308,368,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        note.setText(f'Frame {frame()}   ·   {frame()/30:.2f} s   ·   1080 × {image.height()}   ·   Saving creates a new JPEG and returns the post to Draft.')
        save.setEnabled(True)
    def scan(manual=None):
        name = next(iter(asset()['files']))
        path = Path(post['batch'])/name
        expected = asset()['files'][name]
        if not expected or calendar.signature(path)!=expected: raise ValueError('Restore the original video first.')
        for package in ('av','Pillow'):
            if not qt_audio_review.install(w,box,note,package,'cover selection',qt_media.PACKAGES[package]): return
        with tempfile.TemporaryDirectory() as tmp:
            data = qt_shorts.worker(box,dict(path=str(path),folder=tmp,manual=manual),
                                    'Reading cover frames…','cover_frames.py')
            if not data: return
            if calendar.signature(path)!=expected: raise ValueError('Video changed during analysis.')
            found = {n:QImage(str(Path(tmp)/f'{n}.png')) for n in data['frames']}
            if any(img.isNull() for img in found.values()): raise ValueError('Could not load cover images.')
        if manual is None or len(images)>=12:
            choices.clear()
            images.clear()
        number.setMaximum(data['count']-1)
        for n,img in found.items():
            if n in images: continue
            images[n] = img
            icon = QIcon(QPixmap.fromImage(img).scaled(88,156,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            item = QListWidgetItem(icon,f'{n/30:.2f} s')
            item.setData(Qt.UserRole,n)
            choices.addItem(item)
        choices.setCurrentRow(list(images).index(data['frames'][0]))
        draw()
    def attach():
        out = QBuffer()
        out.open(QIODevice.WriteOnly)
        if not result().save(out,'JPEG',94): raise ValueError('Could not encode JPEG.')
        cover = calendar.set_cover(w.directory,post,source.currentIndex(),frame(),bytes(out.data()))
        box.accept()
        refresh('Cover saved in batch folder · '+cover['name'])
    def remove():
        calendar.set_cover(w.directory,post,source.currentIndex())
        box.accept()
        refresh('Cover detached. The JPEG stays in the batch folder.')
    w.button(controls,'Find frames',scan,'primary')
    w.button(manual,'Load frame',lambda:scan(number.value()))
    w.button(actions,'Cancel',box.reject)
    detach = w.button(actions,'Detach cover',remove)
    actions.addStretch()
    save = w.button(actions,'Save cover',attach,'primary')
    source.currentIndexChanged.connect(reset)
    choices.currentRowChanged.connect(draw)
    headline.textChanged.connect(draw)
    shape.currentIndexChanged.connect(draw)
    logo.toggled.connect(draw)
    reset()
    box.open()
    return box
