"""Compare fixed-duration dialogue transitions before accepting them."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox

import cut_transitions as engine
from cut_speech import stamp
from qt_speakers import dialog
from qt_tools import fill,label,row,table


def prepare(edit,state,settings):
    if 'mode' not in settings: return edit
    points = engine.joins(edit,state,settings['mode'])
    return engine.apply(edit,points,set(settings['angles']))


def review(w,parent,state,edit,settings,note):
    from qt_dialogue_edit import outputs
    mode = settings.get('mode','Auto')
    points = engine.joins(edit,state,mode)
    if not points:
        note.setText('No jump cuts. Select separated portions of the source timeline.')
        return
    box,body,head = dialog(parent,'Smooth cuts')
    box.resize(min(w.width()-40,1040),min(w.height()-40,660))
    total = label(head,'','eyebrow')
    total.setWordWrap(False)
    label(body,'Compare a join before and after smoothing. Check a camera to cover the jump with a different angle.','guide')
    controls = row(body)
    label(controls,'Audio crossfade','brand')
    choice = QComboBox()
    choice.addItems(engine.MODES)
    choice.setCurrentText(mode)
    controls.addWidget(choice)
    controls.addStretch()
    label(controls,'Fixed duration   /   Stereo   /   48 kHz','eyebrow')
    view = table(body,['Source time jump','Edit time','Fade','Alternate camera','Coverage','Use'])
    status = label(body,'','guide')
    label(body,'Coverage only means the angle has no saved quality score. Check the picture and sync. Export WAV for the final soundtrack.','guide')
    actions = row(body)
    cells = []
    def selected():
        return [j.key for j,cell in zip(points,cells) if j.clip and cell.checkState()==Qt.Checked]
    def summary(*_):
        count = len(selected())
        total.setText(f'{len(points)} JOINS    /    {count} CUTAWAYS')
        count_fades = sum(bool(j.radius) for j in points)
        status.setText(f'{count_fades} crossfades   ·   {count} angle changes   ·   '+stamp(edit.ranges[-1][1])+
                       ' total   ·   Original microphone choices stay in the mix.')
    def refresh(*_):
        keep = set(selected() if cells else settings.get('angles',[]))
        points[:] = engine.joins(edit,state,choice.currentText())
        current = max(0,view.currentRow())
        view.blockSignals(True)
        try:
            cells.clear()
            rows = []
            for point in points:
                name = state.data.names[point.clip.track] if point.clip else '—'
                detail = '—'
                if point.clip:
                    quality = f'{point.score:.0f}/100' if point.score is not None else 'Coverage only'
                    detail = f'{point.hold/1000:.2f} s · {quality}'
                rows.append([stamp(point.before)+'   →   '+stamp(point.after),stamp(point.at),
                             f'{point.radius*2} ms' if point.radius else 'Off',name,detail,''])
            fill(view,rows)
            for i,point in enumerate(points):
                cell = view.item(i,5)
                cells.append(cell)
                if point.clip:
                    cell.setFlags(cell.flags()|Qt.ItemIsUserCheckable)
                    cell.setCheckState(Qt.Checked if point.key in keep else Qt.Unchecked)
                else: cell.setFlags(Qt.NoItemFlags)
            view.selectRow(current)
        finally: view.blockSignals(False)
        summary()
    def seek(): return max(0,points[max(0,view.currentRow())].at-1000)
    def result(): return engine.apply(edit,points,set(selected()))
    original,_ = outputs(w,box,state,lambda:edit,status,seek)
    preview,_ = outputs(w,box,state,result,status,seek)
    def accept():
        # Keep separately approved B-roll decisions.
        settings.update(mode=choice.currentText(),angles=selected())
        note.setText('Transitions applied · Save the edit to keep them. Export the preview WAV for your timeline.')
        box.accept()
    w.button(actions,'Cancel',box.reject)
    actions.addStretch()
    w.button(actions,'Hard cut',original)
    w.button(actions,'Preview transitions',preview)
    w.button(actions,'Apply transitions',accept,'primary')
    choice.currentIndexChanged.connect(refresh)
    view.itemChanged.connect(summary)
    refresh()
    box.open()
    return box
