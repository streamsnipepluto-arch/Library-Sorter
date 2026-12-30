"""Review speaker suggestions before labelling captions or storing voice references."""
from collections import Counter
from pathlib import Path

from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog,QInputDialog,QLabel,QListWidget,QVBoxLayout
import berserk_brand as brand
import cut_speech
import qt_audio_review
import qt_media
import speaker_groups as voices
from qt_tools import fill,label,row,table


def analyze(panel):
    from qt_transcript import worker
    p = panel.preview
    p.pause()
    folder = Path(p.w.directory)/'speech-models'/'wespeaker'
    needed = not voices.ready(folder)
    if needed and not p.w.confirm('Set up local speaker grouping?',
        'Download WeSpeaker ResNet34-LM (27 MB) from Hugging Face? Audio stays local. '
        'Voice profiles are saved only when you choose to create one.'):
        return
    for package in ('av','Pillow','pillow-heif'):
        if not qt_audio_review.install(p.w,p,panel.note,package,'media decoding',qt_media.PACKAGES[package]): return
    if not qt_audio_review.install(p.w,p,panel.note,'faster-whisper','speech tools',cut_speech.VERSION): return
    if needed and not worker(p,dict(voices=True,download=True,folder=str(folder))): return
    result = worker(p,dict(voices=True,folder=str(folder),rows=p.seq.rows,mix=p.mix,
                           times=[[a,b] for a,b,_ in panel.cues]))
    if result is None: return
    if not any(result['groups']):
        panel.note.setText('No clear voice samples. Check the recordings or label lines with Edit line.')
        return
    review(panel,result)


def dialog(parent,title):
    box = QDialog(parent)
    box.setWindowTitle('Berserk Studios   /   '+title)
    box.finished.connect(box.deleteLater)
    body = QVBoxLayout(box)
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(12)
    head = row(body)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(46,46,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    head.addWidget(logo)
    label(head,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
    head.addSpacing(14)
    label(head,title,'title')
    head.addStretch()
    return box,body,head


def manage(p):
    p.pause()
    box,body,_ = dialog(p,'Voice profiles')
    box.resize(650,420)
    label(body,'Local reference vectors only. Removing a profile stops future suggestions. '
               'Existing transcript labels and exported subtitles stay unchanged.','guide')
    view = QListWidget()
    body.addWidget(view)
    actions = row(body)
    p.w.button(actions,'Close',box.reject)
    actions.addStretch()
    def refresh():
        view.clear()
        view.addItems(list(voices.profiles(p.w.directory)))
        remove.setEnabled(bool(view.count()))
        if view.count(): view.setCurrentRow(0)
        else: view.addItem('No profiles saved. Use Group speakers to create one.')
    def forget():
        name = view.currentItem().text()
        if p.w.confirm('Remove profile?',f'Delete the local voice reference for {name}?'):
            voices.remove(p.w.directory,name)
            refresh()
    remove = p.w.button(actions,'Remove profile…',forget)
    refresh()
    box.open()
    return box


def review(panel,result):
    p = panel.preview
    w = p.w
    groups,vectors = result['groups'],result['vectors']
    counts = Counter(k for k in groups if k)
    stored = voices.profiles(w.directory)
    examples = {k:[] for k in counts}
    for k,v in zip(groups,vectors):
        if k: examples[k].append(v)
    suggested = {k:voices.suggest(examples[k],stored) for k in counts}
    names = {k:f'Speaker {k}' for k in counts}
    box,body,head = dialog(p,'Review speakers')
    box.resize(min(1100,w.width()-36),min(690,w.height()-36))
    label(head,f'{len(counts)} GROUPS   /   {len(groups)} LINES','eyebrow').setWordWrap(False)
    intro = 'Select a line to listen or name its group. Check the lines to label. Existing labels stay unchanged.'
    if result.get('missing'): intro += ' Some camera sound was unavailable.'
    label(body,intro,'guide')
    view = table(body,['Dialogue','Start','Group','Label','Profile hint','Review','Use'])
    rows = []
    for (a,b,text),k,old in zip(panel.cues,groups,panel.speakers):
        state = 'Labelled' if old else 'Uncertain' if not k else 'Single line' if counts[k]<2 else 'Suggested'
        rows.append((text,cut_speech.stamp(a),k or '—',old or names.get(k,'—'),suggested.get(k) or '—',state,''))
    fill(view,rows)
    for i,k in enumerate(groups):
        item = view.item(i,6)
        if k:
            item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
        else: item.setFlags(Qt.NoItemFlags)
    status = label(body,'Profile hints need confirmation. For short or mixed lines use Edit line in the transcript.')
    controls = row(body)
    actions = row(body)
    timer = QTimer(box)
    timer.setInterval(25)
    stop_at = 0
    original = p.sound.isChecked(),p.bypass.isChecked(),p.pos
    def stop():
        timer.stop()
        p.pause()
    def listen():
        nonlocal stop_at
        i = view.currentRow()
        if i<0: return
        stop()
        a,stop_at,_ = panel.cues[i]
        p.seek(a)
        p.bypass.setChecked(False)
        p.sound.setChecked(True)
        if not p.sound.isChecked(): return
        p.toggle()
        timer.start()
    timer.timeout.connect(lambda:stop() if p.pos>=stop_at or not p.timer.isActive() else None)
    def finish(*_):
        stop()
        p.sound.setChecked(original[0])
        p.bypass.setChecked(original[1])
        if p.pos!=original[2]: p.seek(original[2])
    box.finished.connect(finish)
    def selected():
        i = view.currentRow()
        if i<0 or not groups[i]: raise ValueError('Select a numbered speaker group.')
        return groups[i]
    def rename():
        k = selected()
        name,ok = QInputDialog.getText(box,'Name group','Label for unlabelled lines',text=suggested[k] or names[k])
        if not ok: return
        name = name.strip()
        if not name.isprintable() or not 1<=len(name)<=80: raise ValueError('Enter a short name.')
        names[k] = name
        for i,g in enumerate(groups):
            if g==k and not panel.speakers[i]: view.item(i,3).setText(name)
    def check_group():
        k = selected()
        for i,g in enumerate(groups):
            if g==k: view.item(i,6).setCheckState(Qt.Checked)
    def checked(i):
        return not panel.speakers[i] and groups[i] and view.item(i,6).checkState()==Qt.Checked
    def enroll():
        k = selected()
        indices = [i for i,g in enumerate(groups) if g==k and view.item(i,6).checkState()==Qt.Checked]
        if len(indices)<2: raise ValueError('Check two or more clear lines from this group first.')
        name,ok = QInputDialog.getText(box,'Save voice profile','Profile name',text=names[k])
        if ok and w.confirm('Save a reusable voice profile?',
                f'Use {len(indices)} checked lines in group {k} for {name.strip()}? Only save with permission. '
                'A voice vector and name stay on this computer for future projects. This saves immediately.'):
            voices.enroll(w.directory,name,[vectors[i] for i in indices])
            status.setText('Profile saved locally. Manage it under Voice profiles.')
    def apply():
        labels = [names[k] if checked(i) else panel.speakers[i] for i,k in enumerate(groups)]
        if labels==panel.speakers:
            status.setText('Check at least one unlabelled line.')
            return
        panel.persist(panel.cues,labels,panel.record.language,panel.record.missing)
        box.accept()
    w.button(controls,'Listen',listen)
    w.button(controls,'Stop',stop)
    w.button(controls,'Name group…',rename)
    w.button(controls,'Check group',check_group)
    w.button(controls,'Clear checks',lambda:[view.item(i,6).setCheckState(Qt.Unchecked)
                                             for i in range(len(groups)) if groups[i]])
    controls.addStretch()
    w.button(controls,'Save voice profile…',enroll)
    w.button(actions,'Cancel',box.reject)
    actions.addStretch()
    w.button(actions,'Apply checked labels',apply,'primary')
    view.selectRow(0)
    box.open()
    return box
