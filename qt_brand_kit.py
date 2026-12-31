"""Local template editor with a sample rendered by the production compositors."""
import base64

from PySide6.QtCore import Qt,QBuffer,QIODevice,QRect
from PySide6.QtGui import QImage,QImageReader,QPainter,QPixmap,QLinearGradient,QColor
from video_mark import Mark
from PySide6.QtWidgets import QSpinBox,QCheckBox,QComboBox,QFileDialog,QLabel,QLineEdit,QPlainTextEdit
import berserk_brand
import brand_kit as kits
import dynamic_captions as captions
from qt_covers import compose
from qt_speakers import dialog
from qt_tools import label,panel,row


def read_logo(path):
    reader = QImageReader(str(path))
    size = reader.size()
    if reader.format().data()!=b'png' or not size.isValid() or size.width()*size.height()>16000000:
        raise ValueError('Choose a PNG up to 16 megapixels.')
    image = reader.read()
    if image.isNull(): raise ValueError('Cannot read this logo.')
    image = image.scaled(256,256,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    if not image.save(out,'PNG'): raise ValueError('Cannot store this logo.')
    return base64.b64encode(bytes(out.data())).decode('ascii')


def show(w,parent,topic='',changed=lambda:None):
    library,active = kits.library(w.directory)
    box,body,head = dialog(parent,'Brand kit')
    box.resize(min(w.width()-40,1070),min(w.height()-40,795))
    label(head,'ACTIVE   /   '+active.name,'eyebrow').setWordWrap(False)
    controls = row(body)
    selector = QComboBox()
    selector.addItems(list(library))
    selector.setCurrentText(active.name)
    controls.addWidget(selector,1)
    suggestion = kits.recommend(topic)
    w.button(controls,'Try '+suggestion,lambda:selector.setCurrentText(suggestion))
    main = row(body)
    form = panel(main,3)
    sample = panel(main,2)
    def field(container,placeholder,limit):
        widget = QLineEdit()
        widget.setPlaceholderText(placeholder)
        widget.setMaxLength(limit)
        container.addWidget(widget)
        return widget
    def combo(container,values):
        c = QComboBox()
        c.addItems(values)
        container.addWidget(c,1)
        return c
    label(form,'Template name   /   Studio name','brand')
    names = row(form)
    name = field(names,'New template',48)
    prefix = field(names,'Studio name',48)
    label(form,'Typography   /   Cover format   /   Headline','brand')
    line = row(form)
    font = combo(line,kits.FONTS)
    shape = combo(line,kits.SHAPES)
    headline = combo(line,kits.HEADLINES)
    logos = row(form)
    uppercase = QCheckBox('All caps')
    logo = QCheckBox('Cover logo')
    logos.addWidget(uppercase)
    logos.addWidget(logo)
    image = ''
    def set_logo(custom):
        nonlocal image
        if custom:
            path = QFileDialog.getOpenFileName(box,'Choose a logo','','PNG (*.png)')[0]
            if not path: return
            image = read_logo(path)
        else: image = ''
        logo.setChecked(True)
        draw()
    w.button(logos,'Choose PNG…',lambda:set_logo(True))
    w.button(logos,'Studio logo',lambda:set_logo(False))
    label(form,'Caption style   /   Position','brand')
    line = row(form)
    style = combo(line,captions.STYLES)
    position = combo(line,captions.POSITIONS)
    label(form,'Video watermark   /   Corner   /   Opacity   /   Size','brand')
    line = row(form)
    mark = combo(line,kits.MARKS)
    corner = combo(line,kits.CORNERS)
    def percent(low,high,tip):
        spin = QSpinBox()
        spin.setRange(low,high)
        spin.setSuffix('%')
        spin.setToolTip(tip)
        line.addWidget(spin)
        return spin
    opacity = percent(10,100,'Watermark opacity')
    size = percent(6,18,'Logo size relative to frame width. Text scales with it.')
    label(form,'Default hashtags','brand')
    tags = field(form,'#BerserkStudios',200)
    label(form,'Description footer','brand')
    footer = QPlainTextEdit()
    footer.setPlaceholderText('Optional credits, social links or a call to action')
    footer.setMaximumHeight(60)
    form.addWidget(footer)
    mode = QComboBox()
    mode.addItems(['Sample cover','Video overlay'])
    sample.addWidget(mode)
    preview = QLabel()
    preview.setAlignment(Qt.AlignCenter)
    sample.addWidget(preview,1)
    info = label(sample,'Sample video captions','eyebrow')
    strip = QLabel()
    strip.setAlignment(Qt.AlignCenter)
    sample.addWidget(strip)
    label(body,'Use a new name for edits. Activation affects newly opened covers, post drafts, short previews and batches.','guide')
    actions = row(body)
    source = QImage(1080,1920,QImage.Format_RGB32)
    painter = QPainter(source)
    gradient = QLinearGradient(0,0,1080,1920)
    gradient.setColorAt(0,QColor('#555555'))
    gradient.setColorAt(1,QColor('#0a0a0a'))
    painter.fillRect(source.rect(),gradient)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawImage(QRect(150,570,780,780),QImage(str(berserk_brand.LOGO)))
    painter.end()
    loading = False
    def values():
        return kits.Kit(name.text().strip(),font.currentText(),shape.currentText(),headline.currentText(),
                        uppercase.isChecked(),logo.isChecked(),image,style.currentText(),
                        position.currentText(),tags.text().strip(),footer.toPlainText().strip(),prefix.text().strip(),
                        mark.currentText(),corner.currentText(),opacity.value(),size.value())
    def draw(*_):
        if loading: return
        kit = values()
        title = (topic or 'Inside the workshop')[:55]
        for control in (corner,opacity,size): control.setEnabled(kit.mark!='Off')
        if mode.currentIndex():
            from dataclasses import replace
            result = source.copy()
            draft = replace(kits.DEFAULT,mark=kit.mark,corner=kit.corner,size=kit.size,opacity=kit.opacity,
                            image=image,prefix=kit.prefix or 'Studio',font=kit.font)
            spec = kits.watermark(draft,kit.style,kit.position)
            if spec: Mark(**spec).paint(result)
        else:
            result = compose(source,kit.shape==kits.SHAPES[1],title,kit.logo,kit)
        info.setText('Sample video captions' if not mode.currentIndex() else
                     ('Watermark off' if not spec else spec['corner']+'   /   '+str(kit.opacity)+'% opacity'))
        preview.setPixmap(QPixmap.fromImage(result).scaled(290,340,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        position.setEnabled(kit.style!='Off')
        if kit.style=='Off': strip.setText('Captions off')
        else:
            words = [[0,250,'Every',0],[250,600,'detail',0],[600,1000,'counts.',0]]
            tile,y = captions.Overlay(words,kit.style,kit.position,kit.font).get(380)
            if mode.currentIndex():
                brush = QPainter(result)
                brush.drawImage(0,y,tile)
                brush.end()
                preview.setPixmap(QPixmap.fromImage(result).scaled(290,340,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            strip.setPixmap(QPixmap.fromImage(tile).scaled(282,62,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def load(*_):
        nonlocal loading,image
        loading = True
        k = library[selector.currentText()]
        image = k.image
        name.setText(k.name)
        prefix.setText(k.prefix)
        tags.setText(k.tag)
        footer.setPlainText(k.footer)
        for control,text in ((font,k.font),(shape,k.shape),(headline,k.headline),(style,k.style),(position,k.position)):
            control.setCurrentText(text)
        mark.setCurrentText(k.mark)
        corner.setCurrentText(k.corner)
        opacity.setValue(k.opacity)
        size.setValue(k.size)
        mode.setCurrentIndex(int(k.mark!='Off'))
        uppercase.setChecked(k.uppercase)
        logo.setChecked(k.logo)
        delete.setEnabled(k.name not in kits.PRESETS)
        loading = False
        draw()
    def save():
        kits.activate(w.directory,values())
        changed()
        box.accept()
    def remove():
        if w.confirm('Remove template?','Remove this saved template? Active templates revert to Berserk Studios.'):
            kits.remove(w.directory,selector.currentText())
            changed()
            box.accept()
    w.button(actions,'Cancel',box.reject)
    delete = w.button(actions,'Remove template',remove)
    actions.addStretch()
    w.button(actions,'Save and activate',save,'primary')
    selector.currentIndexChanged.connect(load)
    def video(*_):
        if not loading:
            mode.setCurrentIndex(1)
            draw()
    for c in (mark,corner): c.currentIndexChanged.connect(video)
    for c in (opacity,size): c.valueChanged.connect(video)
    prefix.textChanged.connect(draw)
    for c in (mode,font,shape,headline,style,position): c.currentIndexChanged.connect(draw)
    for c in (uppercase,logo): c.toggled.connect(draw)
    load()
    box.open()
    return box
