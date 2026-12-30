"""Cancellable, read-only clip analysis using an isolated decoder per source."""
import base64
import json
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QProcess,Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication,QLabel,QSizePolicy,QTreeWidget,QTreeWidgetItem,
                               QVBoxLayout,QHeaderView)

import archive_index
import duplicates
import qt_media
import sorter as fs
import video_analysis
from qt_tools import label,row,table,fill


def stamp(seconds):
    minutes,ms = divmod(round(seconds*1000),60000)
    return f'{minutes:02}:{ms//1000:02}.{ms%1000:03}'


def clip(item,progress,cancel,*,recognize=False):
    if not item['mount']: return dict(error='Offline · reconnect and reopen the catalog.')
    path = archive_index.locate(item,fs)
    proc = QProcess()
    proc.setStandardErrorFile(QProcess.nullDevice())
    proc.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'media_decoder.py')])
    try:
        if not proc.waitForStarted(5000): return dict(error='Decoder unavailable.')
        request = dict(path=str(path),uid=item['uid'],sig=json.loads(item['signature']),thumb=False,analyze=True,interactive=True,recognize=recognize)
        proc.write(json.dumps(request).encode()+b'\n')
        deadline = monotonic()+45
        while True:
            before = monotonic()
            duplicates.checkpoint(cancel)
            deadline += monotonic()-before
            if proc.canReadLine():
                response = json.loads(bytes(proc.readLine()))
                if 'progress' not in response: return response
                progress(stamp(response['progress'])+' / '+(stamp(response['duration']) if response['duration'] else '?'))
                proc.write(b'continue\n')
                deadline = monotonic()+45
            elif proc.state()==QProcess.NotRunning or monotonic()>deadline:
                return dict(error='Decoder stopped or timed out.')
            else: proc.waitForReadyRead(150)
    finally:
        if proc.state()!=QProcess.NotRunning:
            proc.kill()
            proc.waitForFinished(2000)


def run(w,items):
    if not items or any(r['kind']!='Video' for r in items): raise ValueError('Select video clips only.')
    install = not qt_media.installed()
    if install and not w.confirm('Install preview tools?',
            'Install PyAV, Pillow and pillow-heif from PyPI in the private app environment?'): return
    def work(progress,cancel):
        if install: qt_media.prepare([],True,progress,cancel)
        results = []
        for i,item in enumerate(items,1):
            duplicates.checkpoint(cancel)
            def update(value):
                progress(f'Clip {i} of {len(items)} · {Path(item["rel"]).name} · {value}')
            update('Reading video')
            try: data = clip(item,update,cancel)
            except (ValueError,OSError) as exc: data = dict(error=str(exc))
            results.append(dict(data,item=item))
        return results
    w.job('Analyzing video',work,lambda results:review(w,results),True)


def readings(scene):
    value = scene['motion']
    motion = 'Unknown' if value is None else ('Low' if value<4 else 'Moderate' if value<14 else 'High')+f' · {value:g}'
    level = scene['level']
    exposure = 'Dark' if level<45 else 'Bright' if level>210 else 'Midrange'
    return [stamp(scene['start']),stamp(scene['at']),motion,f'{exposure} · {level}/255']


def review(w,results):
    groups = video_analysis.groups(results)
    failed = [r for r in results if 'error' in r]
    box,body = w.dialog('Berserk Studios   /   Video analysis')
    box.resize(min(1160,w.width()),min(800,w.height()))
    top = row(body)
    label(top,'Video analysis','title')
    top.addStretch()
    label(top,f'Clips {len(results)} · Related groups {sum(len(g)>1 for g in groups)} · Unavailable {len(failed)}')
    line = row(body)
    body.setStretchFactor(line,1)
    tree = QTreeWidget()
    tree.setHeaderLabel('Selected footage')
    tree.setMinimumWidth(210)
    line.addWidget(tree,1)
    side = QVBoxLayout()
    line.addLayout(side,3)
    summary = label(side,'','guide')
    canvas = QLabel()
    canvas.setAlignment(Qt.AlignCenter)
    canvas.setMinimumHeight(130)
    canvas.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
    canvas.setStyleSheet('background:#060606')
    side.addWidget(canvas,2)
    detail = label(side,'')
    view = table(side,['Scene start','Frame','Motion','Exposure'],'No scene samples available.')
    view.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    view.setMinimumHeight(108)
    label(body,'Sampled at up to 4 fps. Cuts are approximate. Motion includes camera movement. '
               'Exposure uses rendered brightness. Related clips stay separate.')
    footer = row(body)
    w.button(footer,'Close',box.accept)
    footer.addStretch()
    current = None
    def copy():
        lines = [current['item']['rel'],'Approximate start\tFrame\tMotion\tExposure']
        lines.extend('\t'.join(readings(s)) for s in current['scenes'])
        QApplication.clipboard().setText('\n'.join(lines))
    def handoff():
        import qt_editors
        dialog = qt_editors.Review(w,[current['item']],box)
        dialog.editor.setCurrentText('DaVinci Resolve')
        try: dialog.exec()
        finally: dialog.deleteLater()
    def browse():
        import qt_footage
        clips = [r for r in results if r.get('scenes')]
        start = current['scenes'][max(0,view.currentRow())]['start']
        qt_footage.show(w,clips,box,next(i for i,r in enumerate(clips) if r is current),start)
    browser = w.button(footer,'Browse footage',browse)
    cues = w.button(footer,'Copy scene list',copy)
    send = w.button(footer,'Editor handoff',handoff,'primary')
    def draw():
        i = view.currentRow()
        if i<0 or not current or i>=len(current.get('scenes',())): return
        s = current['scenes'][i]
        pic = QPixmap()
        if s.get('jpeg') and pic.loadFromData(base64.b64decode(s['jpeg']),'JPEG'):
            canvas.setPixmap(pic.scaled(canvas.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        else: canvas.setText('Preview memory limit reached')
        detail.setText(f"{stamp(s['start'])} – {stamp(s['end'])} · {s['samples']} samples · "
                       f"Near black {s['black']:.1%} · Near white {s['white']:.1%}")
    nodes = {}
    def choose(node,old):
        nonlocal current
        if node is None: return
        key = node.data(0,Qt.UserRole)
        if key is None:
            if node.childCount(): tree.setCurrentItem(node.child(0))
            return
        current,reason = nodes[key]
        view.blockSignals(True)
        scenes = current.get('scenes',[])
        fill(view,[readings(s) for s in scenes])
        view.blockSignals(False)
        browser.setEnabled(bool(scenes))
        cues.setEnabled(bool(scenes))
        send.setEnabled(bool(scenes) and current['item']['flag']!='Reject')
        canvas.clear()
        detail.clear()
        if not scenes:
            summary.setText(current['item']['rel'])
            detail.setText(current['error'])
            return
        info = f"{stamp(current['duration'])} · {current['count']} scenes · {current['samples']} samples"
        if len(scenes)<current['count']: info += f' · First {len(scenes)} shown'
        summary.setText(' · '.join(filter(None,(info,reason,current.get('warning')))))
        summary.setToolTip(current['item']['rel'])
        view.selectRow(next((i for i,s in enumerate(scenes) if s['at']==current['poster']),0))
        draw()
    def add(parent,result,reason):
        name = Path(result['item']['rel']).name
        node = QTreeWidgetItem(parent,[name+(' · unavailable' if 'error' in result else '')])
        node.setToolTip(0,result['item']['rel'])
        node.setData(0,Qt.UserRole,len(nodes))
        nodes[len(nodes)] = result,reason
        return node
    first = None
    for i,group in enumerate(groups,1):
        root = QTreeWidgetItem(tree,[f'Group {i} · {len(group)} clips']) if len(group)>1 else tree
        for result,reason in group:
            node = add(root,result,reason or ('Group reference' if len(group)>1 else ''))
            if first is None: first = node
    for result in failed:
        node = add(tree,result,'')
        if first is None: first = node
    tree.expandAll()
    tree.currentItemChanged.connect(choose)
    view.currentCellChanged.connect(lambda *_:draw())
    tree.setCurrentItem(first)
    from PySide6.QtCore import QTimer
    QTimer.singleShot(0,box,draw)
    box.exec()
