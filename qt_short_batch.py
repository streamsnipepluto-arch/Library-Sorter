"""One local batch for selected drafts or opening variants."""
from dataclasses import replace
from pathlib import Path
from PySide6.QtWidgets import QCheckBox,QComboBox,QFileDialog,QGridLayout,QLabel
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

import dynamic_captions as captions
import short_batch as batch
from qt_speakers import dialog
from qt_tools import fill,label,row,table


def review(w,parent,state,parts,record,selections,framing):
    if not selections: raise ValueError('Check the drafts or openings to export.')
    box,body,head = dialog(parent,'Batch export')
    import brand_kit
    kit = brand_kit.active(w.directory)
    box.w = w
    box.resize(min(1100,w.width()-40),min(730,w.height()-40))
    label(head,kit.name,'eyebrow')
    total = label(head,'','eyebrow')
    total.setWordWrap(False)
    label(body,'1080 × 1920   /   30 fps   /   H.264 + stereo AAC     ·     Matching settings share a video. No uploads.','guide')
    grid = QGridLayout()
    body.addLayout(grid)
    for i,title in enumerate(['Destination','Framing','Burn into video','Position']):
        grid.addWidget(QLabel(title),0,i)
    profiles = []
    for i,target in enumerate(batch.TARGETS,1):
        check = QCheckBox(target)
        check.setChecked(True)
        mode,style,pos = QComboBox(),QComboBox(),QComboBox()
        mode.addItems(batch.MODES)
        mode.setCurrentText(framing)
        style.addItems(captions.STYLES)
        pos.addItems(captions.POSITIONS)
        style.setCurrentText(kit.style)
        pos.setCurrentText(kit.position)
        profiles.append((check,mode,style,pos))
        for j,control in enumerate(profiles[-1]): grid.addWidget(control,i,j)
    extras = QCheckBox('Include editable SRT and VTT files')
    extras.setChecked(True)
    body.addWidget(extras)
    branding = QCheckBox(f'Watermark   ·   {kit.mark}   /   {kit.corner}   /   {kit.opacity}% opacity')
    branding.setChecked(kit.mark!='Off')
    branding.setVisible(kit.mark!='Off')
    body.addWidget(branding)
    sequences = QCheckBox(f'Brand sequences   ·   Intro {kit.intro}   /   Outro {kit.outro}   /   {kit.motion}')
    sequences.setChecked((kit.intro,kit.outro)!=('Off','Off'))
    sequences.setVisible(sequences.isChecked())
    body.addWidget(sequences)
    view = table(body,['Video','Platforms','Length','Framing','Captions','Status'])
    status = label(body,'Choose a destination to create a new folder with videos and Deliveries.csv.','guide')
    actions = row(body)
    import qt_effects
    effects = None
    def set_effects(value):
        nonlocal effects
        effects = value
        effect_button.setText('Effects ✓' if value else 'Effects…')
    effect_button = w.button(head,'Effects…',lambda:qt_effects.show(w,box,effects,set_effects))
    import qt_music
    track = None
    def set_track(value):
        nonlocal track
        track = value
        music.setText('Montage ✓' if value and value.get('montage')!='Original picture' else 'Music ✓' if value else 'Music…')
    music = w.button(actions,'Music…',lambda:qt_music.show(w,box,track,None,set_track))
    jobs = []
    def refresh(*_):
        enabled = []
        for check,mode,style,pos in profiles:
            on = check.isChecked()
            mode.setEnabled(on)
            style.setEnabled(on)
            pos.setEnabled(on and style.currentText()!='Off')
            if on: enabled.append((check.text(),mode.currentText(),style.currentText(),pos.currentText()))
        jobs[:] = batch.plan(selections,enabled)
        count = sum(len(j.targets) for j in jobs)
        total.setText(f'{len(jobs)} VIDEOS   /   {count} DELIVERIES')
        def length(j):
            duration = sum(record.cues[i][1]-record.cues[i][0] for i in j.lines)
            try:
                seq = brand_kit.sequence(kit,duration) if sequences.isChecked() else None
            except ValueError: return 'Over 90 s'
            if seq: duration += seq['intro']+seq['outro']
            return f'{duration/1000:.2f} s'
        fill(view,[(j.stem+'.mp4',' / '.join(j.targets),
                    length(j),
                    j.framing,(j.style+' '+j.position).strip(),'Ready') for j in jobs])
        start.setEnabled(bool(jobs) and all(length(j)!='Over 90 s' for j in jobs))
    def export():
        import cut_playback,dialogue_cleanup,dialogue_edit,portrait,qt_audio_review,qt_media,qt_shorts
        folder = QFileDialog.getExistingDirectory(box,'Choose parent folder for this batch')
        if not folder: return
        packages = dict(qt_media.PACKAGES)
        if any(j.framing==batch.MODES[2] for j in jobs):
            packages['opencv-python-headless'] = portrait.VERSION
        if state.mix and (state.mix.get('ppm') or state.mix.get('profile','Off')!='Off'):
            packages['numpy'] = None
        for name,version in packages.items():
            if not qt_audio_review.install(w,box,status,name,'batch export',version): return
        evidence = dialogue_cleanup.evidence(w.directory,record.id)
        def prepare(lines):
            edit = dialogue_edit.assemble(parts,record,lines)
            rows = cut_playback.Sequence(state.bundle,edit.parts).rows
            mix = dict(state.mix,dialogue_ranges=edit.ranges) if state.mix else None
            return edit,dict(rows=rows,audio=rows,mix=mix,fades=[]),evidence
        root = batch.start(Path(folder))
        box.folder = root
        reveal.setEnabled(True)
        schedule.setEnabled(False)
        refresh()
        def notify(i,text):
            view.item(i,5).setText(text)
            view.selectRow(i)
        try:
            count,review = batch.run(root,jobs,prepare,lambda req,msg:qt_shorts.worker(box,req,msg),
                                     extras.isChecked(),notify,font=kit.font,kit=kit if branding.isChecked() else replace(kit,mark='Off'),
                                     sequences=sequences.isChecked(),music=track,effects=effects)
        except Exception:
            notify(view.currentRow(),'Stopped')
            status.setText(f'Export stopped. Check Deliveries.csv in {root}')
            raise
        schedule.setEnabled(count>0)
        prefix = 'Completed' if count==len(jobs) else 'Cancelled'
        status.setText(f'{prefix}   ·   {count} of {len(jobs)} videos saved   ·   {review} to review   ·   {root}')
    w.button(actions,'Close',box.reject)
    actions.addStretch()
    def plan():
        import qt_content_calendar
        return qt_content_calendar.show(w,box,box.folder/'Deliveries.csv')
    schedule = w.button(actions,'Plan posts…',plan)
    schedule.setEnabled(False)
    reveal = w.button(actions,'Open batch folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(box.folder))))
    reveal.setEnabled(False)
    start = w.button(actions,'Export batch…',export,'primary')
    sequences.toggled.connect(refresh)
    for check,mode,style,pos in profiles:
        check.toggled.connect(refresh)
        for c in (mode,style,pos): c.currentIndexChanged.connect(refresh)
    refresh()
    box.open()
    return box
