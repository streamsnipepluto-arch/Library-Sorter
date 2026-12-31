"""Match a paused image or a local reference still and inspect a fixed grade."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap,QPainter,QImageReader,QColor
from PySide6.QtWidgets import QComboBox,QFileDialog,QLabel,QSlider
from qt_speakers import dialog
from qt_tools import label,panel,row
import short_grade as grade


def show(w,parent,current,apply,source,title):
    box,body,head = dialog(parent,'Color grading')
    box.resize(min(1050,w.width()-40),min(720,w.height()-40))
    label(head,'SDR   /   RGB','eyebrow').setWordWrap(False)
    main = row(body)
    form = panel(main,4)
    view = panel(main,5)
    presets = QComboBox()
    presets.addItems([*grade.PRESETS,'Custom'])
    form.addWidget(presets)
    controls = {}
    for key,limit in grade.LIMITS.items():
        line = row(form)
        caption = label(line,'Split tone' if key=='split' else key.capitalize())
        caption.setFixedWidth(90)
        control = QSlider(Qt.Horizontal)
        control.setAccessibleName(key)
        control.setRange(-limit,limit)
        line.addWidget(control,1)
        amount = label(line,'')
        amount.setFixedWidth(68)
        amount.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        controls[key] = control,amount
    tools = row(form)
    label(form,'Auto adjusts exposure, tone and white balance from one frame. Split tone adds teal shadows and amber highlights at positive values.','guide')
    top = row(view)
    reference = label(top,title,'eyebrow')
    compare = QComboBox()
    compare.addItems(['Split view','Before','After'])
    top.addWidget(compare)
    preview = QLabel()
    preview.setAlignment(Qt.AlignCenter)
    view.addWidget(preview,1)
    divider = QSlider(Qt.Horizontal)
    divider.setRange(0,100)
    divider.setValue(50)
    divider.setAccessibleName('Before and after divider')
    view.addWidget(divider)
    histogram = QLabel()
    histogram.setAlignment(Qt.AlignCenter)
    view.addWidget(histogram)
    stats = label(view,'','sub')
    actions = row(body)
    frame = grade.rgb(source)
    frame.thumbnail((470,354))
    def values():
        return {k:c.value() for k,(c,_) in controls.items()}
    def draw(*_):
        v = values()
        for k,(_,amount) in controls.items():
            amount.setText(f"{v[k]/10:+.1f} EV" if k=='exposure' else f"{v[k]:+d}")
        presets.setCurrentText(next((name for name,x in grade.PRESETS.items() if v==x),'Custom'))
        result = grade.apply(frame,v)
        mode = compare.currentIndex()
        divider.setEnabled(mode==0)
        visible = (frame if mode==1 else result).copy()
        if mode==0:
            x = round(frame.width*divider.value()/100)
            if x: visible.paste(frame.crop((0,0,x,frame.height)),(0,0))
            if 0<x<frame.width: visible.paste('white',(x,0,x+1,frame.height))
        preview.setPixmap(QPixmap.fromImage(grade.qt(visible)))
        bins = result.convert('L').histogram()
        chart = QPixmap(384,52)
        chart.fill(QColor('#101010'))
        p = QPainter(chart)
        try:
            peak = max(bins)
            for i,n in enumerate(bins):
                if n: p.fillRect(round(i*1.5),52-round(50*(n/peak)**.5),2,52,QColor('#cccccc'))
        finally: p.end()
        histogram.setPixmap(chart)
        stats.setText(f'After   /   Luma 0   {bins[0]/sum(bins):.1%}      ·      Luma 255   {bins[-1]/sum(bins):.1%}')
    def set_values(data):
        for k,(c,_) in controls.items():
            c.blockSignals(True)
            c.setValue(data[k])
            c.blockSignals(False)
        draw()
    def choose():
        nonlocal frame
        path = QFileDialog.getOpenFileName(box,'Reference image','','JPEG or PNG (*.jpg *.jpeg *.png)')[0]
        if not path: return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size = reader.size()
        if not size.isValid() or size.width()*size.height()>64000000:
            raise ValueError('Choose a valid JPEG or PNG up to 64 megapixels.')
        image = reader.read()
        if image.isNull(): raise ValueError('Cannot read reference image.')
        frame = grade.rgb(image)
        frame.thumbnail((470,354))
        reference.setText('REFERENCE STILL')
        draw()
    def save():
        path = QFileDialog.getSaveFileName(box,'Save grade as a new file','Studio-grade.json','Grade (*.json)',
                                            options=QFileDialog.DontConfirmOverwrite)[0]
        if path:
            path = Path(path if path.lower().endswith('.json') else path+'.json')
            if path.exists(): raise ValueError('Choose a new grade filename.')
            grade.save(path,values())
            stats.setText('Saved '+path.name)
    def load():
        path = QFileDialog.getOpenFileName(box,'Load grade','','Grade (*.json)')[0]
        if path: set_values(grade.load(path))
    def finish():
        apply(grade.validate(values()))
        box.accept()
    w.button(tools,'Auto correct',lambda:set_values(grade.auto(frame)),'primary')
    w.button(tools,'Reference still…',choose)
    w.button(tools,'Reset',lambda:set_values(grade.ZERO))
    w.button(actions,'Cancel',box.reject)
    w.button(actions,'Load grade…',load)
    w.button(actions,'Save grade…',save)
    actions.addStretch()
    w.button(actions,'Use grade',finish,'primary')
    presets.activated.connect(lambda i:set_values(grade.PRESETS.get(presets.itemText(i),values())))
    for c,_ in controls.values(): c.valueChanged.connect(draw)
    compare.currentIndexChanged.connect(draw)
    divider.valueChanged.connect(draw)
    set_values(current or grade.ZERO)
    box.open()
    return box
