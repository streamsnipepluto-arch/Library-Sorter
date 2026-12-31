"""Scrubbable two-shot preview and common single/batch controls."""
from PySide6.QtCore import Qt,QTimer,QElapsedTimer,QRectF
from PySide6.QtGui import QImage,QPainter,QPixmap,QColor,QLinearGradient,QFont
from PySide6.QtWidgets import QComboBox,QLabel,QSlider,QSpinBox
import berserk_brand
import short_effects as fx
from qt_speakers import dialog
from qt_tools import label,row,panel


def sample(index):
    image = QImage(540,960,QImage.Format_RGB32)
    logo = QImage(str(berserk_brand.LOGO))
    p = QPainter(image)
    try:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        g = QLinearGradient(0,0,540,960)
        g.setColorAt(0,QColor('#975121' if index else '#38566b'))
        g.setColorAt(1,QColor('#09090b'))
        p.fillRect(image.rect(),g)
        p.setPen(QColor(255,255,255,65))
        for r in [160,174,220,290,385]:
            p.drawEllipse(270-r,414-r,2*r,2*r)
        p.drawImage(QRectF(85,229,370,370) if not index else QRectF(-40,104,620,620),logo)
        p.setPen(Qt.white)
        face = QFont('Arial')
        face.setBold(True)
        face.setPixelSize(36)
        p.setFont(face)
        p.drawText(0,740,540,60,Qt.AlignCenter,'BERSERK STUDIOS')
        face.setPixelSize(20)
        p.setFont(face)
        p.drawText(0,805,540,40,Qt.AlignCenter,'02    /    REVEAL' if index else '01    /    WORKSHOP')
    finally: p.end()
    return image


def show(w,parent,current,apply,rows=None):
    box,body,head = dialog(parent,'Cinematic effects')
    box.resize(min(w.width()-40,950),min(w.height()-40,720))
    label(head,'PORTRAIT   /   30 FPS','eyebrow').setWordWrap(False)
    main = row(body)
    form = panel(main,5)
    sample_area = panel(main,4)
    spec = current or fx.DEFAULT
    def combo(name,values,key):
        label(form,name,'brand')
        c = QComboBox()
        c.addItems(values)
        c.setCurrentText(spec[key])
        form.addWidget(c)
        return c
    def knob(name,key,low,high,step,unit):
        line = row(form)
        label(line,name)
        line.addStretch()
        spin = QSpinBox()
        spin.setRange(low,high)
        spin.setSingleStep(step)
        spin.setSuffix(unit)
        spin.setValue(spec[key])
        line.addWidget(spin)
        return spin
    transition = combo('Transition',fx.TRANSITIONS,'transition')
    duration = knob('Maximum duration','duration',150,900,50,' ms')
    label(form,'Auto skips rapid cuts and chooses a zoom, shutter or dip based on shot length and source changes.','guide')
    look = combo('Color treatment',fx.LOOKS,'look')
    grade = spec.get('grade')
    def set_grade(value):
        nonlocal grade
        grade = value
        grade_button.setText('Color grading ✓' if grade else 'Color grading…')
        update()
    def choose_grade():
        stop()
        import qt_audio_review,qt_media,qt_grade
        if not qt_audio_review.install(w,box,report,'Pillow','color grading',qt_media.PACKAGES['Pillow']): return
        source = getattr(parent,'image',None)
        if isinstance(source,QPixmap) and not source.isNull():
            qt_grade.show(w,box,grade,set_grade,source.toImage(),'PAUSED FRAME')
        else:
            qt_grade.show(w,box,grade,set_grade,images[int(scrub.value()>=45)],'STUDIO SAMPLE')
    grade_button = w.button(form,'Color grading ✓' if grade else 'Color grading…',choose_grade)
    vignette = knob('Edge darkening','vignette',0,80,5,'%')
    push = knob('Slow push-in per shot','push',0,12,1,'%')
    form.addStretch()
    report = label(form,'','brand')
    label(form,'Effects apply before captions and watermarks. Check the crop on your footage.')
    label(sample_area,'TWO-SHOT SAMPLE','eyebrow')
    preview = QLabel()
    preview.setAlignment(Qt.AlignCenter)
    sample_area.addWidget(preview,1)
    scrub = QSlider(Qt.Horizontal)
    scrub.setRange(0,89)
    scrub.setValue(30)
    sample_area.addWidget(scrub)
    controls = row(sample_area)
    timer = QTimer(box)
    clock = QElapsedTimer()
    first = 0
    def stop():
        timer.stop()
        play.setText('Play')
    def toggle():
        nonlocal first
        if timer.isActive(): return stop()
        if scrub.value()==89: scrub.setValue(0)
        first = scrub.value()
        clock.start()
        timer.start(16)
        play.setText('Pause')
    play = w.button(controls,'Play',toggle)
    w.button(controls,'At cut',lambda:(stop(),scrub.setValue(45)))
    time = label(controls,'','eyebrow')
    time.setWordWrap(False)
    images = [sample(0),sample(1)]
    demo = [dict(start=i*1500,end=(i+1)*1500,item=str(i),trim=0) for i in range(2)]
    def values():
        return fx.settings(dict(transition=transition.currentText(),duration=duration.value(),
                                look=look.currentText(),grade=grade,vignette=vignette.value(),push=push.value()))
    def draw(*_):
        ms = scrub.value()*1000/30
        result = engine.paint(images[int(ms>=1500)],ms)
        preview.setPixmap(QPixmap.fromImage(result).scaled(225,400,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        time.setText(f'{ms/1000:.2f} s')
    engine = None
    def update(*_):
        nonlocal engine
        duration.setEnabled(transition.currentText()!='Cut')
        engine = fx.Effects(demo,values())
        report.setText(f'{len(fx.Effects(rows,values()).events)} transitions   /   {len(rows)} shots' if rows
                       else 'Each short uses its own cut timing.')
        draw()
    def tick():
        scrub.setValue(min(89,first+clock.elapsed()*30//1000))
        if scrub.value()==89: stop()
    timer.timeout.connect(tick)
    scrub.sliderPressed.connect(stop)
    scrub.valueChanged.connect(draw)
    for c in (transition,look): c.currentIndexChanged.connect(update)
    for c in (duration,vignette,push): c.valueChanged.connect(update)
    actions = row(body)
    def finish(value):
        apply(value)
        box.accept()
    w.button(actions,'Cancel',box.reject)
    w.button(actions,'Clear effects',lambda:finish(None))
    actions.addStretch()
    w.button(actions,'Apply to short' if rows else 'Apply to batch',lambda:finish(values()),'primary')
    update()
    box.open()
    return box
