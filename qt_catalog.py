"""Paged archive gallery with optional isolated thumbnail decoding."""
import base64
import sys
from importlib import metadata
from html import escape
import json
from pathlib import Path

from PySide6.QtCore import Qt,QSize,QProcess,QUrl
from PySide6.QtGui import QIcon,QPixmap,QDesktopServices,QPainter
from PySide6.QtWidgets import (QAbstractItemView,QCheckBox,QFileDialog,QInputDialog,QListWidget,
                               QListWidgetItem,QListView)

import archive_index
import media_catalog as catalog
import media_ratings
import qt_media
import raw_engine
from qt_tools import combo,field,label,row,size_text
import sorter as fs


class Decoder:
    def __init__(self):
        self.proc = QProcess()
        self.proc.setStandardErrorFile(QProcess.nullDevice())

    def close(self):
        if self.proc.state()!=QProcess.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(2000)

    def __call__(self,path,uid,sig,*,portrait=False,cancel=None):
        p = self.proc
        if p.state()==QProcess.NotRunning:
            p.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'media_decoder.py')])
            if not p.waitForStarted(5000): raise RuntimeError('Could not start the media preview worker.')
        request = dict(path=str(path),uid=uid,sig=sig,thumb=not portrait,fraction=0,portrait=portrait)
        p.write(json.dumps(request).encode()+b'\n')
        if portrait:
            import duplicates
            from time import monotonic
            deadline = monotonic()+30
            while not p.canReadLine():
                duplicates.checkpoint(cancel)
                if monotonic()>deadline or p.state()==QProcess.NotRunning:
                    self.close()
                    p.readAllStandardOutput()
                    return dict(note='Portrait decoder unavailable or timed out')
                p.waitForReadyRead(150)
        while not p.canReadLine():
            if not p.waitForReadyRead(12000):
                self.close()
                p.readAllStandardOutput()
                return None
        reply = json.loads(bytes(p.readLine()))
        if portrait:
            return reply if 'note' in reply else dict(note=reply.get('error','Portrait unavailable'))
        return base64.b64decode(reply.get('data',''),validate=True)


def build(directory,root,install,previews,progress,cancel,*,indexed=None):
    if install: qt_media.prepare([],True,progress,cancel)
    decoder = Decoder() if previews else None
    try: return catalog.cache_folder(directory,root,decoder,progress,cancel,indexed=indexed)
    finally:
        if decoder: decoder.close()


def show(w):
    w.title.setText('Media catalog')
    directory = w.directory
    tools = row(w.body)
    w.button(tools,'← Archives',lambda:w.page(4))
    events = combo(tools,['All events'])
    events.setMaximumWidth(230)
    def projects():
        import qt_projects
        qt_projects.launch(w)
    w.button(tools,'Projects…',projects)
    w.button(tools,'Media cache',w.media_cache)
    tools.addStretch()
    def cache():
        folder = QFileDialog.getExistingDirectory(w,'Index media and read camera details')
        if not folder: return
        previews = w.confirm('Keep offline thumbnails?',
            'Save small local previews for photos and videos in this folder, up to 512 MiB across the catalog? '
            'Choose No to index metadata only. Existing thumbnails stay cached.')
        install = previews and not qt_media.installed()
        if install and not w.confirm('Install preview tools?',
            'Install PyAV, Pillow and pillow-heif into the private app environment from PyPI?'): return
        w.job('Cataloging media',lambda p,c:build(directory,Path(folder),install,previews,p,c),
              lambda summary:refresh(0,summary),True)
    def clear():
        if w.confirm('Clear all cached thumbnails?','Remove local catalog previews across all drives? Tags, ratings and originals stay intact.'):
            w.job('Clearing thumbnails',lambda p,c:catalog.clear(directory),lambda _:refresh(page))
    def criteria():
        def choice(c): return c.currentText() if c.currentIndex()>0 else ''
        return query.text(),choice(kind),choice(state),stars.currentIndex(),choice(flags),choice(events)
    def stacks():
        import qt_stacks
        qt_stacks.run(w,criteria())
    w.button(tools,'Visual stacks',stacks)
    def cull():
        import qt_stacks
        qt_stacks.run(w,criteria(),bursts=True,portraits=eyes.isChecked())
    w.button(tools,'Review bursts',cull)
    eyes = QCheckBox('Eye focus')
    eyes.setToolTip('Review bursts using larger previews from connected originals. Best for one frontal face.')
    tools.addWidget(eyes)
    w.button(tools,'Clear thumbnails',clear)
    w.button(tools,'Index media folder…',cache,'primary')
    filters = row(w.body)
    query = field(filters,'Search names, tags, dates, cameras or drives')
    filters.setStretchFactor(query,1)
    kind = combo(filters,['All media','Photos','Video','Audio'])
    state = combo(filters,['All drives','Online','Offline'])
    stars = combo(filters,['Any stars']+[f'{i} ★ +' for i in range(1,6)])
    flags = combo(filters,['All flags','Pick','Reject'])
    w.button(filters,'Search',lambda:refresh())
    def sheet():
        import qt_contact
        qt_contact.run(w,criteria(),lambda:refresh(page))
    contact = w.button(filters,'Contact sheet',sheet,'primary')
    def browse():
        import qt_footage
        qt_footage.run(w,selected())
    browser = w.button(filters,'Browse footage',browse,'primary')
    browser.hide()
    def videos():
        import qt_video
        qt_video.run(w,selected())
    analyze = w.button(filters,'Analyze video',videos)
    analyze.setToolTip('Choose one or more video tiles on this page.')

    grid = QListWidget()
    grid.setViewMode(QListView.IconMode)
    grid.setMovement(QListView.Static)
    grid.setResizeMode(QListView.Adjust)
    grid.setIconSize(QSize(164,105))
    grid.setGridSize(QSize(190,168))
    grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
    grid.setStyleSheet('QListWidget::item:selected {background:#353535;color:white;}')
    w.body.addWidget(grid,1)
    detail = label(w.body,'Select a file to see its saved location, capture details and tags.')
    detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
    detail.setMaximumHeight(88)
    actions = row(w.body)
    page,items = 0,[]
    def selected():
        return [items[grid.row(tile)] for tile in grid.selectedItems()]
    def describe():
        chosen = selected()
        single = len(chosen)==1
        analyze.setEnabled(bool(chosen) and all(r['kind']=='Video' for r in chosen))
        browser.setVisible(analyze.isEnabled())
        contact.setVisible(not analyze.isEnabled())
        handoff.setEnabled(bool(chosen))
        for b in (tag,event): b.setEnabled(bool(chosen))
        for b in (rate,reveal): b.setEnabled(single and bool(chosen[0]['mount']))
        raw.setEnabled(single and bool(chosen[0]['mount']) and Path(chosen[0]['rel']).suffix.lower() in raw_engine.EXTENSIONS)
        if not single:
            detail.setText(f'{len(chosen)} selected' if chosen else 'Select files to tag them or assign an event.')
            return
        r = chosen[0]
        volume = r['label'] or r['uid'][-8:]
        location = str(r['mount']/r['rel']) if r['mount'] else 'Offline · '+r['rel']
        meta = ' · '.join(filter(None,(r['camera'],r['capture'],r['evidence'],r['event'],r['tags'])))
        detail.setText(f"{volume} · {location} · {size_text(r['bytes'])}\n{meta or 'Index a media folder to add camera details and offline previews.'}")
    def edit(key):
        chosen = selected()
        if not chosen: return
        default = (chosen[0][key] or '') if len(chosen)==1 else ''
        value,ok = QInputDialog.getText(w,'Edit '+key,
            f'Replace {key} on {len(chosen)} selected file(s). Blank clears the field.'+
            (' Separate tags with commas.' if key=='tags' else ''),text=default)
        if ok:
            catalog.annotate(directory,chosen,key,value)
            refresh(page)
    def rating():
        item = selected()[0]
        value,ok = QInputDialog.getInt(w,'Rate media','Stars · 0 clears the rating',item['stars'],0,5)
        if ok:
            path = archive_index.locate(item,fs)
            r = fs.Row(path,path.parent,tuple(json.loads(item['signature'])),'','Catalog',volume=item['uid'])
            media_ratings.save(directory,r,stars=value)
            refresh(page)
    def studio():
        item = selected()[0]
        if sys.version_info<(3,11):
            raise ValueError('RAW studio requires a Python 3.11–3.14 installation.')
        try: installed = metadata.version('rawpy')==raw_engine.VERSION
        except metadata.PackageNotFoundError: installed = False
        media = qt_media.installed()
        if not (media and installed) and not w.confirm('Install RAW tools?',
                'Install rawpy, NumPy and any missing media preview tools from PyPI in the private app environment?'):
            return
        def prepare(p,c):
            if not media: qt_media.prepare([],True,p,c)
            if not installed: qt_media.install_raw(p)
            return raw_engine.pair(item)
        def launch(items):
            from qt_inspection import Inspection
            box = Inspection(w,items,studio=True)
            try: box.exec()
            finally:
                box.stop()
                box.deleteLater()
        w.job('Preparing RAW studio',prepare,launch)
    def folder():
        path = archive_index.locate(selected()[0],fs)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
    event = w.button(actions,'Set event',lambda:edit('event'))
    tag = w.button(actions,'Set tags',lambda:edit('tags'))
    rate = w.button(actions,'Rate',rating)
    reveal = w.button(actions,'Show folder',folder)
    raw = w.button(actions,'RAW studio',studio)
    raw.setToolTip('Select one online RAW file. Compare with a same-name JPEG or the default RAW rendering.')
    def editors():
        import qt_editors
        qt_editors.open_review(w,selected())
    handoff = w.button(actions,'Editor handoff',editors)
    actions.addStretch()
    prev = w.button(actions,'Previous',lambda:refresh(page-1))
    count = label(actions,'')
    nxt = w.button(actions,'Next',lambda:refresh(page+1))
    grid.itemSelectionChanged.connect(describe)
    def refresh(number=0,summary=''):
        args = (*criteria(),number)
        def draw(result):
            nonlocal page,items
            grid.clear()
            total,page,items,names = result
            events.clear()
            events.addItem('All events')
            events.addItems(names)
            if args[5] and args[5] not in names: events.addItem(args[5])
            if args[5]: events.setCurrentIndex(1+names.index(args[5]) if args[5] in names else events.count()-1)
            for r in items:
                icon = QPixmap()
                if not r['jpeg'] or not icon.loadFromData(r['jpeg'],'JPEG'):
                    icon = QPixmap(164,105)
                    icon.fill(Qt.black)
                    painter = QPainter(icon)
                    painter.setPen(Qt.white)
                    painter.drawText(icon.rect(),Qt.AlignCenter,Path(r['rel']).suffix[1:].upper())
                    painter.end()
                filename = Path(r['rel']).name
                caption = grid.fontMetrics().elidedText(filename,Qt.ElideMiddle,173)
                status = 'Online' if r['mount'] else 'Offline'
                tile = QListWidgetItem(QIcon(icon),f"{caption}\n{status}  {r['stars']} ★  {r['flag']}")
                tile.setToolTip('<pre>'+escape(r['rel'])+'</pre>')
                grid.addItem(tile)
            prev.setEnabled(page>0)
            nxt.setEnabled((page+1)*catalog.PAGE<total)
            count.setText(f'{total:,} files · Page {page+1}')
            describe()
            if not items: detail.setText('No matches. Index a media folder or clear your filters.')
            if summary: w.status.setText(summary)
        w.job('Searching media',lambda p,c:catalog.search(directory,*args),draw)
    query.returnPressed.connect(lambda:w.safe(refresh))
    for selector in (events,kind,state,stars,flags):
        selector.activated.connect(lambda _:w.safe(refresh))
    refresh()
