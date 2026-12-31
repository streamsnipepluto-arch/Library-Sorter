"""Local music selection for a single short or the current batch."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QPainter,QPixmap
from PySide6.QtWidgets import QCheckBox,QFileDialog,QLabel,QSpinBox
from qt_speakers import dialog
from qt_tools import label,panel,row
import short_music


def show(w,parent,original,rows,apply):
    box,body,head = dialog(parent,'Music')
    box.resize(min(w.width()-40,850),min(w.height()-40,620))
    label(head,'SHORTS   /   LOCAL AUDIO','eyebrow').setWordWrap(False)
    track = original
    source = row(body)
    title = label(source,'','brand')
    def choose():
        nonlocal track
        import qt_audio_review,qt_media,qt_shorts
        path = QFileDialog.getOpenFileName(box,'Choose local music','','Audio (*.wav *.mp3 *.flac *.m4a *.aac *.ogg)')[0]
        if not path: return
        for name,version in [('av',qt_media.PACKAGES['av']),('numpy',None)]:
            if not qt_audio_review.install(w,box,note,name,'music analysis',version): return
        result = qt_shorts.worker(box,dict(path=path),'Finding beats…','short_music.py')
        if result:
            track = result['track']
            offset.setValue(0)
            refresh()
    w.button(source,'Choose audio…',choose)
    section = panel(row(body))
    stats = label(section,'','brand')
    graph = QLabel()
    graph.setScaledContents(True)
    graph.setFixedHeight(94)
    graph.setMinimumWidth(240)
    section.addWidget(graph)
    legend = label(section,'','sub')
    controls = row(body)
    auto = QCheckBox('Align beats to cuts')
    auto.setChecked(track['auto'] if track else True)
    controls.addWidget(auto)
    label(controls,'Track start')
    offset = QSpinBox()
    offset.setRange(0,91999)
    offset.setSingleStep(10)
    offset.setSuffix(' ms')
    if track: offset.setValue(track['offset'])
    controls.addWidget(offset)
    label(controls,'Music gain')
    gain = QSpinBox()
    gain.setRange(-48,0)
    gain.setSuffix(' dB')
    gain.setValue(track['level'] if track else -18)
    controls.addWidget(gain)
    duck = QCheckBox('Lower music by 12 dB during timed dialogue')
    duck.setChecked(track['duck'] if track else True)
    body.addWidget(duck)
    note = label(body,'','guide')
    actions = row(body)
    def finish(value):
        apply(value)
        box.accept()
    w.button(actions,'Cancel',box.reject)
    remove = w.button(actions,'Remove music',lambda:finish(None))
    remove.setEnabled(bool(original))
    actions.addStretch()
    def settings():
        return dict(track,auto=auto.isChecked(),level=gain.value(),duck=duck.isChecked(),offset=offset.value())
    save = w.button(actions,'Apply to short' if rows else 'Apply to batch',lambda:finish(settings()),'primary')
    def refresh(*_):
        title.setText(Path(track['path']).name if track else 'Select a track you have permission to use.')
        save.setEnabled(bool(track))
        for c in (auto,gain,duck): c.setEnabled(bool(track))
        offset.setEnabled(bool(track) and not auto.isChecked())
        graph.setVisible(bool(track))
        if not track:
            stats.setText('WAV   /   MP3   /   FLAC   /   M4A   /   AAC   /   OGG')
            legend.setText('Choose a track to compare its rhythm with your edit.')
            note.setText('Checks the first 92 seconds locally. Music fades out when it ends. No looping or changes to footage.')
            return
        offset.setMaximum(track['length']-1)
        period = track['period']
        span = min(track['length'],rows[-1]['end'] if rows else 10000)
        spec = short_music.plan(settings(),rows or [dict(start=0,end=span)],[])
        start = spec['offset']
        if auto.isChecked() and offset.value()!=start:
            offset.blockSignals(True)
            offset.setValue(start)
            offset.blockSignals(False)
        tempo = f'{60000/period:.1f} BPM' if period else 'No steady beat detected'
        stats.setText(f"{tempo}    /    {track['length']/1000:g} s analyzed")
        view = QPixmap(740,94)
        view.fill(QColor('#101010'))
        p = QPainter(view)
        try:
            p.setPen(QColor('#505050'))
            p.drawLine(12,47,728,47)
            span = max(1,min(span,track['length']-start,15000))
            if period:
                p.setPen(Qt.white)
                t = (track['phase']-start)%period
                while t<span:
                    x = 12+round(716*t/span)
                    p.drawLine(x,13,x,42)
                    t += period
            p.setPen(QColor('#bbbbbb'))
            for cut in rows or []:
                if cut['start']<span:
                    x = 12+round(716*cut['start']/span)
                    p.fillRect(x,53,3,26,QColor('#bbbbbb'))
        finally: p.end()
        graph.setPixmap(view)
        legend.setText(('Beats above   /   Shot starts below' if rows else 'Source beats   /   Each edit aligns separately')+f'   ·   First {span/1000:g} s')
        msg = 'Only the music moves. Enable Listen to mix in preview to check the result.' if rows else 'This selection applies to this batch only. Check Deliveries.csv for each start time.'
        if rows and track['length']-start<rows[-1]['end']: msg += ' The track ends early and fades out.'
        if not period and auto.isChecked(): msg += ' Using the original start.'
        note.setText(msg)
    auto.toggled.connect(refresh)
    offset.valueChanged.connect(refresh)
    refresh()
    box.open()
    return box
