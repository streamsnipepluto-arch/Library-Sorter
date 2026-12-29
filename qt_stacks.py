"""Side-by-side, read-only review using the catalog's cached JPEGs."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage,QPixmap
from PySide6.QtWidgets import QCheckBox,QLabel,QSizePolicy,QSpinBox,QVBoxLayout

import media_catalog as catalog
import visual_stacks
import duplicates
import photo_quality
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


def assess(jpeg):
    pic = image(jpeg)
    if min(pic.width(),pic.height())<24: return None
    small = pic.scaled(96,96,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    gray = small.convertToFormat(QImage.Format_Grayscale8)
    data = bytes(gray.constBits())
    width,stride = gray.width(),gray.bytesPerLine()
    if width!=stride:
        data = b''.join(data[i:i+width] for i in range(0,len(data),stride))
    return photo_quality.measure(data,width,gray.height())


def assess_stacks(directory,result,progress,cancel):
    # Only compare grouped photos. Keep decoded images out of the retained results.
    items = []
    for reference,group in result.stacks:
        items.append(reference)
        items.extend(item for item,_,_ in group)
    for start in range(0,len(items),64):
        duplicates.checkpoint(cancel)
        batch = items[start:start+64]
        progress(f'Assessing previews · {start+1:,} of {len(items):,}')
        for item,jpeg in zip(batch,catalog.previews(directory,batch)):
            duplicates.checkpoint(cancel)
            item['quality'] = assess(jpeg)
    return result


def analyze_portraits(result,progress,cancel):
    from qt_catalog import Decoder
    import json
    import archive_index
    import sorter
    decoder = Decoder()
    try:
        for i,(ref,group) in enumerate(result.stacks,1):
            for n,item in enumerate([ref]+[entry[0] for entry in group],1):
                duplicates.checkpoint(cancel)
                progress(f'Eye focus · burst {i} of {len(result.stacks)} · shot {n} of {len(group)+1}')
                if not item['mount']:
                    item['portrait'] = dict(note='Offline · reconnect and review again')
                    continue
                try:
                    path = archive_index.locate(item,sorter)
                    item['portrait'] = decoder(path,item['uid'],json.loads(item['signature']),
                                               portrait=True,cancel=cancel)
                except (OSError,ValueError):
                    item['portrait'] = dict(note='Original changed or unavailable · reindex')
    finally:
        decoder.close()


def run(w,filters,*,bursts=False,portraits=False):
    build = visual_stacks.bursts if bursts else visual_stacks.build
    query,kind,*rest = filters
    if kind and kind!='Photos':
        raise ValueError('Choose Photos or All media to compare cached photos.')
    if portraits:
        import qt_media,portrait
        from importlib import metadata
        try: installed = metadata.version('opencv-python-headless')==portrait.VERSION
        except metadata.PackageNotFoundError: installed = False
        media = qt_media.installed()
        if not (media and installed) and not w.confirm('Install eye focus tools?',
                'Install OpenCV, NumPy and missing preview tools from PyPI in the private app environment? '
                'Portrait analysis runs locally.'):
            return
    def work(progress,cancel):
        if portraits:
            if not media: qt_media.prepare([],True,progress,cancel)
            if not installed: qt_media.install_optional(progress,'eye focus','opencv-python-headless=='+portrait.VERSION)
        result = catalog.search(w.directory,query,'Photos',*rest,
            consume=lambda items:build(items,sample,progress,cancel))
        assess_stacks(w.directory,result,progress,cancel)
        if portraits: analyze_portraits(result,progress,cancel)
        return result
    w.job('Finding photo bursts' if bursts else 'Finding visual stacks',work,
          lambda result:review(w,result,bursts=bursts),True)


def review(w,result,*,bursts=False,chosen_pair=False):
    stacks = result.stacks
    counts = f'{result.scanned-result.unavailable:,} photos compared · {result.unavailable:,} without usable previews'
    title = 'Burst review' if bursts else 'Visual stacks'
    if chosen_pair:
        title = 'Compare photos'
        counts = 'Contact sheet'
        a,group = stacks[0]
        pair = [a,group[0][0]]
        for item,data in zip(pair,catalog.previews(w.directory,pair)):
            item['quality'] = assess(data)
    if bursts:
        if stacks and 'portrait' in stacks[0][0]: title = 'Eye focus'
        reviews = [visual_stacks.shortlist(stack) for stack in stacks]
        stacks = [(items[0],[(item,None,True) for item in items[1:]]) for items,_,_ in reviews]
        manual = [i for i,(_,_,clear) in enumerate(reviews,1) if not clear]
        suggested = len(stacks)-len(manual)
        counts = (f"{len(stacks):,} burst{'s' if len(stacks)!=1 else ''} · "
                  f"{suggested:,} suggestion{'s' if suggested!=1 else ''} · "
                  f'{len(manual):,} undecided · {result.unavailable:,} of {result.scanned:,} files missing data')
        if not stacks:
            w.report('No bursts found',counts+'\n\nIndex with thumbnails enabled. Look for visually similar shots '
                     'from the same camera, folder and event taken up to two seconds apart. '
                     'Each needs a preview, camera name and embedded capture time. RAW + JPEG counts once.')
            return
    if not stacks:
        w.report('No visual stacks',counts+'\n\nTry fewer filters or choose Index media folder and enable thumbnails.')
        return
    box,body = w.dialog('Berserk Studios   /   '+title)
    box.resize(min(1000,w.width()-30),min(740,w.height()-50))
    top = row(body)
    label(top,title,'title')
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
    stack,_ = selector('Burst' if bursts else 'Stack',len(stacks))
    member,enable = selector('Compare',len(stacks[0][1]))
    if chosen_pair:
        for i in range(controls.count()): controls.itemAt(i).widget().hide()
    controls.addStretch()
    diff = QCheckBox('Highlight differences ×4')
    controls.addWidget(diff)
    advice = row(body)
    suggestion = label(advice,'','guide')
    advice.setStretchFactor(suggestion,1)
    def jump():
        diff.setChecked(False)
        member.setValue(winner)
    jump_button = w.button(advice,'Show suggestion',jump)
    if chosen_pair:
        suggestion.hide()
        jump_button.hide()
    if bursts:
        jump_button.hide()
        def undecided():
            stack.setValue(next((n for n in manual if n>stack.value()),manual[0]))
        next_manual = w.button(advice,'Next undecided',undecided)
        next_manual.setEnabled(bool(manual))
    winner = None
    middle = row(body)
    body.setStretchFactor(middle,1)
    panels = []
    for side in ('Reference','Similar photo'):
        panel = QVBoxLayout()
        middle.addLayout(panel,1)
        heading = label(panel,side,'eyebrow')
        canvas = QLabel()
        canvas.setAlignment(Qt.AlignCenter)
        canvas.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        canvas.setStyleSheet('background:#060606;border:1px solid #343434')
        panel.addWidget(canvas,1)
        metrics = label(panel,'')
        metrics.setToolTip('Edge definition and brightness from the cached photo. Near-white and near-black pixels suggest possible clipping. Directional softness can also come from scene geometry.')
        caption = label(panel,'')
        caption.setTextInteractionFlags(Qt.TextSelectableByMouse)
        caption.setMaximumHeight(110)
        panels.append((heading,canvas,caption,metrics))
    evidence = label(body,'','guide')
    label(body,('Eye detail uses larger previews. Overall sharpness uses thumbnails. ' if title=='Eye focus'
                else 'Thumbnail estimates only. Check originals for focus, motion blur, clipping and subtle variants. ')
               +'Ratings, files and selections stay unchanged.')
    def inspect():
        from qt_inspection import Inspection
        reference,group = stacks[stack.value()-1]
        dialog = Inspection(box,[reference,group[member.value()-1][0]])
        try: dialog.exec()
        finally:
            dialog.stop()
            dialog.deleteLater()
    actions = row(body)
    w.button(actions,'Back to sheet' if chosen_pair else 'Back to catalog',box.accept)
    actions.addStretch()
    inspect_button = w.button(actions,'Inspect originals at 100%',inspect,'primary')
    def draw():
        reference,group = stacks[stack.value()-1]
        other,error,burst = group[member.value()-1]
        online = bool(reference['mount'] and other['mount'])
        inspect_button.setEnabled(online)
        inspect_button.setToolTip('' if online else 'Reconnect both drives and reopen the review.')
        pics = [image(data) for data in catalog.previews(w.directory,(reference,other))]
        if diff.isChecked() and all(not pic.isNull() for pic in pics):
            pics[1] = difference(*pics)
        panels[1][0].setText('Amplified differences · black means unchanged' if diff.isChecked() else 'Similar photo')
        for i,((heading,canvas,caption,metrics),item,pic) in enumerate(zip(panels,(reference,other),pics)):
            if i==0: heading.setText('Reference')
            if winner==(member.value() if i else 0) and not (i and diff.isChecked()):
                heading.setText(heading.text()+'   ·   Suggested')
            quality = item.get('quality')
            metrics.setText(quality.summary() if quality else 'Quality estimate unavailable')
            if 'portrait' in item:
                metrics.setText(item['portrait']['note']+'\n'+metrics.text())
            if i and diff.isChecked(): metrics.setText('Source photo · '+metrics.text())
            if pic.isNull(): canvas.setText('Preview unavailable')
            else:
                canvas.setPixmap(QPixmap.fromImage(pic).scaled(340,230,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            path = str(item['mount']/item['rel']) if item['mount'] else 'Offline · '+item['rel']
            details = ' · '.join(filter(None,(item['label'] or item['uid'][-8:],size_text(item['bytes']),
                item['camera'],item['capture'],item['flag'],f"{item['stars']} ★")))
            if item.get('companion'):
                peer = item['companion']
                details += f" · + {Path(peer['rel']).name} {peer['flag']} {peer['stars']} ★"
            caption.setText(path+'\n'+details)
            caption.setToolTip(path)
        if chosen_pair:
            panels[0][0].setText('First selection')
            if not diff.isChecked(): panels[1][0].setText('Second selection')
            evidence.setText('Manually selected photos · Differences may reflect changes in framing.')
            return
        if bursts:
            if winner==0: panels[0][0].setText('Suggested keeper')
            if not diff.isChecked(): panels[1][0].setText('Alternative')
            if 'portrait' in reference:
                evidence.setText('L / R follow image sides. Glasses, shadows or noise can mislead. Verify eyes at 100%.')
                return
            evidence.setText(f'{len(group)+1} shots · Up to 2 s between shots · RAW + JPEG counts once · '
                             'Rejected shots stay visible and cannot win.')
            return
        reason = 'Possible burst · same camera and folder within 2 seconds' if burst else 'Similar color and layout'
        evidence.setText(f'{reason}   /   Mean color difference {error:.1f} of 255 · Lower is closer')
    def change():
        nonlocal winner
        reference,group = stacks[stack.value()-1]
        if chosen_pair:
            draw()
            return
        if bursts:
            _,reason,clear = reviews[stack.value()-1]
            winner = 0 if clear else None
            suggestion.setText(('Suggested keeper on left · '+reason+' · Best alternative first' if clear
                                else 'Undecided · '+reason+' Compare in capture order.'))
        else:
            winner,reason = photo_quality.recommend([reference]+[item for item,_,_ in group])
        if not bursts and winner is None:
            suggestion.setText('No suggestion · '+reason)
        elif not bursts:
            target = 'Reference' if winner==0 else f'Compare #{winner}'
            suggestion.setText(f'Suggested · {target} · {reason}')
        jump_button.setEnabled(bool(winner))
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
    change()
    box.exec()
