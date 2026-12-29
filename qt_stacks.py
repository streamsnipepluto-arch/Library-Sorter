"""Side-by-side, read-only review using the catalog's cached JPEGs."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage,QPixmap
from PySide6.QtWidgets import QCheckBox,QLabel,QSizePolicy,QSpinBox,QVBoxLayout

import media_catalog as catalog
import visual_stacks
from qt_tools import label,row,size_text


def image(jpeg):
    return QImage.fromData(jpeg,'JPEG') if jpeg else QImage()


def rgb(pic,width,height):
    small = pic.scaled(width,height,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
    converted = small.convertToFormat(QImage.Format_RGB888)
    return bytes(converted.constBits())


def sample(jpeg):
    pic = image(jpeg)
    if pic.isNull(): return None
    return rgb(pic,8,8),pic.width()/pic.height()


def difference(a,b):
    # Width divisible by four keeps RGB888 scanlines tightly packed.
    w,h = 192,max(1,round(192*a.height()/a.width()))
    if h>192: w,h = max(4,round(48*a.width()/a.height())*4),192
    data = bytes(min(255,4*abs(x-y)) for x,y in zip(rgb(a,w,h),rgb(b,w,h)))
    return QImage(data,w,h,w*3,QImage.Format_RGB888).copy()


def run(w,filters):
    query,kind,*rest = filters
    if kind and kind!='Photos':
        raise ValueError('Choose Photos or All media to compare cached photos.')
    def work(progress,cancel):
        return catalog.search(w.directory,query,'Photos',*rest,
            consume=lambda items:visual_stacks.build(items,sample,progress,cancel))
    w.job('Finding visual stacks',work,lambda result:review(w,result),True)


def review(w,result):
    stacks = result.stacks
    counts = f'{result.scanned-result.unavailable:,} photos compared · {result.unavailable:,} without usable previews'
    if not stacks:
        w.report('No visual stacks',counts+'\n\nTry fewer filters or choose Index media folder and enable thumbnails.')
        return
    box,body = w.dialog('Berserk Studios   /   Visual stacks')
    top = row(body)
    label(top,'Visual stacks','title')
    top.addStretch()
    label(top,counts)
    controls = row(body)
    def selector(title,limit):
        label(controls,title)
        prev = w.button(controls,'‹',lambda:spin.stepDown())
        spin = QSpinBox()
        spin.setRange(1,limit)
        spin.setSuffix(f' of {limit:,}')
        controls.addWidget(spin)
        nxt = w.button(controls,'›',lambda:spin.stepUp())
        def enable():
            prev.setEnabled(spin.value()>1)
            nxt.setEnabled(spin.value()<spin.maximum())
        spin.valueChanged.connect(enable)
        enable()
        return spin,enable
    stack,_ = selector('Stack',len(stacks))
    member,enable = selector('Compare',len(stacks[0][1]))
    controls.addStretch()
    diff = QCheckBox('Highlight differences ×4')
    controls.addWidget(diff)
    middle = row(body)
    body.setStretchFactor(middle,1)
    panels = []
    for title in ('Reference','Similar photo'):
        panel = QVBoxLayout()
        middle.addLayout(panel,1)
        heading = label(panel,title,'eyebrow')
        canvas = QLabel()
        canvas.setAlignment(Qt.AlignCenter)
        canvas.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        canvas.setStyleSheet('background:#060606;border:1px solid #343434')
        panel.addWidget(canvas,1)
        caption = label(panel,'')
        caption.setTextInteractionFlags(Qt.TextSelectableByMouse)
        caption.setMaximumHeight(110)
        panels.append((heading,canvas,caption))
    evidence = label(body,'','guide')
    label(body,'Cached previews only. Similar artwork may represent different variants. '
               'Review originals before making decisions. This view changes no files, ratings or selections.')
    w.button(body,'Back to catalog',box.accept)
    def draw():
        reference,group = stacks[stack.value()-1]
        other,error,burst = group[member.value()-1]
        pics = [image(data) for data in catalog.previews(w.directory,(reference,other))]
        if diff.isChecked() and all(not pic.isNull() for pic in pics):
            pics[1] = difference(*pics)
        panels[1][0].setText('Amplified differences · black means unchanged' if diff.isChecked() else 'Similar photo')
        for (_,canvas,caption),item,pic in zip(panels,(reference,other),pics):
            if pic.isNull(): canvas.setText('Preview unavailable')
            else:
                canvas.setPixmap(QPixmap.fromImage(pic).scaled(340,230,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            path = str(item['mount']/item['rel']) if item['mount'] else 'Offline · '+item['rel']
            details = ' · '.join(filter(None,(item['label'] or item['uid'][-8:],size_text(item['bytes']),
                item['camera'],item['capture'],item['flag'],f"{item['stars']} ★")))
            caption.setText(path+'\n'+details)
            caption.setToolTip(path)
        reason = 'Possible burst · same camera and folder within 2 seconds' if burst else 'Similar color and layout'
        evidence.setText(f'{reason}   /   Mean color difference {error:.1f} of 255 · Lower is closer')
    def change():
        group = stacks[stack.value()-1][1]
        member.blockSignals(True)
        member.setMaximum(len(group))
        member.setSuffix(f' of {len(group):,}')
        member.setValue(1)
        member.blockSignals(False)
        enable()
        draw()
    stack.valueChanged.connect(lambda:w.safe(change))
    member.valueChanged.connect(lambda:w.safe(draw))
    diff.toggled.connect(lambda:w.safe(draw))
    draw()
    box.exec()
