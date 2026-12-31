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
    sequence = {}
    def update_sequence(options):
        sequence.update(options)
        animate.setText('Brand sequences…' if sequence['intro']==sequence['outro']=='Off' else
                        f"Intro {sequence['intro']} / Outro {sequence['outro']}…")
    animate = w.button(controls,'Brand sequences…',lambda:animations(w,box,values(),update_sequence))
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
                        mark.currentText(),corner.currentText(),opacity.value(),size.value(),**sequence)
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
        update_sequence(dict(intro=k.intro,outro=k.outro,motion=k.motion,closing_line=k.closing_line))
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


def animations(w,parent,kit,apply):
    from dataclasses import replace
    from PySide6.QtCore import QTimer,QElapsedTimer
    from PySide6.QtWidgets import QSlider
    from brand_sequence import Cards
    box,body,head = dialog(parent,'Brand sequences')
    box.resize(min(w.width()-50,930),min(w.height()-50,710))
    label(head,'9:16   /   30 FPS','eyebrow').setWordWrap(False)
    main = row(body)
    form = panel(main,5)
    sample = panel(main,4)
    label(form,'Intro and outro','brand')
    label(form,'Auto allows half a second per five seconds of footage, up to 1 s for the intro and 1.5 s for the outro.')
    line = row(form)
    def choice(layout,name,options,value):
        label(layout,name,'eyebrow')
        control = QComboBox()
        control.addItems(options)
        control.setCurrentText(value)
        layout.addWidget(control)
        return control
    intro = choice(line,'Intro',kits.TIMINGS,kit.intro)
    outro = choice(line,'Outro',kits.TIMINGS,kit.outro)
    motion = choice(form,'Animation',kits.MOTIONS,kit.motion)
    label(form,'Outro message','eyebrow')
    message = QLineEdit(kit.closing_line)
    message.setMaxLength(64)
    message.setPlaceholderText('Optional call to action')
    form.addWidget(message)
    form.addStretch()
    label(form,'Sample delivery   /   15 s edit','brand')
    summary = label(form,'')
    label(form,'Cards are silent. The edit keeps its full audio and picture. The finished video must fit within 90 seconds.','guide')
    view = QLabel()
    view.setAlignment(Qt.AlignCenter)
    sample.addWidget(view,1)
    time = label(sample,'','eyebrow')
    slider = QSlider(Qt.Horizontal)
    sample.addWidget(slider)
    bar = row(sample)
    timer = QTimer(box)
    clock = QElapsedTimer()
    frames = []
    cards = None
    def draw(*_):
        if not frames: return
        end,index = frames[slider.value()]
        image = cards.frame(end,index)
        view.setPixmap(QPixmap.fromImage(image).scaled(234,416,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        time.setText(('OUTRO' if end else 'INTRO')+f'    /    {index/30:.2f} s')
    def stop():
        timer.stop()
        play.setText('Play')
    def tick():
        frame = start+clock.elapsed()*30//1000
        slider.setValue(min(frame,len(frames)-1))
        if frame>=len(frames)-1: stop()
    start = 0
    def toggle():
        nonlocal start
        if timer.isActive(): return stop()
        if slider.value()==len(frames)-1: slider.setValue(0)
        start = slider.value()
        clock.start()
        timer.start(16)
        play.setText('Pause')
    play = w.button(bar,'Play',toggle,'primary')
    def seek(end):
        stop()
        slider.setValue(next(i for i,pair in enumerate(frames) if pair[0]==end))
    first = w.button(bar,'Intro',lambda:seek(False))
    last = w.button(bar,'Outro',lambda:seek(True))
    timer.timeout.connect(tick)
    slider.sliderPressed.connect(stop)
    slider.valueChanged.connect(draw)
    def settings():
        return dict(intro=intro.currentText(),outro=outro.currentText(),motion=motion.currentText(),
                    closing_line=message.text().strip())
    def refresh(*_):
        nonlocal cards
        stop()
        k = replace(kits.DEFAULT,prefix=kit.prefix or 'Studio',font=kit.font,image=kit.image,**settings())
        spec = kits.sequence(k,15000)
        frames.clear()
        for button,key in ((first,'intro'),(last,'outro')):
            length = (spec or {}).get(key,0)
            button.setEnabled(bool(length))
            frames.extend((key=='outro',i) for i in range(length*30//1000))
        summary.setText(f"{(spec or {}).get('intro',0)/1000:g} s intro   +   15 s   +   {(spec or {}).get('outro',0)/1000:g} s outro   =   {15+len(frames)/30:g} s")
        play.setEnabled(bool(spec))
        slider.setEnabled(bool(spec))
        if not spec:
            view.setText('Choose an intro or outro to preview.')
            time.setText('SEQUENCES OFF')
            return
        cards = Cards(spec)
        slider.setRange(0,len(frames)-1)
        end = bool(spec['outro']) and (not spec['intro'] or message.hasFocus() or outro.hasFocus())
        slider.setValue((spec['intro']*30//1000 if end else 0)+spec['outro' if end else 'intro']*15//1000)
        draw()
    for control in (intro,outro,motion): control.currentIndexChanged.connect(refresh)
    message.textChanged.connect(refresh)
    actions = row(body)
    w.button(actions,'Cancel',box.reject)
    actions.addStretch()
    def accept():
        apply(settings())
        box.accept()
    w.button(actions,'Apply to template',accept,'primary')
    box.finished.connect(lambda *_:stop())
    refresh()
    box.open()
    return box
