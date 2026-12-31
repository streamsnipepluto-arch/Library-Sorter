"""Build and reopen a dialogue sequence without changing the source cut."""
from pathlib import Path
from PySide6.QtWidgets import QComboBox,QFileDialog,QInputDialog,QLineEdit

import cut_projects
from cut_speech import stamp
import dialogue_edit
import nle_export
import qt_speakers
import qt_story
import qt_shorts
from dataclasses import replace
import qt_transitions
import qt_broll
import cut_broll
from qt_tools import fill,label,row,table
import rough_cut
import transcript_library as library


def editor(panel):
    p = panel.preview
    p.pause()
    return saved_editor(p.w,p,panel.revision,panel.source(),panel.record)


def saved_editor(w,parent,rev,source,record,create_shorts=False):
    state = cut_projects.load(w.directory,rev)
    parts = library.assembly(state)
    if source!=library.key(library.Sequence(state.bundle,parts).rows,state.mix):
        raise ValueError('Save the current cut and mix before editing dialogue.')
    key = w.directory,rev.project,source
    box,body,head = qt_speakers.dialog(parent,'Edit by text')
    box.resize(min(1100,w.width()-40),min(760,w.height()-40))
    total = label(head,'','eyebrow')
    total.setWordWrap(False)
    label(body,'Find lines and add them in playback order. Each cut starts and ends at the caption boundaries.','guide')
    controls = row(body)
    search = QLineEdit()
    search.setPlaceholderText('Find dialogue')
    search.setClearButtonEnabled(True)
    controls.addWidget(search,1)
    speaker = QComboBox()
    speaker.addItem('All speakers',None)
    for name in sorted(set(record.speakers)):
        speaker.addItem(name or 'Unlabelled',name)
    controls.addWidget(speaker)
    source_view = table(body,['Source dialogue','Speaker','Start','Length','In edit'])
    order,visible,undo = [],[],[]
    def filter_rows(*_):
        q = library.normalize(search.text())
        who = speaker.currentData()
        visible[:] = [i for i,(_,_,text) in enumerate(record.cues)
                      if (who is None or record.speakers[i]==who) and q in library.normalize(text)]
        chosen = set(order)
        fill(source_view,[(record.cues[i][2],record.speakers[i] or '—',stamp(record.cues[i][0]),
                           stamp(record.cues[i][1]-record.cues[i][0]),'Yes' if i in chosen else '—')
                          for i in visible])
        if visible: source_view.selectRow(0)
        bulk.setText(f'Add results ({len(visible)})')
    def change(new,index,options=None):
        if new==order and (options is None or options==prefs): return
        undo.append((order.copy(),prefs.copy()))
        if options is not None:
            prefs.clear()
            prefs.update(options)
        del undo[:-50]
        order[:] = new
        refresh(index)
    def add(all_rows=False):
        i = source_view.currentRow()
        if not all_rows and i<0: return
        chosen = set(order)
        items = visible if all_rows else [visible[i]]
        change(order+[j for j in items if j not in chosen],len(order))
        if not all_rows and i>=0: source_view.selectRow(min(i+1,len(visible)-1))
    w.button(controls,'Add line',add)
    bulk = w.button(controls,'Add results',lambda:add(True))
    source_view.cellDoubleClicked.connect(lambda *_:add())
    search.textChanged.connect(filter_rows)
    speaker.currentIndexChanged.connect(filter_rows)
    tools = row(body)
    label(tools,'Playback order','brand')
    tools.addStretch()
    def move(step):
        i = sequence.currentRow()
        if not 0<=i<len(order): return
        new = order.copy()
        if step is None: new.pop(i)
        elif 0<=i+step<len(order): new.insert(i+step,new.pop(i))
        else: return
        change(new,i+(step or 0))
    def revert():
        if undo:
            prior,options = undo.pop()
            order[:] = prior
            prefs.clear()
            prefs.update(options)
            refresh(0)
    def story():
        return qt_story.review(w,box,state,parts,record,order,prefs,lambda new:change(new,0,{}))
    def shorts():
        return qt_shorts.review(w,box,state,parts,record,key,lambda new,opts:change(new,0,opts))
    w.button(tools,'Create shorts…',shorts)
    w.button(tools,'Assemble story…',story,'primary')
    w.button(tools,'Move up',lambda:move(-1))
    w.button(tools,'Move down',lambda:move(1))
    w.button(tools,'Remove line',lambda:move(None))
    undo_btn = w.button(tools,'Undo',revert)
    sequence = table(body,['Selected dialogue','Speaker','Source','New start'],'Add a line or double-click it above.')
    note = label(body,'','guide')
    actions = row(body)
    prefs = {}
    def hard():
        return replace(dialogue_edit.assemble(parts,record,order),framing=prefs.get('framing','Original'))
    def base(): return qt_transitions.prepare(hard(),state,prefs)
    def build(): return cut_broll.apply(state,base(),prefs.get('broll'))
    def broll(): return qt_broll.review(w,box,state,base(),prefs,note)
    def smooth(): return qt_transitions.review(w,box,state,hard(),prefs,note)
    def save():
        name,ok = QInputDialog.getText(box,'Save dialogue edit','New edit name',text=rev.name[:85]+' · Dialogue')
        if ok:
            build()
            dialogue_edit.save(*key,record,parts,name,order,prefs)
            note.setText('Saved locally · '+name.strip()+' · Reopen with Saved edits.')
    def restore():
        versions = dialogue_edit.history(*key)
        if not versions: return note.setText('No saved dialogue edits for this cut and mix.')
        choices = {f'#{n}   {name}   ·   {date}   ·   Transcript {t}':n for n,name,t,date in versions}
        name,ok = QInputDialog.getItem(box,'Saved edits','Load line order with current wording',list(choices),0,False)
        if ok:
            options = {}
            change(dialogue_edit.load(*key,choices[name],record,options),0,options)
    preview,export = outputs(w,box,state,build,note)
    w.button(actions,'Close',box.reject)
    w.button(actions,'Saved edits…',restore)
    actions.addStretch()
    buttons = [w.button(actions,'B-roll…',broll),w.button(actions,'Smooth cuts…',smooth),w.button(actions,'Preview edit',preview),
               w.button(actions,'Export '+state.suffix[1:].upper()+'…',export),
               w.button(actions,'Save edit…',save,'primary')]
    def refresh(index):
        filter_rows()
        edit = base() if order else None
        duration = edit.cues[-1][1] if edit else 0
        total.setText(f'{len(order)} LINES    /    '+stamp(duration))
        fill(sequence,[(record.cues[i][2],record.speakers[i] or '—',stamp(record.cues[i][0]),
                        stamp(edit.cues[j][0])) for j,i in enumerate(order)])
        if order: sequence.selectRow(min(index,len(order)-1))
        for button in buttons: button.setEnabled(bool(order))
        undo_btn.setEnabled(bool(undo))
        gaps = sum(part.end-part.start for part in edit.parts if not part.clip) if edit else 0
        note.setText((f'Picture gaps · {stamp(gaps)}. Check the preview. ' if gaps else '')+
                     ('Source audio was incomplete. ' if record.missing else '')+
                     'Saving creates a separate edit. Original media and captions stay unchanged.')
    refresh(0)
    box.open()
    if create_shorts: w.safe(shorts)
    return box


def outputs(w,box,state,build,note,seek=None):
    def preview():
        from qt_cut_playback import Preview
        edit = build()
        mix = dict(state.mix,dialogue_ranges=edit.ranges) if state.mix else None
        viewer = Preview(w,box,edit.picture_bundle or state.bundle,edit.parts,0,mix,edit=edit)
        if seek: viewer.seek(seek())
        viewer.open()
        return viewer
    def export():
        import qt_audio_review,qt_media
        from qt_camera_angles import background
        edit = build()
        for name in ('av','Pillow'):
            if not qt_audio_review.install(w,box,note,name,'rough cut',qt_media.PACKAGES[name]): return
        ext = state.suffix
        path,_ = QFileDialog.getSaveFileName(box,'Export timeline','Dialogue'+ext,
                    f'Timeline (*{ext})',options=QFileDialog.DontConfirmOverwrite)
        if not path: return
        if not path.lower().endswith(ext): path += ext
        data = background(box,lambda progress,cancel:rough_cut.prepare(
            edit.picture_bundle or state.bundle,edit.parts,nle_export.RATES[state.fps],ext,progress,cancel))
        if data is None: return
        rough_cut.write(Path(path),data)
        note.setText('Timeline saved · '+path+(' · Export WAV separately from Preview.' if state.mix or edit.fades or edit.audio_parts else ''))
    return preview,export
