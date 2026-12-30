"""Choose removals, compare joins and save an independent cleanup plan."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QInputDialog
import cut_projects
import cut_speech
import dialogue_cleanup as cleanup
from qt_dialogue_edit import outputs
import qt_speakers
import qt_transitions
import qt_broll
import cut_broll
from qt_tools import label,row,table,fill
import transcript_library as library


def analyze(panel):
    from qt_transcript import worker
    import qt_audio_review,qt_media
    p = panel.preview
    folder = Path(p.w.directory)/'speech-models'/'whisper-base'
    needed = not cut_speech.ready(folder)
    info = 'This transcript needs word times. Analyze the current mix locally without replacing any captions?'
    if needed: info += ' Download Whisper Base (about 150 MB) first.'
    if not p.w.confirm('Analyze dialogue?',info): return
    for name in ('av','Pillow','pillow-heif'):
        if not qt_audio_review.install(p.w,p,panel.note,name,'media decoding',qt_media.PACKAGES[name]): return
    if not qt_audio_review.install(p.w,p,panel.note,'faster-whisper','local transcription',cut_speech.VERSION): return
    if needed and not worker(p,dict(folder=str(folder),download=True)): return
    result = worker(p,dict(folder=str(folder),rows=p.seq.rows,mix=p.mix,language=panel.record.language))
    if not result: return
    if result['missing']: raise ValueError('Reconnect missing audio before cleanup.')
    return result['timing']


def review(panel):
    p = panel.preview
    p.pause()
    w,rev,record = p.w,panel.revision,panel.record
    if record.missing: raise ValueError('Reconnect missing audio and transcribe again before cleanup.')
    state = cut_projects.load(w.directory,rev)
    parts = library.assembly(state)
    source = panel.source()
    if source!=library.key(library.Sequence(state.bundle,parts).rows,state.mix):
        raise ValueError('Save this cut and mix before reviewing dialogue.')
    timing = cleanup.evidence(w.directory,record.id) or analyze(panel)
    if not timing: return
    items = cleanup.candidates(record,timing)
    if not items:
        panel.note.setText('No matching fillers, repeats, restarts or long quiet gaps. Check corrected lines manually.')
        return
    box,body,head = qt_speakers.dialog(p,'Clean up dialogue')
    box.resize(min(w.width()-40,1100),min(w.height()-40,700))
    total = label(head,'','eyebrow')
    total.setWordWrap(False)
    label(body,'Check only the cuts you want. Compare the original and the edit at the selected line.','guide')
    tools = row(body)
    label(tools,f'{len(items)} suggestions','brand')
    tools.addStretch()
    view = table(body,['Context','Speaker','Reason','Start','Trim','Cut'])
    stamp = cut_speech.stamp
    fill(view,[(item.context,record.speakers[item.line] if item.kind!='Silence' else '—',
                item.kind,stamp(item.start),f'{(item.end-item.start)/1000:.2f} s','') for item in items])
    cells = [view.item(i,5) for i in range(len(items))]
    for cell in cells:
        cell.setFlags(cell.flags()|Qt.ItemIsUserCheckable)
        cell.setCheckState(Qt.Unchecked)
    view.selectRow(0)
    label(body,'Silence requires at least 0.8 s of quiet audio. Each gap keeps 0.16 s at both ends. Brackets mark suggested speech cuts.','guide')
    note = label(body,'','guide')
    actions = row(body)
    duration = p.seq.duration
    def checked():
        return [s for s,c in zip(items,cells) if c.checkState()==Qt.Checked]
    prefs = {}
    def hard(): return cleanup.build(parts,record,checked())
    def base(): return qt_transitions.prepare(hard(),state,prefs)
    def build(): return cut_broll.apply(state,base(),prefs.get('broll'))
    def broll(): return qt_broll.review(w,box,state,base(),prefs,note)
    def smooth(): return qt_transitions.review(w,box,state,hard(),prefs,note)
    def position():
        i = view.currentRow()
        return items[i].start if i>=0 else 0
    def join():
        at = position()
        return max(0,at-sum(s.end-s.start for s in checked() if s.end<=at)-1000)
    preview,export = outputs(w,box,state,build,note,join)
    original,_ = outputs(w,box,state,lambda:cleanup.build(parts,record,[]),note,lambda:max(0,position()-1000))
    def save():
        name,ok = QInputDialog.getText(box,'Save cleanup','New edit name',text=rev.name[:85]+' · Cleanup')
        if ok:
            build()
            cleanup.save(w.directory,rev.project,source,record,name,checked(),timing,prefs)
            note.setText('Saved · '+name.strip()+' · Reopen from Saved cleanups.')
    def change(indices):
        wanted = set(indices)
        view.blockSignals(True)
        try:
            for i,cell in enumerate(cells): cell.setCheckState(Qt.Checked if i in wanted else Qt.Unchecked)
        finally: view.blockSignals(False)
        refresh()
    def restore():
        choices = {f'#{n}   {name}   ·   {date}':checks for n,name,date,checks in cleanup.history(w.directory,record.id)}
        if not choices: return note.setText('No cleanups saved for this transcript version.')
        name,ok = QInputDialog.getItem(box,'Saved cleanups','Restore checked cuts',list(choices),0,False)
        if ok: change(cleanup.restore(choices[name],items,prefs))
    w.button(tools,'Check silence',lambda:change(i for i,s in enumerate(items)
              if s.kind=='Silence' or cells[i].checkState()==Qt.Checked))
    w.button(tools,'Clear checks',lambda:change([]))
    w.button(actions,'Close',box.reject)
    w.button(actions,'Saved cleanups…',restore)
    actions.addStretch()
    w.button(actions,'Original',original)
    buttons = [w.button(actions,'B-roll…',broll),w.button(actions,'Smooth cuts…',smooth),w.button(actions,'Preview cleanup',preview),
               w.button(actions,'Export '+state.suffix[1:].upper()+'…',export),
               w.button(actions,'Save cleanup…',save,'primary')]
    def refresh(*_):
        selected = checked()
        trimmed = sum(s.end-s.start for s in selected)
        total.setText(f'{len(selected)} CHECKED    /    {trimmed/1000:.2f} s REMOVED')
        note.setText('Keep at least part of the cut.' if trimmed>=duration else
                     f'Original   {stamp(duration)}      →      Edited   {stamp(duration-trimmed)}     ·     Source files stay unchanged.')
        for button in buttons: button.setEnabled(0<trimmed<duration)
    view.itemChanged.connect(refresh)
    refresh()
    box.open()
    return box
