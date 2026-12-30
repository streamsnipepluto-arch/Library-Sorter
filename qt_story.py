"""Review a proposed story without changing the editor until acceptance."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox,QSpinBox
from cut_speech import stamp
import cut_story
import dialogue_edit
from qt_speakers import dialog
from qt_tools import fill,label,row,table


def review(w,parent,state,parts,record,order,prefs,apply):
    from qt_dialogue_edit import outputs
    box,body,head = dialog(parent,'Assemble story')
    box.resize(min(1120,w.width()-40),min(750,w.height()-40))
    count = label(head,'','eyebrow')
    count.setWordWrap(False)
    label(body,'Draft from the full transcript. Review the order and check which sections to keep. Linked lines move together.','guide')
    controls = row(body)
    mode = QComboBox()
    mode.addItems(['Story order','Source order'])
    controls.addWidget(mode)
    label(controls,'Target')
    limit = QSpinBox()
    limit.setRange(0,36000)
    limit.setSpecialValueText('Full length')
    limit.setSuffix(' s')
    limit.setSingleStep(15)
    controls.addWidget(limit)
    controls.addStretch()
    view = table(body,['Dialogue','Section','Speaker','Source','Length','Use'])
    detail = label(body,'','guide')
    detail.setTextFormat(Qt.PlainText)
    detail.setMaximumHeight(84)
    note = label(body,'','guide')
    actions = row(body)
    rows,chosen = [],set()
    def lines(): return cut_story.flatten(rows,chosen)
    def explain():
        i = view.currentRow()
        if not 0<=i<len(rows): return
        s = rows[i]
        text = '  /  '.join(record.cues[k][2] for k in s.lines)
        detail.setText(s.reason+'   ·   '+text)
        detail.setToolTip(text)
    def update(*_):
        active = [s for s in rows if s.lines in chosen]
        duration = sum(s.duration for s in active)
        count.setText(f'{len(active)} OF {len(rows)} SECTIONS    /    {stamp(duration)}')
        notes = []
        if limit.value() and duration>limit.value()*1000: notes.append('Manual selection exceeds target.')
        if not active: notes.append('Check a section or increase the target.')
        if record.missing: notes.append('Some source audio is missing.')
        if prefs and lines()!=order: notes.append('New order clears draft transitions and B-roll. Undo restores them.')
        elif order: notes.append('Use draft replaces the current order. Undo restores it.')
        notes.append('Review English cue matches and continuity before saving.')
        note.setText(' '.join(notes))
        preview_button.setEnabled(bool(active))
        accept_button.setEnabled(bool(active))
        explain()
    def tick(item):
        if item.column()!=5: return
        key = rows[item.row()].lines
        if item.checkState()==Qt.Checked: chosen.add(key)
        else: chosen.discard(key)
        update()
    def draw(index=0):
        view.blockSignals(True)
        try:
            data = []
            for s in rows:
                voices = dict.fromkeys(record.speakers[k] or '—' for k in s.lines)
                text = '  /  '.join(record.cues[k][2] for k in s.lines)
                data.append((text,s.role,' + '.join(voices),stamp(record.cues[s.lines[0]][0]),
                             f'{s.duration/1000:.2f} s',''))
            fill(view,data)
            for i,s in enumerate(rows):
                cell = view.item(i,5)
                cell.setFlags(cell.flags()|Qt.ItemIsUserCheckable)
                cell.setCheckState(Qt.Checked if s.lines in chosen else Qt.Unchecked)
                cell.setToolTip(s.reason)
            if rows: view.selectRow(index)
        finally: view.blockSignals(False)
        update()
    def generate():
        rows[:] = cut_story.propose(record,limit.value(),mode.currentIndex()==1)
        chosen.clear()
        chosen.update(s.lines for s in rows if s.include)
        draw()
    def move(delta):
        i = view.currentRow()
        if i<0 or not 0<=i+delta<len(rows): return
        rows.insert(i+delta,rows.pop(i))
        draw(i+delta)
    def build(): return dialogue_edit.assemble(parts,record,lines())
    def accept():
        if lines()!=order: apply(lines())
        box.accept()
    def stale(*_):
        note.setText('Choose Rebuild draft to use the new settings. Rebuilding resets manual changes.')
        preview_button.setEnabled(False)
        accept_button.setEnabled(False)
        view.setEnabled(False)
        up.setEnabled(False)
        down.setEnabled(False)
    def rebuild():
        view.setEnabled(True)
        up.setEnabled(True)
        down.setEnabled(True)
        generate()
    preview,_ = outputs(w,box,state,build,note)
    w.button(controls,'Rebuild draft',rebuild)
    up = w.button(controls,'Move up',lambda:move(-1))
    down = w.button(controls,'Move down',lambda:move(1))
    w.button(actions,'Cancel',box.reject)
    actions.addStretch()
    preview_button = w.button(actions,'Preview story',preview)
    accept_button = w.button(actions,'Use draft',accept,'primary')
    view.itemChanged.connect(tick)
    view.itemSelectionChanged.connect(explain)
    limit.valueChanged.connect(stale)
    mode.currentIndexChanged.connect(stale)
    generate()
    box.open()
    return box
