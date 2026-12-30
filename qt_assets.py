"""Unified media library in the Qt desktop."""
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt,QSize,QUrl
from PySide6.QtGui import QDesktopServices,QIcon,QPixmap,QPainter,QColor
from PySide6.QtWidgets import QFileDialog,QListWidget,QListWidgetItem,QListView,QPlainTextEdit

import archive_index
import asset_library as library
import media_identity
import qt_catalog
import qt_collections
import smart_collections as smart
import qt_media
import qt_visual_tags
import qt_scenes
import qt_batch
import qt_semantic
from qt_tools import combo,field,label,panel,row,size_text
import sorter as fs
import volumes


def icon(item):
    thumb = QPixmap()
    if item['jpeg'] and thumb.loadFromData(item['jpeg'],'JPEG'):
        return QIcon(thumb)
    thumb = QPixmap(172,105)
    thumb.fill(QColor('#202022'))
    painter = QPainter(thumb)
    painter.setPen(QColor('#cfcfd2'))
    painter.drawText(thumb.rect(),Qt.AlignCenter,Path(item['locations'][0]['rel']).suffix[1:].upper())
    painter.end()
    return QIcon(thumb)


def show(w):
    w.title.setText('Asset library')
    directory = w.directory
    top = row(w.body)
    query = field(top,'Search files, projects, tags, cameras, drives or SHA-256')
    top.setStretchFactor(query,1)
    kind = combo(top,smart.KINDS)
    scope = combo(top,smart.SCOPES)
    w.button(top,'Search',lambda:refresh())
    w.button(top,'Find footage…',lambda:qt_semantic.open_search(w,query.text(),lambda:refresh(page)))
    w.button(top,'Batch index…',lambda:qt_batch.show(w))
    w.button(top,'Index media…',lambda:index(),'primary')
    qt_collections.install(w,query,kind,scope,lambda:refresh())
    stats = row(w.body)
    values = []
    for title in ('ASSETS','MULTIPLE LOCATIONS','OFFLINE ONLY'):
        part = panel(stats)
        part.setContentsMargins(14,8,14,8)
        label(part,title,'eyebrow')
        values.append(label(part,'—','metric'))
    body = row(w.body)
    grid = QListWidget()
    grid.setViewMode(QListView.IconMode)
    grid.setMovement(QListView.Static)
    grid.setResizeMode(QListView.Adjust)
    grid.setIconSize(QSize(172,105))
    grid.setGridSize(QSize(190,161))
    grid.setStyleSheet('QListWidget::item:selected {background:#353535;color:white;}')
    body.addWidget(grid,5)
    inspector = panel(body,3)
    title = label(inspector,'Select an asset','brand')
    paths = combo(inspector,[])
    paths.setMinimumContentsLength(12)
    paths.setSizeAdjustPolicy(paths.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    info = QPlainTextEdit()
    info.setReadOnly(True)
    inspector.addWidget(info,1)
    controls = row(inspector)
    reveal = w.button(controls,'Show folder',lambda:folder())
    verify = w.button(controls,'Verify copies',lambda:check(),'primary')
    scenes = w.button(controls,'Scan scenes…',lambda:qt_scenes.open_clip(
        w,current()['locations'][paths.currentIndex()],query.text(),lambda:refresh(page)))
    scenes.hide()
    bottom = row(w.body)
    w.button(bottom,'Auto-tag…',lambda:qt_visual_tags.start(w,lambda msg:refresh(0,msg)))
    review = w.button(bottom,'Review tags…',lambda:qt_visual_tags.edit(
        w,current()['locations'][paths.currentIndex()],lambda:refresh(page)))
    review.setEnabled(False)
    w.button(bottom,'Media catalog',lambda:w.page(4,catalog=True))
    w.button(bottom,'Archives',lambda:w.page(4))
    bottom.addStretch()
    prev = w.button(bottom,'Previous',lambda:refresh(page-1))
    position = label(bottom,'')
    nxt = w.button(bottom,'Next',lambda:refresh(page+1))
    page,items = 0,[]

    def current():
        return items[grid.currentRow()] if 0<=grid.currentRow()<len(items) else None

    def describe():
        item = current()
        index = paths.currentIndex()
        if not item or index<0:
            scenes.hide()
            review.setEnabled(False)
            reveal.setEnabled(False)
            info.clear()
            return
        loc = item['locations'][index]
        scenes.setVisible(loc['kind']=='Video')
        scenes.setText('View scenes…' if loc['scenes'] is not None else 'Scan scenes…')
        scenes.setEnabled(loc['scenes'] is not None or bool(loc['mount'] and not loc['historic']))
        review.setEnabled(bool(loc['predictions']))
        reveal.setEnabled(bool(loc['mount']))
        filename = Path(loc['rel']).name
        title.setText(title.fontMetrics().elidedText(filename,Qt.ElideMiddle,255))
        title.setToolTip(escape(filename))
        projects = sorted({p for r in item['locations'] for p in (r['projects'] or '').splitlines()})
        lines = [loc['kind']+' · '+size_text(loc['bytes']),loc['rel'],loc['label'] or loc['uid']]
        if loc['scenes'] is not None:
            lines.append('Video scenes · '+(loc['scenes'].replace(',',', ') or 'No visible suggestions'))
        if loc['predictions'] is not None:
            lines.append('Visual suggestions · '+(loc['suggested'] or ('All hidden' if loc['predictions'] else 'No strong match')))
            if loc['kind']=='Video': lines.append('Preview tags use the opening frame')
        if loc['stars'] or loc['flag']: lines.append(f"{loc['stars']} ★  {loc['flag']}")
        for key in ('capture','camera','event','tags'):
            if loc[key]: lines.append(key.title()+' · '+loc[key])
        lines.extend(['','PROJECTS',*projects] if projects else ['','No linked project revisions'])
        lines.extend(['','SAVED LOCATIONS'])
        for r in item['locations']:
            state = 'Drive online' if r['mount'] else 'Offline'
            if r['historic']: state += ' · revision reference'
            lines.append(f"{state} · {r['label'] or r['uid'][-8:]} · {r['rel']}")
        lines.extend(['','COPY HISTORY · LATEST 50'])
        lines.extend(f'{batch} · {state} · {rel}' for batch,state,rel in item['events'])
        if not item['events']: lines.append('No matching transfer receipts')
        lines.extend(['','SHA-256',loc['digest'] or 'Not measured · verify or index this folder',
                      '','Saved locations do not prove backup coverage. Verify connected copies.'])
        info.setPlainText('\n'.join(lines))

    def select():
        item = current()
        paths.blockSignals(True)
        paths.clear()
        if item:
            for r in item['locations']:
                paths.addItem(('Scenes · ' if r['scenes'] is not None else '')+f"{r['label'] or r['uid'][-8:]} · {Path(r['rel']).name}")
            wanted = qt_scenes.requested(query.text())
            for i,r in enumerate(item['locations']):
                if r['scenes'] is not None and (wanted.intersection(r['scenes'].split(',')) or scope.currentText()=='Scene scans'):
                    paths.setCurrentIndex(i)
                    break
        else: title.setText('No matching assets')
        paths.blockSignals(False)
        verify.setEnabled(bool(item and any(r['mount'] for r in item['locations'])))
        describe()

    def folder():
        r = current()['locations'][paths.currentIndex()]
        path = archive_index.locate(r,fs)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def check():
        item = current()
        def complete(text):
            w.report('Asset copy verification',text)
            refresh(page)
        w.job('Verifying asset copies',lambda p,c:library.verify(directory,item,p,c),complete,True,verification=True)

    def index():
        folder = QFileDialog.getExistingDirectory(w,'Index a media folder')
        if not folder: return
        root = Path(folder)
        expected = volumes.key(root)
        if not w.confirm('Index full media content?',
                'Read supported media to group exact copies, including files in subfolders? '
                'Large folders can take hours. Metadata and fingerprints stay local.'): return
        previews = w.confirm('Save offline previews?','Cache small photo and video thumbnails locally?')
        install = previews and not qt_media.installed()
        if install and not w.confirm('Install preview tools?','Install media dependencies into the private app environment?'): return
        def build(p,c):
            indexed = (*expected,fs.folder_id(root))
            result = media_identity.index(directory,root,expected,p,c)
            if volumes.key(root)!=expected: raise ValueError('Drive changed. Index again.')
            return result+' · '+qt_catalog.build(directory,root,install,previews,p,c,indexed=indexed)
        w.job('Indexing asset library',build,lambda summary:refresh(0,summary),True)

    def refresh(number=0,summary=''):
        args = query.text(),kind.currentText() if kind.currentIndex() else '',scope.currentText(),number
        def draw(result):
            nonlocal items,page,summary
            grid.blockSignals(True)
            grid.clear()
            total,multiple,offline,page,items = result
            for metric,n in zip(values,(total,multiple,offline)): metric.setText(f'{n:,}')
            for item in items:
                rows = item['locations']
                name = Path(rows[0]['rel']).name
                caption = grid.fontMetrics().elidedText(name,Qt.ElideMiddle,174)
                status = 'Online' if any(r['mount'] for r in rows) else 'Offline'
                count = sum(not r['historic'] for r in rows)
                count_text = f'{count} locations' if count>1 else rows[0]['kind']
                tile = QListWidgetItem(icon(item),caption+'\n'+status+' · '+count_text)
                tile.setToolTip(escape(name))
                grid.addItem(tile)
            grid.blockSignals(False)
            if items: grid.setCurrentRow(0)
            else: select()
            prev.setEnabled(page>0)
            nxt.setEnabled((page+1)*library.PAGE<total)
            position.setText(f'Page {page+1} / {max(1,(total+library.PAGE-1)//library.PAGE)}')
            if not summary and args[2]=='Backup review':
                summary = 'Fewer than two indexed volumes online. Verify copies to check physical disks.'
            elif not summary and args[2]=='Outside projects':
                summary = 'No link to a saved production revision. Editing history in other apps is unknown.'
            w.status.setText(summary or ('Online indicates drive presence. Select a location to inspect its metadata.'
                            if items else 'Index a media folder or clear the filters to find assets.'))
        w.job('Searching asset library',lambda p,c:library.search(directory,*args,stop=c),draw,True)

    grid.currentRowChanged.connect(select)
    paths.currentIndexChanged.connect(describe)
    query.returnPressed.connect(lambda:w.safe(refresh))
    for selector in (kind,scope): selector.activated.connect(lambda _:w.safe(refresh))
    refresh()
