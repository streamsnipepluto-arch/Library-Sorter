"""Compare and save independently playable openings for a short."""
from dataclasses import replace
from PySide6.QtCore import Qt

import dialogue_edit
import short_hooks
from cut_speech import stamp
from qt_speakers import dialog
from qt_tools import fill,label,row,table


def review(w,parent,state,parts,record,key,draft,framing,use):
    from qt_dialogue_edit import outputs
    versions = short_hooks.propose(record,draft)
    box,body,head = dialog(parent,'Compare openings')
    box.resize(min(1080,w.width()-40),min(720,w.height()-40))
    label(head,f'{draft.duration/1000:.2f} S EACH','eyebrow').setWordWrap(False)
    label(body,'Each version moves one recorded passage to the front. Check the transition back to the original sequence.'
          if len(versions)>1 else 'No other complete opening found. Try a longer draft or restore sections in Review pacing.','guide')
    view = table(body,['Opening dialogue','Approach','Length','Source','Save'])
    fill(view,[(v.text,v.kind,f'{v.duration/1000:.2f} s',stamp(record.cues[v.lines[0]][0]),'') for v in versions])
    for i in range(len(versions)):
        cell = view.item(i,4)
        cell.setFlags(cell.flags()|Qt.ItemIsUserCheckable)
        cell.setCheckState(Qt.Unchecked)
    detail = label(body,'','brand')
    sequence = table(body,['Full sequence','Speaker','Source','Short time'])
    status = label(body,'','guide')
    actions = row(body)
    def current(): return versions[view.currentRow()]
    def build(v):
        return replace(dialogue_edit.assemble(parts,record,v.lines),framing=framing)
    def checked():
        return [v for i,v in enumerate(versions) if view.item(i,4).checkState()==Qt.Checked]
    def update(*_):
        valid = view.currentRow()>=0
        play.setEnabled(valid)
        accept.setEnabled(valid)
        save_button.setEnabled(bool(checked()))
        batch_button.setEnabled(save_button.isEnabled())
        if not valid: return
        v = current()
        detail.setText(v.note)
        edit = build(v)
        fill(sequence,[(text,speaker or '—',stamp(record.cues[i][0]),stamp(start))
                       for (start,_,text),speaker,i in zip(edit.cues,edit.speakers,v.lines)])
        status.setText('Use opening replaces the working edit and resets transitions and B-roll. Undo restores them.')
    def save():
        batch = [(v.name,list(v.lines),dict(framing=framing)) for v in checked()]
        dialogue_edit.save_batch(*key,record,parts,batch)
        for i in range(len(versions)): view.item(i,4).setCheckState(Qt.Unchecked)
        status.setText(f'Saved {len(batch)} versions. Open them from Saved edits.')
    def choose():
        use(list(current().lines),dict(framing=framing))
        box.accept()
        parent.accept()
    original,_ = outputs(w,box,state,lambda:build(versions[0]),status)
    selected,_ = outputs(w,box,state,lambda:build(current()),status)
    w.button(actions,'Close',box.reject)
    actions.addStretch()
    def batch_export():
        import qt_short_batch
        return qt_short_batch.review(w,box,state,parts,record,[(v.kind+' '+v.text,v.lines) for v in checked()],framing)
    batch_button = w.button(actions,'Batch export…',batch_export)
    w.button(actions,'Preview current',original)
    play = w.button(actions,'Preview version',selected)
    accept = w.button(actions,'Use opening',choose)
    save_button = w.button(actions,'Save versions',save,'primary')
    view.itemSelectionChanged.connect(update)
    view.itemChanged.connect(update)
    view.selectRow(int(len(versions)>1))
    update()
    box.open()
    return box
