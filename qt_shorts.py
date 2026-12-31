"""Local short-form review, portrait preview and cancellable MP4 export."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile

from PySide6.QtCore import Qt,QProcess
from PySide6.QtWidgets import QComboBox,QDialog,QFileDialog,QProgressBar,QSpinBox,QVBoxLayout
import cut_shorts
from cut_speech import stamp
import dialogue_edit
import qt_audio_review
import qt_media
from qt_speakers import dialog
from qt_tools import fill,label,row,table
import short_render
import subject_track


def review(w,parent,state,parts,record,key,apply):
    from qt_dialogue_edit import outputs
    box,body,head = dialog(parent,'Create shorts')
    box.resize(min(1100,w.width()-40),min(710,w.height()-40))
    total = label(head,'','eyebrow')
    total.setWordWrap(False)
    label(body,'Find distinct moments in the full transcript. Select a draft to check the hook and ending.','guide')
    controls = row(body)
    label(controls,'Maximum length')
    limit = QComboBox()
    for n in (15,30,60,90): limit.addItem(f'{n} seconds',n)
    limit.setCurrentIndex(1)
    controls.addWidget(limit)
    label(controls,'Drafts')
    count = QSpinBox()
    count.setRange(1,10)
    count.setValue(2)
    controls.addWidget(count)
    controls.addStretch()
    framing = QComboBox()
    framing.addItems([short_render.FIT,short_render.CROP])
    controls.addWidget(framing)
    view = table(body,['Opening line','Hook','Source','Duration','Lines','Save'])
    label(body,'Selected sequence','brand')
    lines = table(body,['Dialogue','Speaker','Source','Short time'])
    status = label(body,'','guide')
    actions = row(body)
    drafts = []
    originals = []
    def current(): return drafts[view.currentRow()]
    def build():
        return replace(dialogue_edit.assemble(parts,record,current().lines),framing=framing.currentText())
    def checked():
        return [d for i,d in enumerate(drafts) if view.item(i,5).checkState()==Qt.Checked]
    def update(*_):
        selected = checked()
        total.setText(f'{len(drafts)} DRAFTS    /    {len(selected)} CHECKED')
        save_button.setEnabled(bool(selected))
        batch_button.setEnabled(save_button.isEnabled())
        valid = 0<=view.currentRow()<len(drafts)
        for btn in (preview_button,use_button,pace_button,hook_button): btn.setEnabled(valid)
        if not valid:
            fill(lines,[])
            return
        edit = build()
        fill(lines,[(text,name or '—',stamp(record.cues[i][0]),stamp(a))
                    for (a,_,text),name,i in zip(edit.cues,edit.speakers,current().lines)])
    def generate(*_):
        drafts[:] = cut_shorts.propose(record,limit.currentData(),count.value())
        originals[:] = drafts
        view.blockSignals(True)
        try:
            fill(view,[(d.title,d.hook,stamp(record.cues[d.lines[0]][0]),stamp(d.duration),len(d.lines),'')
                       for d in drafts])
            for i in range(len(drafts)):
                cell = view.item(i,5)
                cell.setFlags(cell.flags()|Qt.ItemIsUserCheckable)
                cell.setCheckState(Qt.Checked)
            if drafts: view.selectRow(0)
        finally: view.blockSignals(False)
        status.setText(('Source audio was incomplete. ' if record.missing else '')+
            ('Preview to export MP4. Use selected replaces the working order and resets transitions and B-roll. Undo restores them.'
             if drafts else 'No complete excerpt of at least 3 seconds fits. Increase the maximum or review the transcript.'))
        update()
    preview,_ = outputs(w,box,state,build,status)
    def save():
        group = checked()
        batch = [(f'Short · {d.title}',list(d.lines),dict(framing=framing.currentText())) for d in group]
        dialogue_edit.save_batch(*key,record,parts,batch)
        status.setText(f'Saved {len(batch)} drafts locally. Open them from Saved edits.')
        save_button.setEnabled(False)
    def use():
        apply(list(current().lines),dict(framing=framing.currentText()))
        box.accept()
    w.button(actions,'Close',box.reject)
    actions.addStretch()
    def pace():
        import qt_pacing
        i = view.currentRow()
        def apply_pacing(d):
            drafts[i] = d
            view.blockSignals(True)
            try:
                for j,value in enumerate((d.title,d.hook,stamp(record.cues[d.lines[0]][0]),stamp(d.duration),len(d.lines))):
                    cell = view.item(i,j)
                    cell.setText(str(value))
                    cell.setToolTip(str(value))
            finally: view.blockSignals(False)
            update()
            status.setText('Draft updated. Save checked to keep it. Changing maximum length or draft count rebuilds all drafts.')
        return qt_pacing.review(w,box,state,parts,record,originals[i],current(),framing.currentText(),apply_pacing)
    def hooks():
        import qt_hooks
        return qt_hooks.review(w,box,state,parts,record,key,current(),framing.currentText(),apply)
    def batch_export():
        import qt_short_batch
        return qt_short_batch.review(w,box,state,parts,record,[(d.title,d.lines) for d in checked()],framing.currentText())
    batch_button = w.button(actions,'Batch export…',batch_export)
    hook_button = w.button(actions,'Compare openings…',hooks)
    pace_button = w.button(actions,'Review pacing…',pace)
    preview_button = w.button(actions,'Preview short',preview)
    use_button = w.button(actions,'Use selected',use)
    save_button = w.button(actions,'Save checked',save,'primary')
    view.itemSelectionChanged.connect(update)
    view.itemChanged.connect(update)
    limit.currentIndexChanged.connect(generate)
    count.valueChanged.connect(generate)
    generate()
    box.open()
    return box


def export(p):
    import sorter
    p.pause()
    if p.seq.duration>90000: raise ValueError('Select up to 90 seconds for a short.')
    if p.needs_numpy() and not p.audio_tools(): return
    for name in ('av','Pillow','pillow-heif'):
        if not qt_audio_review.install(p.w,p,p.status,name,'portrait export',qt_media.PACKAGES[name]): return
    name,_ = QFileDialog.getSaveFileName(p,'Export vertical MP4','Short.mp4','Video (*.mp4)',
                                         options=QFileDialog.DontConfirmOverwrite)
    if not name: return
    path = Path(name if name.lower().endswith('.mp4') else name+'.mp4')
    sorter.ensure(path.parent)
    if path.exists(): raise ValueError('Choose a new MP4 filename.')
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp)/'portrait.mp4'
        request = dict(rows=p.seq.rows,audio=p.audio_seq.rows,mix=p.mix,fades=p.fades,
                       framing=p.framing.currentText(),staged=str(staged),captions=p.caption_spec,watermark=p.mark_spec,sequence=p.sequence_spec,music=p.music,effects=p.effects)
        request['paths'] = p.paths if p.framing.currentText()==subject_track.TRACK else None
        result = worker(p,request,'Encoding 1080 × 1920 MP4…')
        if not result: return
        short_render.publish(staged,path)
        p.status.setText('Exported '+path.name+(' · Audio peaked. Check levels.' if result['peaks'] else ''))



def worker(p,request,message,script='short_render.py'):
    box = QDialog(p)
    box.setWindowTitle('Berserk Studios   /   Media processing')
    body = QVBoxLayout(box)
    label(body,message)
    bar = QProgressBar()
    body.addWidget(bar)
    p.w.button(body,'Cancel',box.reject)
    proc = QProcess(box)
    result = {}
    def read():
        while proc.canReadLine():
            try: item = json.loads(bytes(proc.readLine()))
            except ValueError: continue
            if 'percent' in item: bar.setValue(item['percent'])
            else: result.update(item)
    proc.readyReadStandardOutput.connect(read)
    proc.setStandardErrorFile(QProcess.nullDevice())
    proc.finished.connect(lambda *_:box.accept())
    proc.errorOccurred.connect(lambda *_:box.accept())
    proc.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/script)])
    proc.write(json.dumps(request).encode()+b'\n')
    proc.closeWriteChannel()
    ok = box.exec()
    if proc.state()!=QProcess.NotRunning:
        proc.kill()
        proc.waitForFinished(5000)
    read()
    box.deleteLater()
    if not ok: return
    if not result.get('done') or proc.exitCode()!=0:
        raise ValueError(result.get('error','Media processing stopped. Check recordings and video tools.'))
    return result


def track(p):
    import portrait
    p.pause()
    for name,version in [*qt_media.PACKAGES.items(),('opencv-python-headless',portrait.VERSION)]:
        if not qt_audio_review.install(p.w,p,p.status,name,'subject tracking',version): return
    result = worker(p,dict(rows=p.seq.rows,track=True),'Tracking faces and movement…')
    if not result: return
    p.paths = result['paths']
    if p.framing.findText(subject_track.TRACK)<0: p.framing.addItem(subject_track.TRACK)
    p.framing.setCurrentText(subject_track.TRACK)
    if not p.image.isNull(): p.paint_frame()
    points = [point for path in p.paths for point in path]
    uncertain = [pt for pt in points if pt[3] not in ('Face','Motion')]
    note = (f'Check {len(uncertain)} of {len(points)} samples, starting at {stamp(uncertain[0][0])}.'
            if uncertain else 'Review the crop before exporting.')
    shots = '1 shot' if len(p.paths)==1 else f'{len(p.paths)} shots'
    p.status.setText(f'Tracked {shots}. {note} Switch framing to compare.')
