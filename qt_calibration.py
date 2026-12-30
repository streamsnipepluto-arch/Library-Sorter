"""Review clock measurements before applying or saving them."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QComboBox,QLabel

import berserk_brand as brand
import camera_clock as clock
import cross_camera as cross
from qt_tools import fill,label,row,table


def show(w,ref,groups,offline,include,overrides=None,index=0,result=None):
    from qt_cross_camera import show as review
    options = []
    name = cross.event_key(ref)
    for other in groups:
        try: utc = clock.basis(ref,other)
        except ValueError: continue
        event = cross.event_key(other)
        if name and event and name!=event: continue
        if not utc and not (event and name): continue
        options.append((other,utc,clock.key(ref,other,utc)))
    if not options:
        w.warn('Choose two dated models with matching event names or comparable UTC times.')
        return review(w,ref,groups,offline,include,overrides)
    saved = clock.load(w.directory)
    changes = dict(overrides or {})
    box,body = w.dialog('Berserk Studios   /   Camera clock calibration')
    box.setObjectName('cameraCalibration')
    box.resize(min(1020,w.width()-32),min(610,w.height()-36))
    body.setContentsMargins(22,18,22,18)
    body.setSpacing(12)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(48,48,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(16)
    label(head,'Camera clock calibration','title')
    head.addStretch()
    label(head,'LOCAL AUDIO','eyebrow')
    label(body,f'Reference    /    {ref.camera}    /    {ref.title}    /    {ref.window}','brand')
    line = row(body)
    label(line,'Adjust')
    pick = QComboBox()
    for g,_,_ in options: pick.addItem(f'{g.camera}    /    {g.title}    /    {g.window}')
    pick.setCurrentIndex(index)
    line.addWidget(pick,1)
    info = label(body,'')
    def analyze():
        import qt_audio_review,qt_media
        if w.worker: return
        for package in ('av','numpy'):
            if not qt_audio_review.install(w,box,info,package,'camera calibration',qt_media.PACKAGES.get(package)): return
        i = pick.currentIndex()
        target = options[i][0]
        box.accept()
        w.job('Comparing shared audio',lambda p,c:clock.calibrate(ref,target,p,c),
              lambda r:show(w,ref,groups,offline,include,changes,i,r),True)
    w.button(line,'Analyze audio',analyze,'primary')
    status = label(body,'','brand')
    view = table(body,['Reference clip','Target clip','Shared','Score','Audio lag','Correction or reason'],
                 'Compare up to eight clip pairs using the first two minutes of each recording.')
    label(body,'Corrections adjust matching and the editable ingest plan. Original files and metadata stay untouched. Only save when the same camera bodies use these watched folders.','guide')
    actions = row(body)
    def back():
        box.accept()
        review(w,ref,groups,offline,include,changes)
    w.button(actions,'Back to comparison',back)
    def apply(persist=False,forget=False):
        target,utc,k = options[pick.currentIndex()]
        if forget:
            if k in saved and not w.confirm('Forget correction?',f'Remove the saved correction for {target.camera} relative to {ref.camera}?'): return
            if k in saved: clock.save(w.directory,k,None,saved[k])
            changes.pop(id(target),None)
        else:
            if pick.currentIndex()!=index or not result or result.seconds is None: return
            if persist:
                if result.confidence!='High': return
                if not w.confirm('Save camera correction?',f'Add {result.seconds:+} s to {target.camera} relative to {ref.camera} for future comparisons of these models in these watched folders? This replaces any previous setting.'): return
                clock.save(w.directory,k,result.seconds,saved.get(k))
                changes.pop(id(target),None)
            else:
                changes[id(target)] = result.seconds
        back()
    reset = w.button(actions,'Clear correction',lambda:apply(forget=True))
    actions.addStretch()
    once = w.button(actions,'Use once',apply)
    save = w.button(actions,'Save correction…',lambda:apply(True),'primary')
    def update():
        i = pick.currentIndex()
        target,utc,k = options[i]
        current = changes.get(id(target),saved.get(k))
        source = 'Session' if id(target) in changes else 'Saved'
        info.setText(('UTC' if utc else 'Local time · verify')+'    /    '+
                     (f'{source} {current:+} s' if current is not None else 'No correction')+'    /    '+str(target.root))
        reset.setEnabled(current is not None)
        r = result if i==index else None
        fill(view,r.rows if r else [])
        valid = bool(r and r.seconds is not None)
        once.setEnabled(valid)
        save.setEnabled(valid and r.confidence=='High')
        if valid:
            status.setText(f'{r.seconds:+} s    /    {r.confidence} confidence    /    '+('Check the measurements before saving.' if r.confidence=='High' else 'One match. Try it once or compare more footage.'))
        elif r: status.setText(r.confidence+'    /    No change. Try another group or adjust manually in preview.')
        else: status.setText('Choose recordings with shared sound. Two independent matches must agree to save.')
    pick.currentIndexChanged.connect(update)
    update()
    box.open()
