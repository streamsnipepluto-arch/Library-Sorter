"""Photo review and explicit clipboard handoff. No transfer or cleanup operations."""
from html import escape
import json
from pathlib import Path

from PySide6.QtCore import Qt,QSize,QUrl,QMimeData
from PySide6.QtGui import QIcon,QPixmap,QShortcut
from PySide6.QtWidgets import (QAbstractItemView,QApplication,QDialog,QListView,QListWidget,
                               QListWidgetItem,QVBoxLayout,QProgressDialog)

import archive_index
import duplicates
import media_catalog as catalog
import media_ratings
import sorter as fs
from qt_tools import row,label,combo,size_text


def run(w,criteria,refresh):
    query,kind,*rest = criteria
    if kind and kind!='Photos': raise ValueError('Choose Photos or All media for a contact sheet.')
    def load(progress,cancel):
        def collect(rows):
            items = []
            for item in rows:
                duplicates.checkpoint(cancel)
                if len(items)%500==0: progress(f'Loading contact sheet · {len(items):,} photos')
                items.append(item)
            return items
        return catalog.search(w.directory,query,'Photos',*rest,consume=collect,sheet=True)
    def review(items):
        if not items:
            w.report('Contact sheet','No photos match. Check your filters or index a media folder.')
            return
        box = Sheet(w,items)
        try: box.exec()
        finally:
            box.deleteLater()
            refresh()
    w.job('Building contact sheet',load,review,True)


def mark(directory,item,**changes):
    path = archive_index.locate(item,fs)
    entry = fs.Row(path,path.parent,tuple(json.loads(item['signature'])),'','Catalog',volume=item['uid'])
    item['stars'],item['flag'] = media_ratings.save(directory,entry,**changes)


def references(items,step):
    urls = []
    for i,item in enumerate(items):
        if not step(i): return None
        if item['flag']=='Reject': raise ValueError('Remove rejected photos before handoff.')
        path = archive_index.locate(item,fs)
        urls.append(QUrl.fromLocalFile(str(path)))
    if not urls or not step(len(urls)): return None
    data = QMimeData()
    data.setUrls(urls)
    data.setText('\n'.join(url.toLocalFile() for url in urls))
    return data


class Sheet(QDialog):
    def __init__(self,w,items):
        super().__init__(w)
        self.w,self.items = w,items
        self.page = 0
        self.selected = {}
        self.history = []
        self.setWindowTitle('Berserk Studios   /   Contact sheet')
        self.resize(min(1240,w.width()),min(820,w.height()))
        body = QVBoxLayout(self)
        top = row(body)
        label(top,'Contact sheet','title')
        self.count = label(top,'')
        top.addStretch()
        self.density = combo(top,['Compact','Standard','Large'])
        self.density.setCurrentIndex(1)
        self.prev = w.button(top,'Previous',lambda:self.show_page(self.page-1))
        self.nxt = w.button(top,'Next',lambda:self.show_page(self.page+1))
        w.button(top,'Close',self.accept)
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setMovement(QListView.Static)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setSelectionMode(QAbstractItemView.SingleSelection)
        self.grid.setStyleSheet('QListWidget{background:#080808} QListWidget::item{border:1px solid #252525} '
                                'QListWidget::item:selected{background:#292929;color:white;border:1px solid white}')
        body.addWidget(self.grid,1)
        self.detail = label(body,'','guide')
        self.detail.setMaximumHeight(70)
        marks = row(body)
        self.markers = []
        for name,flag in [('Pick · P','Pick'),('Reject · X','Reject'),('Unflag · U','')]:
            self.markers.append(w.button(marks,name,lambda f=flag:self.rate(flag=f)))
        label(marks,'Stars')
        for n in range(6):
            b = w.button(marks,str(n),lambda v=n:self.rate(stars=v))
            b.setFixedWidth(40)
            self.markers.append(b)
        marks.addStretch()
        self.undo = w.button(marks,'Undo rating',self.restore)
        actions = row(body)
        self.toggle = w.button(actions,'Add · Space',self.stage)
        w.button(actions,'Add all picks',self.picks)
        self.list_button = w.button(actions,'Review list',self.review_list)
        self.clear = w.button(actions,'Clear list',self.reset)
        self.compare = w.button(actions,'Compare two',self.pair)
        actions.addStretch()
        self.total = label(actions,'')
        self.copy = w.button(actions,'Copy file references',self.handoff)
        def editors():
            import qt_editors
            qt_editors.open_review(w,list(self.selected.values()),self)
        self.editors = w.button(top,'Editor handoff',editors,'primary')
        self.note = label(body,'Arrows navigate · Space adds or removes a photo · Ratings save locally. The list clears on close.')
        for b in self.findChildren(type(self.copy)): b.setAutoDefault(False)
        for key,b in zip(['P','X','U']+list('012345'),self.markers):
            QShortcut(key,self,activated=b.click)
        for key,b in [('Space',self.toggle),('Ctrl+Z',self.undo),('PgDown',self.nxt),('PgUp',self.prev)]:
            QShortcut(key,self,activated=b.click)
        self.grid.currentRowChanged.connect(self.describe)
        self.grid.itemDoubleClicked.connect(lambda _:self.toggle.click())
        self.density.activated.connect(lambda _:w.safe(lambda:self.show_page(self.page,self.grid.currentRow())))
        self.show_page(0)

    def show_page(self,page,index=0):
        self.page = page
        start = page*catalog.PAGE
        self.visible = self.items[start:start+catalog.PAGE]
        previews = catalog.previews(self.w.directory,self.visible)
        self.grid.clear()
        width,height = [(146,92),(192,124),(274,180)][self.density.currentIndex()]
        self.grid.setIconSize(QSize(width-10,height))
        self.grid.setGridSize(QSize(width,height+60))
        for item,data in zip(self.visible,previews):
            pic = QPixmap()
            if not data or not pic.loadFromData(data,'JPEG'):
                pic = QPixmap(width-10,height)
                pic.fill(Qt.black)
                item['missing_preview'] = True
            else:
                pic = pic.scaled(width-10,height,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            icon = QIcon(pic)
            icon.addPixmap(pic,QIcon.Selected)
            tile = QListWidgetItem(icon,'')
            tile.setToolTip('<pre>'+escape(item['rel'])+'</pre>')
            self.grid.addItem(tile)
        self.prev.setEnabled(page>0)
        self.nxt.setEnabled(start+len(self.visible)<len(self.items))
        self.count.setText(f'{len(self.items):,} photos · Page {page+1} of {(len(self.items)-1)//catalog.PAGE+1}')
        self.grid.setCurrentRow(index)
        self.grid.setFocus()
        self.redraw()

    def redraw(self):
        for i,item in enumerate(self.visible):
            name = self.grid.fontMetrics().elidedText(Path(item['rel']).name,Qt.ElideMiddle,self.grid.gridSize().width()-14)
            state = '✓ ' if catalog.identity(item) in self.selected else ''
            if not item['mount']: state += 'Offline '
            self.grid.item(i).setText(f"{name}\n{state}{item['stars']} ★ {item['flag']}")
        self.total.setText(f'{len(self.selected):,} listed · {size_text(sum(x["bytes"] for x in self.selected.values()))}')
        self.undo.setEnabled(bool(self.history))
        self.list_button.setEnabled(bool(self.selected))
        self.clear.setEnabled(bool(self.selected))
        self.compare.setEnabled(len(self.selected)==2)
        self.editors.setEnabled(bool(self.selected))
        self.copy.setEnabled(bool(self.selected) and all(x['mount'] for x in self.selected.values()))
        self.copy.setToolTip('Reconnect offline drives and reopen the sheet.' if self.selected and not self.copy.isEnabled()
                             else 'Copy file links and paths for compatible editors. No files are created.')
        self.describe()

    def current(self):
        return self.visible[self.grid.currentRow()]

    def describe(self):
        if self.grid.currentRow()<0: return
        item = self.current()
        for b in self.markers: b.setEnabled(bool(item['mount']))
        self.toggle.setEnabled(item['flag']!='Reject')
        self.toggle.setText('Remove · Space' if catalog.identity(item) in self.selected else 'Add · Space')
        self.detail.setText(' · '.join(filter(None,('No cached preview' if item.get('missing_preview') else '',
            item['camera'],item['capture'],item['event'],item['label'] or item['uid'][-8:],item['rel']))))

    def rate(self,**change):
        item = self.current()
        old = item['stars'],item['flag']
        key = catalog.identity(item)
        listed = key in self.selected
        mark(self.w.directory,item,**change)
        if old!=(item['stars'],item['flag']):
            self.history.append((item,old,listed and item['flag']=='Reject'))
        if item['flag']=='Reject': self.selected.pop(key,None)
        self.redraw()

    def restore(self):
        item,(stars,flag),readd = self.history[-1]
        mark(self.w.directory,item,stars=stars,flag=flag)
        self.history.pop()
        key = catalog.identity(item)
        if flag=='Reject': self.selected.pop(key,None)
        elif readd: self.selected[key] = item
        self.note.setText('Restored rating and flag · '+Path(item['rel']).name)
        self.redraw()

    def stage(self):
        item = self.current()
        key = catalog.identity(item)
        if key in self.selected: del self.selected[key]
        elif item['flag']!='Reject': self.selected[key] = item
        self.redraw()

    def picks(self):
        for item in self.items:
            if item['flag']=='Pick': self.selected[catalog.identity(item)] = item
        self.redraw()

    def reset(self):
        self.selected.clear()
        self.redraw()

    def review_list(self):
        box = QDialog(self)
        box.setWindowTitle('Berserk Studios   /   Edit shortlist')
        box.resize(720,420)
        body = QVBoxLayout(box)
        label(body,'Uncheck photos to remove them from this list. Originals and ratings stay unchanged.')
        view = QListWidget()
        body.addWidget(view)
        for item in self.selected.values():
            location = str(item['mount']/item['rel']) if item['mount'] else 'Offline · '+item['rel']
            tile = QListWidgetItem(location,view)
            tile.setCheckState(Qt.Checked)
        actions = row(body)
        self.w.button(actions,'Cancel',box.reject)
        self.w.button(actions,'Update list',box.accept,'primary')
        if box.exec()==QDialog.Accepted:
            self.selected = {key:item for i,(key,item) in enumerate(self.selected.items())
                             if view.item(i).checkState()==Qt.Checked}
            self.redraw()
        box.deleteLater()

    def pair(self):
        import qt_stacks,visual_stacks
        a,b = self.selected.values()
        result = visual_stacks.Result([(a,[(b,None,False)])],2,0)
        qt_stacks.review(self.w,result,chosen_pair=True)

    def handoff(self):
        items = list(self.selected.values())
        progress = QProgressDialog('Checking originals…','Cancel',0,len(items),self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setAutoReset(False)
        def step(n):
            progress.setValue(n)
            return not progress.wasCanceled()
        try: data = references(items,step)
        finally: progress.close()
        if data:
            QApplication.clipboard().setMimeData(data)
            self.note.setText(f'{len(items)} file references on the clipboard. Paste in a compatible editor while the drives stay connected.')
