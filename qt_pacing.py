"""Compare the original short against an editable proposal."""
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox
import cut_story
import dialogue_edit
from cut_speech import stamp
from qt_speakers import dialog
from qt_tools import fill,label,row,table,panel
import short_pacing as pacing


def review(w,parent,state,parts,record,original,current,framing,apply):
    from qt_dialogue_edit import outputs
    box,body,head = dialog(parent,'Pacing review')
    box.resize(min(1080,w.width()-40),min(675,w.height()-40))
    delta = label(head,'','eyebrow')
    delta.setWordWrap(False)
    beats = pacing.analyze(record,original)
    label(body,'Compare the cuts by ear. Hook and payoff times use English wording cues. Audience retention is unmeasured.','guide')
    cards = row(body)
    metrics = []
    for title in ('Length','Words / min','First hook','Payoff'):
        card = panel(cards)
        label(card,title,'eyebrow')
        metrics.append(label(card,'','brand'))
    controls = row(body)
    label(controls,'Suggestion')
    mode = QComboBox()
    mode.addItems(['Balanced','Tight'])
    controls.addWidget(mode)
    controls.addStretch()
    view = table(body,['Dialogue','Role','Length','Review','Keep'])
    fill(view,[(b.text,b.role,f'{b.duration/1000:.2f} s',b.reason,'') for b in beats])
    detail = label(body,'','guide')
    detail.setMaximumHeight(84)
    status = label(body,'')
    actions = row(body)
    def selected():
        return {i for i in range(len(beats)) if view.item(i,4).checkState()==Qt.Checked}
    def draft(): return pacing.revised(original,beats,selected())
    def build(d):
        return replace(dialogue_edit.assemble(parts,record,d.lines),framing=framing)
    def update(*_):
        keep = selected()
        before = pacing.summary(beats,set(range(len(beats))))
        after = pacing.summary(beats,keep)
        for i,(a,b) in enumerate(zip(before,after)):
            def fmt(x):
                if x is None: return '—'
                return str(x) if i==1 else f'{x/1000:.2f} s'
            metrics[i].setText(fmt(a)+'  →  '+fmt(b))
        delta.setText(f'{(before[0]-after[0])/1000:.2f} S REMOVED')
        valid = after[0]>=3000
        preview.setEnabled(valid)
        use.setEnabled(valid)
        notes = []
        if not valid: notes.append('Keep at least three seconds.')
        if after[2] is None or after[2]>3000: notes.append('Check the first three seconds for a clear hook.')
        if after[3] is None: notes.append('Check that the ending delivers the promise.')
        if after[1]>225: notes.append('Check speech clarity at this pace.')
        if any(b.role==cut_story.DEMO and i not in keep for i,b in enumerate(beats)):
            notes.append('A demonstration step is unchecked.')
        status.setText(' '.join(notes) or ('Check that the shortened version still makes sense.' if after[0]<before[0]
                       else 'All sections kept. Uncheck a section to compare a different cut.'))
        i = view.currentRow()
        if i>=0:
            start = record.cues[beats[i].lines[0]][0]
            detail.setText(f'Source {stamp(start)}    ·    '+beats[i].text)
    def choose(keep):
        view.blockSignals(True)
        try:
            for i in range(len(beats)):
                cell = view.item(i,4)
                cell.setFlags(cell.flags()|Qt.ItemIsUserCheckable)
                cell.setCheckState(Qt.Checked if i in keep else Qt.Unchecked)
        finally: view.blockSignals(False)
        update()
    def suggest(): choose(pacing.suggest(beats,mode.currentIndex()==1))
    def accept():
        apply(draft())
        box.accept()
    w.button(controls,'Suggest cuts',suggest)
    w.button(controls,'Restore original',lambda:choose(set(range(len(beats)))))
    old,_ = outputs(w,box,state,lambda:build(original),status)
    new,_ = outputs(w,box,state,lambda:build(draft()),status)
    w.button(actions,'Cancel',box.reject)
    actions.addStretch()
    w.button(actions,'Preview original',old)
    preview = w.button(actions,'Preview revision',new)
    use = w.button(actions,'Apply to draft',accept,'primary')
    view.selectRow(0)
    view.itemChanged.connect(update)
    view.itemSelectionChanged.connect(update)
    if original.lines==current.lines: suggest()
    else: choose({i for i,b in enumerate(beats) if b.lines[0] in current.lines})
    box.open()
    return box
