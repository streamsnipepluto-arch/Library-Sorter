"""Review picture-only inserts before attaching them to an edit."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel
import base64

import cut_broll
from cut_speech import stamp
from qt_speakers import dialog
from qt_tools import fill,label,row,table
import scene_tags


def review(w,parent,state,edit,prefs,note):
    from qt_camera_angles import background
    from qt_dialogue_edit import outputs
    result = background(parent,lambda p,c:cut_broll.suggest(w.directory,state,edit,p,c))
    if result is None: return
    items,semantic = result
    source = cut_broll.fingerprint(edit)
    old = prefs.get('broll',{})
    if not items and not old:
        note.setText('No matching B-roll. Connect a drive and run Scan scenes on separate footage with relevant tags.')
        return
    box,body,head = dialog(parent,'B-roll placement')
    box.resize(min(w.width()-36,1100),min(w.height()-36,710))
    count = label(head,'','eyebrow')
    count.setWordWrap(False)
    label(body,'Review automatic placements. Uncheck any shot you want to leave out. The dialogue and timing stay unchanged.','guide')
    tools = row(body)
    label(tools,'Frame similarity, tags and filenames' if semantic else 'Scene tags and filenames','brand')
    tools.addStretch()
    view = table(body,['Dialogue','B-roll clip','Match','Edit start','Length','Use'])
    fill(view,[(edit.cues[s['line']][2],Path(s['rel']).name,s['reason'],stamp(s['start']),
                f"{(s['end']-s['start'])/1000:.2f} s",'') for s in items])
    cells = [view.item(i,5) for i in range(len(items))]
    for s,cell in zip(items,cells):
        cell.setFlags(cell.flags()|Qt.ItemIsUserCheckable)
        cell.setCheckState(Qt.Checked if not old or s in old['items'] else Qt.Unchecked)
    detail = row(body)
    image = QLabel()
    image.setFixedSize(200,112)
    image.setAlignment(Qt.AlignCenter)
    image.setStyleSheet('background:#090909')
    detail.addWidget(image)
    info = label(detail,'','guide')
    info.setTextFormat(Qt.PlainText)
    detail.setStretchFactor(info,1)
    def describe():
        i = view.currentRow()
        if i<0: return
        s = items[i]
        image.setText('No cached frame')
        try:
            revision,_,pictures = scene_tags.load(w.directory,s)
            pix = QPixmap()
            if revision==s['revision'] and pictures and pix.loadFromData(base64.b64decode(pictures[s['frame']])):
                image.setPixmap(pix.scaled(image.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        except (ValueError,IndexError,OSError): pass
        info.setText(f"{s['rel']}\nSource in   {stamp(s['trim'])}     /     Edit out   {stamp(s['end'])}\n"+
                     edit.cues[s['line']][2])
    view.itemSelectionChanged.connect(describe)
    if items: view.selectRow(0)
    status = label(body,'Applying replaces previous B-roll. Save the edit afterwards to keep it.' if old else
                    'Preview the checked shots before applying. Export WAV separately for the dialogue.','guide')
    if not items: status.setText('No current matches. Clear and apply to remove the previous inserts.')
    actions = row(body)
    def plan():
        return dict(source=source,items=[s for s,c in zip(items,cells) if c.checkState()==Qt.Checked])
    def compose(): return cut_broll.apply(state,edit,plan())
    def seek():
        i = view.currentRow()
        return max(0,items[i]['start']-600) if i>=0 else 0
    preview,_ = outputs(w,box,state,compose,status,seek)
    def accept():
        selection = plan()
        if selection['items']:
            compose()
            prefs['broll'] = selection
        else: prefs.pop('broll',None)
        note.setText(f"{len(selection['items'])} B-roll inserts · Save the edit to keep your choices.")
        box.accept()
    def check(value):
        view.blockSignals(True)
        try:
            for cell in cells: cell.setCheckState(value)
        finally: view.blockSignals(False)
        refresh()
    w.button(tools,'Check all',lambda:check(Qt.Checked))
    w.button(tools,'Clear checks',lambda:check(Qt.Unchecked))
    w.button(actions,'Cancel',box.reject)
    actions.addStretch()
    play = w.button(actions,'Preview inserts',preview)
    apply = w.button(actions,'Apply B-roll',accept,'primary')
    def refresh(*_):
        selected = plan()['items']
        duration = sum(s['end']-s['start'] for s in selected)
        count.setText(f'{len(selected)} INSERTS    /    {duration/1000:.2f} s')
        play.setEnabled(bool(selected))
        apply.setEnabled(bool(selected or old))
    view.itemChanged.connect(refresh)
    refresh()
    box.open()
    return box
