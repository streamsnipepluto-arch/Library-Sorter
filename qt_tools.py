"""Native Qt reviews for the shared Library Sorter engines."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QDesktopServices, QPen, QPainter, QColor, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
    QDialog, QFileDialog, QFrame, QGraphicsScene, QGraphicsView, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QPlainTextEdit, QSlider,
    QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

import qt_media
import shoot
import production_templates as layouts
import import_sessions
import sorter as fs
import drive_map, constellation, qt_space, universal_duplicates, transfer_plan
import app_cleanup, archive_index, deep_storage, dependency_map, destinations, discovery
import duplicate_cleanup, duplicates, filing_rules, manual_bin, pipelines, receipts
import recommendations, review_export, selection, storage, time_machine, timeline, volumes
from duplicates import size_text

def label(layout,text,kind='sub'):
    node = QLabel(str(text))
    node.setTextFormat(Qt.PlainText)
    node.setObjectName(kind)
    node.setWordWrap(True)
    layout.addWidget(node)
    return node


def row(layout):
    line = QHBoxLayout()
    layout.addLayout(line)
    return line


def panel(layout,weight=1):
    frame = QFrame()
    frame.setObjectName('panel')
    body = QVBoxLayout(frame)
    body.setContentsMargins(17,14,17,14)
    layout.addWidget(frame,weight)
    return body


def combo(layout,values):
    box = QComboBox()
    box.addItems(values)
    layout.addWidget(box)
    return box


class Results(QTableWidget):
    """Draw a hint in an empty viewport without creating selectable dummy rows."""
    hint = ''
    filtered = False

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.rowCount() and not self.filtered: return
        message = 'No matches. Try clearing your filters.' if self.filtered else self.hint
        if not message: return
        painter = QPainter(self.viewport())
        painter.setPen(QColor('#bcbcc2'))
        painter.drawText(self.viewport().rect().adjusted(12,0,-12,0),
                         Qt.AlignCenter|Qt.TextWordWrap,message)
        painter.end()


def table(layout,titles,hint=''):
    view = Results(0,len(titles))
    view.hint = hint
    view.setAlternatingRowColors(True)
    view.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
    view.setHorizontalHeaderLabels(titles)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setSelectionMode(QAbstractItemView.SingleSelection)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(37)
    view.setShowGrid(False)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    view.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
    layout.addWidget(view,1)
    return view


def fill(view,records):
    view.setRowCount(0)
    view.setRowCount(len(records))
    for i,values in enumerate(records):
        for j,value in enumerate(values):
            cell = QTableWidgetItem(str(value))
            cell.setToolTip(str(value))
            view.setItem(i,j,cell)


def selected(view,rows):
    i = view.currentRow()
    if not 0<=i<len(rows) or view.isRowHidden(i) or not view.selectionModel().isRowSelected(i): raise ValueError('Select a row first.')
    return rows[i]


def search_shortcut(edit):
    edit.setClearButtonEnabled(True)
    edit.setAccessibleName(edit.placeholderText())
    edit.setToolTip('Ctrl+F to search')
    shortcut = QShortcut('Ctrl+F',edit)
    shortcut.activated.connect(edit.setFocus)
    shortcut.activated.connect(edit.selectAll)


def field(layout,hint,value=''):
    edit = QLineEdit(str(value))
    edit.setPlaceholderText(hint)
    edit.setToolTip(hint)
    layout.addWidget(edit)
    return edit


def chosen(view,items):
    indices = sorted(i.row() for i in view.selectionModel().selectedRows() if not view.isRowHidden(i.row()))
    if not indices: raise ValueError('Select one or more rows first.')
    return [items[i] for i in indices]


class Tools:
    def dialog(self,title):
        box = QDialog(self)
        box.finished.connect(box.deleteLater)
        box.setWindowTitle(title)
        box.resize(min(940,self.width()-40),min(620,self.height()-50))
        return box,QVBoxLayout(box)

    def review_text(self,title,message,action):
        box,layout = self.dialog(title)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(message)
        layout.addWidget(text)
        bar = row(layout)
        self.button(bar,'Cancel',box.reject).setDefault(True)
        self.button(bar,action,box.accept).setAutoDefault(False)
        return box.exec()==QDialog.Accepted

    def changed(self):
        self.restart_live()
        self.staged = None
        self.page(1)

    def scope(self):
        uid,rel = selected(self.source_table,self.sources)
        root = volumes.resolve(uid,rel,volumes.online())
        scope = selection.Scope.load(self.directory)
        box,layout = self.dialog('Choose subfolders')
        label(layout,'Double-click to expand. Changing a branch replaces all its exceptions. Project and system exclusions always apply.')
        tree = QTreeWidget()
        tree.setHeaderLabel(str(root))
        layout.addWidget(tree)
        paths = {}
        states = {'on':Qt.Checked,'off':Qt.Unchecked,'partial':Qt.PartiallyChecked}
        def add(parent,path):
            item = QTreeWidgetItem(parent,[path.name])
            paths[path] = item
            item.setData(0,Qt.UserRole,str(path))
            item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
            item.setCheckState(0,states[scope.state(uid,path.relative_to(root.anchor))])
        def expand(item):
            if item.childCount(): return
            children = fs.selectable_children(Path(item.data(0,Qt.UserRole)))
            if not children: item.setChildIndicatorPolicy(QTreeWidgetItem.DontShowIndicator)
            for child in children: add(item,child)
        def update(item):
            path = Path(item.data(0,Qt.UserRole))
            scope.set(uid,path.relative_to(root.anchor),item.checkState(0)==Qt.Checked)
            tree.blockSignals(True)
            try:
                for p,node in paths.items():
                    node.setCheckState(0,states[scope.state(uid,p.relative_to(root.anchor))])
            finally: tree.blockSignals(False)
        add(tree,root)
        tree.itemExpanded.connect(lambda item:self.safe(lambda:expand(item)))
        tree.topLevelItem(0).setExpanded(True)
        tree.itemChanged.connect(lambda item,_:self.safe(lambda:update(item)))
        self.button(layout,'Save exclusions',box.accept,'primary')
        if box.exec()==QDialog.Accepted:
            scope.save(self.directory)
            self.changed()

    def mappings(self):
        choice = selected(self.source_table,self.sources)
        uid,rel = choice
        mode = pipelines.load(self.directory).get((uid,Path(rel)),pipelines.WEEKLY)
        box,layout = self.dialog('My folders')
        label(layout,f'{rel}   /   {mode}   /   Destinations must be on this drive.')
        links = [x for x in destinations.read(self.directory) if x.uid==uid and Path(x.source)==Path(rel)]
        view = table(layout,['Destination','Type','Phrase'])
        fill(view,[(x.target,x.kind,x.phrase) for x in links])
        bar = row(layout)
        kind = combo(bar,destinations.KINDS)
        phrase = field(bar,'Filename phrase')
        def save():
            folder = QFileDialog.getExistingDirectory(box,'Choose an existing destination')
            if folder and self.confirm('Save mapping?',f'Replace any matching {kind.currentText()} mapping for this source with {folder}?'):
                destinations.save(self.directory,choice,kind.currentText(),phrase.text(),Path(folder),fs)
                box.accept()
        def remove():
            link = selected(view,links)
            if self.confirm('Remove mapping?',link.target):
                destinations.remove(self.directory,link)
                box.accept()
        def discover():
            name = QFileDialog.getExistingDirectory(box,'Search for existing destination folders')
            if not name: return
            box.reject()
            self.job('Finding destinations',lambda p,c:discovery.scan(self.directory,choice,Path(name),mode,fs,c,p),review,True)
        def review(out):
            items,visited,skipped,limited = out
            dlg,body = self.dialog('Suggested destinations')
            label(body,f'{visited} visited · {skipped} skipped · limit reached {limited}. Select one per match with Ctrl or Shift.')
            results = table(body,['Folder','Match','Evidence'])
            results.setSelectionMode(QAbstractItemView.ExtendedSelection)
            fill(results,[(x.path,x.key,x.reason) for x in items])
            self.button(body,'Save selected mappings',dlg.accept)
            if dlg.exec()==QDialog.Accepted:
                discovery.approve(self.directory,choice,mode,chosen(results,items),fs)
                self.changed()
        self.button(bar,'Set folder',save)
        self.button(bar,'Remove',remove)
        self.button(bar,'Discover',discover)
        if box.exec()==QDialog.Accepted: self.changed()

    def recognize(self,rows,gap=90):
        self.job('Grouping imports',lambda p,c:import_sessions.build(rows,gap,c),
                 lambda sessions:self.session_dialog(rows,sessions,gap),True)

    def session_dialog(self,rows,sessions,gap):
        if not sessions:
            self.status.setText('No supported photos, videos or audio in this preview.')
            return
        box,layout = self.dialog('Import sessions')
        top = row(layout)
        label(top,'Import sessions','title')
        top.addStretch()
        label(top,'Split after')
        interval = combo(top,['30 min','90 min','180 min'])
        interval.setCurrentText(f'{gap} min')
        label(layout,'Sessions follow the recorded day, folder and clock offset. Check dates includes missing, '
              'estimated or conflicting times. Suggestions leave names, destinations and transfer checks unchanged.','guide')
        view = table(layout,['Suggested name','Time range','Files','Size','Devices'])
        view.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        for column in (1,2,4): view.horizontalHeader().setSectionResizeMode(column,QHeaderView.Interactive)
        view.setColumnWidth(1,175)
        view.setColumnWidth(2,70)
        view.setColumnWidth(4,210)
        detail = label(layout,'','guide')
        detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bar = row(layout)
        offset = 0
        page = []
        def load(start):
            nonlocal offset
            offset = start
            page[:] = sessions[start:start+100]
            fill(view,[(s.suggested,s.clock,len(s.items),size_text(s.size),', '.join(s.devices)) for s in page])
            previous.setEnabled(start>0)
            more.setEnabled(start+100<len(sessions))
            count.setText(f'{start+1}–{start+len(page)} of {len(sessions)}')
            view.selectRow(0)
        def describe():
            i = view.currentRow()
            if 0<=i<len(page):
                s = page[i]
                devices = list(s.devices.items())
                text = ' · '.join(f'{name} ({n})' for name,n in devices[:5])
                if len(devices)>5: text += f' · {len(devices)-5} more'
                detail.setText(f'{s.folder}\n{text}\nShow session filters the preview. Other checked files stay checked.')
        def copy():
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(selected(view,page).suggested)
        previous = self.button(bar,'Previous',lambda:load(offset-100))
        count = label(bar,'')
        more = self.button(bar,'Next',lambda:load(offset+100))
        bar.addStretch()
        self.button(bar,'Copy name',copy)
        self.button(bar,'Organize shoot…',lambda:box.done(3))
        self.button(bar,'Close',box.reject)
        self.button(bar,'Show session',box.accept,'primary')
        view.itemSelectionChanged.connect(describe)
        interval.activated.connect(lambda _:box.done(2))
        load(0)
        answer = box.exec()
        if answer==2:
            self.recognize(rows,int(interval.currentText().split()[0]))
        elif answer==3:
            session = selected(view,page)
            self.organize_shoot(session.items,session.suggested)
        elif answer==QDialog.Accepted:
            self.preview(selected(view,page))

    def template_editor(self,current,save_as):
        box,body = self.dialog('Berserk Studios   /   Production template')
        label(body,'Save a new template' if save_as else 'Edit template','title')
        title = field(body,'Template name',current.name+' copy' if save_as else current.name)
        label(body,'Project name · Include {shoot} once')
        project = field(body,'Project name',current.project)
        label(body,'Media folders · Start with a fixed folder and include {day} and {type} once each')
        media = field(body,'Media path',current.media)
        label(body,'Additional folders · One per line, using / for nested folders')
        extras = QPlainTextEdit()
        extras.setPlainText('\n'.join(current.extras))
        body.addWidget(extras,1)
        example = label(body,'','guide')
        buttons = row(body)
        buttons.addStretch()
        self.button(buttons,'Cancel',box.reject)
        def value():
            return layouts.Template(title.text(),project.text(),media.text(),
                                    tuple(p for p in extras.toPlainText().splitlines() if p.strip()))
        def save():
            layouts.change(self.directory,None if save_as else current,value())
            box.accept()
        submit = self.button(buttons,'Save template',save,'primary')
        def refresh():
            item = value()
            try:
                layouts.validate(item)
            except ValueError as exc:
                example.setText(str(exc))
                submit.setEnabled(False)
                return
            example.setText('Example · '+item.folder('LA COMIC CON')+'/'+item.route('2026-10-01','Video')+'/MVI_0001.MP4')
            submit.setEnabled(True)
        for widget in (title,project,media,extras): widget.textChanged.connect(refresh)
        refresh()
        if box.exec()==QDialog.Accepted: return value()

    def template_picker(self,layout,name):
        bar = row(layout)
        label(bar,'Template')
        picker = combo(bar,[])
        bar.setStretchFactor(picker,1)
        def reload(selected):
            options = layouts.load(self.directory)
            picker.blockSignals(True)
            picker.clear()
            for item in options: picker.addItem(item.name,item)
            picker.setCurrentIndex(options.index(selected) if selected in options else 0)
            picker.blockSignals(False)
            refresh()
        def edit(save_as):
            saved = self.template_editor(picker.currentData(),save_as)
            if saved: reload(saved)
        def remove():
            current = picker.currentData()
            if self.confirm('Remove template?',f'Remove {current.name} from the list? Existing projects stay unchanged.'):
                layouts.change(self.directory,current,None)
                reload(layouts.DEFAULT)
        self.button(bar,'Save as…',lambda:edit(True))
        modify = self.button(bar,'Edit',lambda:edit(False))
        delete = self.button(bar,'Remove',remove)
        detail = QPlainTextEdit()
        detail.setReadOnly(True)
        detail.setFixedHeight(92)
        layout.addWidget(detail)
        def refresh():
            item = picker.currentData()
            for b in (modify,delete): b.setEnabled(item not in layouts.PRESETS)
            detail.setPlainText('\n'.join([item.folder(name.text() or 'Shoot name')+'/',
                '    '+item.media+'  ·  Original filenames',*['    '+p for p in item.extras]]))
        picker.currentIndexChanged.connect(refresh)
        name.textChanged.connect(refresh)
        reload(layouts.DEFAULT)
        return picker

    def organize_shoot(self,items,suggestion=''):
        rows = tuple(items)
        if not suggestion:
            scopes = {import_sessions.scope(r) for r in rows}
            if len(scopes)==1: suggestion = import_sessions.title(next(iter(scopes)))
        box,layout = self.dialog('Berserk Studios   /   Organize shoot')
        label(layout,'Organize shoot','title')
        label(layout,f'{len(rows):,} files in scope · Uses ratings across this view, independent of weekly checks. '
                     'Rejects, holds and known pairs stay out. Originals stay in place.','guide')
        label(layout,'NEW PROJECT FOLDER','eyebrow')
        name = field(layout,'Shoot name, e.g. LA COMIC CON')
        name.setText(suggestion)
        mode = combo(layout,shoot.MODES)
        bar = row(layout)
        parent = field(bar,'Choose an existing destination outside the source')
        parent.setReadOnly(True)
        def choose():
            folder = QFileDialog.getExistingDirectory(box,'Choose a parent folder for this shoot')
            if folder: parent.setText(folder)
        self.button(bar,'Choose folder…',choose)
        picker = self.template_picker(layout,name)
        label(layout,'Uncertain dates go into Undated. Existing shoots cannot be merged.')
        layout.addStretch()
        actions = row(layout)
        actions.addStretch()
        self.button(actions,'Cancel',box.reject)
        preview = self.button(actions,'Preview shoot',box.accept,'primary')
        def enable():
            preview.setEnabled(bool(parent.text() and shoot.valid_name(name.text())))
        name.textChanged.connect(enable)
        parent.textChanged.connect(enable)
        enable()
        if box.exec()!=QDialog.Accepted: return
        args = Path(parent.text()),name.text(),mode.currentText()
        template = picker.currentData()
        self.job('Planning shoot',lambda p,c:shoot.prepare(self.directory,rows,*args,c,template=template),
                 lambda plan:self.review_shoot(rows,plan),True)

    def review_shoot(self,rows,plan):
        if not plan.files:
            self.report('No eligible shots · Review your selection',plan.review())
            return
        if self.review_text('Review shoot copies',plan.review(),'Copy and verify shoot'):
            self.job('Creating shoot',lambda p,c:shoot.execute(self.directory,rows,plan,p),self.completed)

    def preview_tools(self,layout,view,rows,page,draw,update,session,media_button):
        pool = session.items if session else rows
        view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        bar = row(layout)
        query = field(bar,'Search file or destination')
        search_shortcut(query)
        state = combo(bar,['All','Checked','Unchecked']+sorted({r.status for r in rows}))
        # Keep engine rows by reference. Widget and path allocation is page-local.
        limit = 200
        matches = pool
        offset = 0
        timer = QTimer(view)
        timer.setSingleShot(True)
        def render(start):
            nonlocal offset
            offset = max(0,min(start,max(0,(len(matches)-1)//limit)*limit))
            page[:] = matches[offset:offset+limit]
            view.filtered = bool(pool) and not page
            draw()
            previous.setEnabled(offset>0)
            following.setEnabled(offset+limit<len(matches))
            update(len(matches),offset)
        scanned = 0
        def scan():
            nonlocal scanned
            end = min(len(pool),scanned+1000)
            term = query.text().strip().casefold()
            status = state.currentText()
            for i in range(scanned,end):
                r = pool[i]
                match = status=='All' or status==r.status or (status=='Checked' and r.checked) or (status=='Unchecked' and not r.checked)
                if match and (not term or term in str(r.src).casefold() or (r.folder and term in str(r.dst).casefold())):
                    matches.append(r)
            scanned = end
            if end<len(pool):
                timer.start(1)
            else:
                render(0)
                enable(True)
        timer.timeout.connect(scan)
        def enable(active):
            for widget in (view,mark,clear,assign_button,media_button): widget.setEnabled(active)
        def refresh():
            nonlocal matches,scanned
            timer.stop()
            if state.currentIndex()==0 and not query.text().strip():
                matches = pool
                render(0)
                enable(True)
                return
            matches = []
            scanned = 0
            enable(False)
            previous.setEnabled(False)
            following.setEnabled(False)
            if len(pool)>1000:
                update(None,0)
                timer.start(120)
            else: scan()
        query.textChanged.connect(refresh)
        state.currentIndexChanged.connect(refresh)
        def checked():
            if state.currentText() in ('Checked','Unchecked'): refresh()
            else: update(len(matches),offset)
        def check(value):
            view.blockSignals(True)
            try:
                for i,r in enumerate(page):
                    if r.status=='Ready' and not (value and pipelines.individual(r)):
                        r.checked = value
                        view.item(i,0).setCheckState(Qt.Checked if value else Qt.Unchecked)
            finally: view.blockSignals(False)
            checked()
        def assign():
            items = chosen(view,page)
            if any(r.result or r.hold or r.partner for r in items):
                raise ValueError('Leave completed, held and paired files unchanged.')
            folder,ok = QInputDialog.getItem(self,'Assign and check','Library folder on each original drive',list(fs.DIRS),0,False)
            if ok:
                for r in items:
                    r.folder,r.event,r.naming,r.link,r.checked,r.reason = folder,None,None,None,True,'Manual selection'
                self.preview()
        def folders():
            batch = selection.Batch([r for r in rows if not pipelines.individual(r)])
            paths = sorted(batch.groups)
            dlg,body = self.dialog('Choose files by folder')
            label(body,'Double-click a branch to toggle eligible files. Individual review items stay unchanged.')
            groups = table(body,['Folder','Files','Selection'])
            def draw():
                fill(groups,[(p,len(batch.groups[p]),batch.state(p)) for p in paths])
            draw()
            def toggle(i):
                batch.toggle(paths[i])
                draw()
                groups.selectRow(i)
            groups.cellDoubleClicked.connect(lambda i,j:toggle(i))
            self.button(body,'Apply checks',dlg.accept)
            if dlg.exec()==QDialog.Accepted:
                batch.apply()
                self.preview()
        mark = self.button(bar,'Check visible',lambda:check(True))
        clear = self.button(bar,'Clear visible',lambda:check(False))
        self.button(bar,'By folder',folders)
        assign_button = self.button(bar,'Assign',assign)
        if self.staged[1] is not None:
            self.button(bar,'Timeline',lambda:self.timeline(rows))
        previous = self.button(bar,'‹',lambda:render(offset-limit))
        following = self.button(bar,'›',lambda:render(offset+limit))
        for button,name in ((previous,'Previous page'),(following,'Next page')):
            button.setToolTip(name)
            button.setAccessibleName(name)
            button.setVisible(len(pool)>limit)
        def open_media():
            i = view.currentRow()
            qt_media.browse(self,matches,page[i] if 0<=i<len(page) else None)
        return checked,refresh,open_media

    def timeline(self,rows):
        groups = {}
        for r in rows:
            if timeline.eligible(r): groups.setdefault(timeline.group(r),[]).append(r)
        if not groups: raise ValueError('Check dated event files in a weekly preview first.')
        names = [str(items[0].event) for items in groups.values()]
        name,ok = QInputDialog.getItem(self,'Timeline','Event',names,0,False)
        if not ok: return
        items = list(groups.values())[names.index(name)]
        with closing(receipts.connect(self.directory)) as db: start = timeline.next_number(db,items[0])
        box,layout = self.dialog('Timeline naming')
        label(layout,'Event prefix, first number and filename format. Clock corrections affect proposed names and folders only.')
        bar = row(layout)
        prefix = field(bar,'Event',items[0].event.name)
        number = field(bar,'Start',start)
        style = combo(bar,timeline.FORMATS)
        cameras = list(dict.fromkeys(map(timeline.camera,items)))
        view = table(layout,['Camera folder / model','Label','Seconds','UTC offset'])
        fill(view,[(' / '.join(filter(None,k)),f'Cam{i+1}',0,'') for i,k in enumerate(cameras)])
        view.setEditTriggers(QAbstractItemView.DoubleClicked|QAbstractItemView.EditKeyPressed)
        for i in range(len(cameras)):
            view.item(i,0).setFlags(Qt.ItemIsEnabled)
        self.button(layout,'Preview names',box.accept)
        if box.exec()!=QDialog.Accepted: return
        clocks = {k:timeline.Clock(view.item(i,1).text(),int(view.item(i,2).text()),view.item(i,3).text())
                  for i,k in enumerate(cameras)}
        plan = timeline.preview(items,clocks,prefix.text(),int(number.text()),style.currentText())
        if self.review_text('Review proposed names','\n'.join(f'{a.src} → {b.dst}' for a,b in plan),'Stage names'):
            def stage(p,c):
                with closing(receipts.connect(self.directory)) as db: timeline.stage(plan,rows,fs,db)
            self.job('Validating names',stage,lambda _:self.preview())

    def rules(self):
        config = filing_rules.load(self.directory)
        label(self.body,'First enabled match wins. Save before leaving this page to keep edits.')
        bar = row(self.body)
        presets = combo(bar,list(config.sets))
        presets.setCurrentText(config.active)
        def refresh():
            config.active = presets.currentText()
            fill(view,[(r.name,r.extensions or r.pattern or r.parent,r.action,r.destination,'On' if r.enabled else 'Off') for r in config.rules])
        def editable():
            if config.active==filing_rules.BUILTIN: raise ValueError('Create a custom preset first.')
        def create(copy):
            name,ok = QInputDialog.getText(self,'New preset','Name')
            if ok:
                config.create(name,copy)
                presets.addItem(config.active)
                presets.setCurrentText(config.active)
        def remove():
            editable()
            if self.confirm('Remove preset?',config.active):
                del config.sets[config.active]
                presets.removeItem(presets.currentIndex())
                refresh()
        def edit(new):
            editable()
            old = None if new else selected(view,config.rules)
            box,layout = self.dialog('Filing rule')
            action = combo(layout,filing_rules.ACTIONS)
            folder = combo(layout,list(fs.DIRS))
            if old:
                action.setCurrentText(old.action)
                folder.setCurrentText(old.destination)
            fields = {}
            for key,hint in [('name','Rule name'),('pattern','Filename pattern'),('extensions','Extensions'),
                             ('parent','Parent folder'),('minimum','Minimum MiB'),('maximum','Maximum MiB'),
                             ('after','From YYYY-MM-DD'),('before','Through YYYY-MM-DD')]:
                line = row(layout)
                label(line,hint)
                fields[key] = field(line,hint,getattr(old,key,''))
            def apply():
                rule = filing_rules.Rule(action=action.currentText(),destination=folder.currentText() if not action.currentIndex() else '',
                                         enabled=new or old.enabled,**{k:v.text() for k,v in fields.items()})
                if new: config.rules.append(rule)
                else: config.rules[view.currentRow()] = rule
                box.accept()
                refresh()
            self.button(layout,'Apply rule',apply)
            box.exec()
        def change(step):
            editable()
            rule = selected(view,config.rules)
            i = view.currentRow()
            if step is None: config.rules.pop(i)
            elif step==0: config.rules[i] = replace(rule,enabled=not rule.enabled)
            elif 0<=i+step<len(config.rules):
                config.rules.insert(i+step,config.rules.pop(i))
                i += step
            refresh()
            if i<len(config.rules): view.selectRow(i)
        def save():
            config.save(self.directory,fs.DIRS)
            self.staged = None
            self.status.setText('Saved. Build a new weekly plan.')
        def simulate():
            rules = list(config.rules)
            def show(out):
                results,notes = out
                self.report('Simulation only','\n'.join(f'{p}   {old} → {new}   {reason}   {names}' for p,old,new,reason,names in results)+'\n'+'\n'.join(map(str,notes)))
            self.job('Simulating rules',lambda p,c:filing_rules.simulate(self.directory,self.sources,rules,fs,p,c),show,True)
        self.button(bar,'New preset',lambda:create(False))
        self.button(bar,'Duplicate',lambda:create(True))
        self.button(bar,'Remove preset',remove)
        self.button(bar,'Simulate',simulate)
        self.button(bar,'Save and activate',save,'primary')
        view = table(self.body,['Name','Match','Action','Destination','Enabled'],'Create a preset and add a rule to customize filing suggestions.')
        bar = row(self.body)
        self.button(bar,'Add rule',lambda:edit(True))
        self.button(bar,'Edit',lambda:edit(False))
        for title,step in [('Up',-1),('Down',1),('Toggle',0),('Remove rule',None)]:
            self.button(bar,title,lambda s=step:change(s))
        presets.currentIndexChanged.connect(refresh)
        refresh()

    def project(self,copy):
        name = QFileDialog.getExistingDirectory(self,'Choose a complete project folder')
        if not name: return
        src = Path(name)
        parent = None
        if copy:
            dest = QFileDialog.getExistingDirectory(self,'Choose destination parent')
            if not dest: return
            parent = Path(dest)
        def inspect(p,c):
            plan = fs.project_plan(src,parent) if copy else None
            files = plan[2] if plan else fs.project_inventory(src,src,src.parent)[1]
            return plan,fs.project_links(src,files)
        def show(result):
            plan,nodes = result
            if not self.dependencies(nodes,str(src),copy): return
            if plan and self.confirm('Copy complete project?',f'{len(plan[2])} files to {plan[0]}\nExternal links are not rewritten. Close editors first.'):
                self.job('Copying project',lambda p,c:fs.copy_project(src,parent,plan,p),self.completed)
        self.job('Inspecting project',inspect,show)

    def dependencies(self,nodes,title,proceed):
        box,layout = self.dialog('Dependency map')
        label(layout,title+'\n'+dependency_map.summary(nodes)+'\nExpand a project to inspect references. Unsupported or dynamic links may be missing.')
        tree = QTreeWidget()
        tree.setHeaderLabels(['Project / reference','State','Target or note'])
        split = row(layout)
        graph = qt_space.explorer()
        split.addWidget(graph,1)
        split.addWidget(tree,2)
        caption = label(layout,'Select a project to map its first 60 references. The tree lists every detected reference.')
        for node in nodes:
            root = QTreeWidgetItem(tree,[str(node.source),str(len(node.links)),node.note])
            for link in node.links:
                QTreeWidgetItem(root,[link.reference,link.state,str(link.target or link.detail)])
        def project(item):
            return tree.indexOfTopLevelItem(item.parent() or item)
        def select(item,previous):
            if item is None: return
            node = nodes[project(item)]
            graph.populate([(link.reference,1) for link in node.links[:60]])
            if item.parent():
                graph.selected = item.parent().indexOfChild(item)
                link = node.links[graph.selected]
                caption.setText(f'{link.state}   {link.reference}   {link.detail}')
            else: caption.setText(f'{node.source} · {len(node.links)} references · Showing up to 60 on the map. {node.note}')
        def pick(i):
            item = tree.currentItem()
            if item is None: return
            root = tree.topLevelItem(project(item))
            root.setExpanded(True)
            tree.setCurrentItem(root if i<0 else root.child(i))
        graph.chosen.connect(pick)
        tree.currentItemChanged.connect(select)
        tree.setColumnWidth(0,240)
        if nodes: tree.setCurrentItem(tree.topLevelItem(0))
        if proceed: self.button(layout,'Continue to confirmation',box.accept)
        return box.exec()==QDialog.Accepted

    def export(self,text,**options):
        if self.review_text('Check for private information before sharing',text,'Save local report'):
            self.report('Saved locally',review_export.save(self.directory,text,**options))

    def apps(self,result):
        apps,notes = result
        with closing(app_cleanup.store(self.directory)) as db:
            kept = {r[0] for r in db.execute('SELECT id FROM kept')}
        box,layout = self.dialog('Installed applications')
        label(layout,'Windows handles removal. Uninstalls cannot be undone here. Usage is unknown. '+' '.join(notes))
        bar = row(layout)
        mode = combo(bar,['Suggestions','All apps','Keep'])
        search = field(bar,'Search names or publishers')
        visible = []
        view = table(layout,['Application','Publisher','Estimate','Keep'])
        reason = label(layout,'')
        def refresh():
            visible[:] = app_cleanup.filtered(apps,kept,mode.currentText(),search.text())
            fill(view,[(x.name,x.publisher,size_text(x.size) if x.size else 'Unknown',app_cleanup.identity(x) in kept) for x in visible])
            reason.setText(f'{len(visible)} applications')
        def toggle():
            app = selected(view,visible)
            key = app_cleanup.identity(app)
            app_cleanup.keep(self.directory,app,key not in kept)
            kept.symmetric_difference_update({key})
            refresh()
        def settings():
            app = selected(view,visible)
            if app.protected or app_cleanup.PROTECTED.search(app.name) or app_cleanup.identity(app) in kept:
                raise ValueError('Protected or marked Keep.')
            if self.confirm('Open Windows Settings?',app.name+'\nUninstalling may remove settings and data. Recovery cannot reverse it.'):
                app_cleanup.settings(app,self.directory)
        def export():
            context = SimpleNamespace(apps=apps,visible=visible,kept=kept,notes=notes,directory=self.directory)
            self.export(review_export.report(context,True,include.isChecked()))
        include = QCheckBox('Include storage')
        bar.addWidget(include)
        self.button(bar,'Export visible',export)
        self.button(bar,'Toggle keep',toggle)
        self.button(bar,'Windows Settings',settings)
        mode.currentIndexChanged.connect(refresh)
        search.textChanged.connect(refresh)
        view.itemSelectionChanged.connect(lambda:reason.setText(visible[view.currentRow()].reason) if 0<=view.currentRow()<len(visible) else None)
        refresh()
        box.exec()

    def deep(self,out,initial=None):
        box,layout = self.dialog('Deep storage analysis')
        bar = row(layout)
        group = combo(bar,deep_storage.GROUPS)
        if initial: group.setCurrentText(initial)
        drives = [None]+list(out.drives)
        drive = combo(bar,['All drives']+[d['label'] for d in out.drives.values()])
        note = label(layout,'')
        view = table(layout,['Indexed path','Category','Size','Files','Project'])
        stack = []
        def draw():
            entries = stack[-1]
            fill(view,[(out.drives[x.uid]['label']+'  '+x.path,x.category,size_text(x.size),x.files,x.project) for x in entries])
            back.setEnabled(len(stack)>1)
        def reset():
            stack[:] = [out.rows(group.currentText(),drives[drive.currentIndex()])]
            note.setText(deep_storage.HINTS[group.currentText()]+'  '+' '.join(map(str,out.notes)))
            draw()
        def open_folder():
            item = selected(view,stack[-1])
            if item.kind=='Directory':
                stack.append(deep_storage.children(self.directory,item,out.drives[item.uid]['measured']))
                draw()
        def up():
            stack.pop()
            draw()
        def compare():
            item = selected(view,stack[-1])
            if item.kind!='Directory' or not item.size: raise ValueError('Choose a nonempty folder.')
            if self.confirm('Compare this folder?',item.path+'\nA completed comparison replaces the saved duplicate results.'):
                box.reject()
                self.job('Comparing folder',lambda p,c:universal_duplicates.scan(self.directory,fs,p,c,focus=item),lambda _:self.page(3),True)
        def copy():
            item = selected(view,stack[-1])
            QApplication.clipboard().setText(str(Path(out.drives[item.uid]['mount'])/item.path))
        actions = row(layout)
        self.button(actions,'Copy path',copy)
        self.button(actions,'Compare folder',compare)
        back = self.button(bar,'Back',up)
        self.button(bar,'Export drive report',lambda:self.export(deep_storage.share(out,drives[drive.currentIndex()]),deep=True))
        view.cellDoubleClicked.connect(lambda *_:self.safe(open_folder))
        group.currentIndexChanged.connect(reset)
        drive.currentIndexChanged.connect(reset)
        reset()
        box.exec()

    def snapshot(self,data):
        box,layout = self.dialog('Source map and Time Machine')
        ids = list(data.drives)
        if not ids: raise ValueError('No drives recorded yet.')
        bar = row(layout)
        drive = combo(bar,[f"{data.names.get(k) or data.drives[k]}   {k[-8:]}   "+('Online' if k in data.mounts else 'Offline') for k in ids])
        mode = combo(bar,['Time Machine','Recommendations','Types','Largest files','Folders','Archive candidates'])
        age = combo(bar,['12 months','6 months','24 months'])
        period = combo(bar,['90 days','30 days','365 days'])
        suggestions = []
        def open_suggestion():
            item = selected(view,suggestions)
            if item.kind=='Duplicates':
                box.reject()
                self.page(3)
                return
            if not item.target: raise ValueError('No connected destination with sufficient recorded space.')
            self.transfer_source = transfer_plan.endpoint(item.path,fs,ids[drive.currentIndex()])
            self.archive_copy_only = item.kind=='Project'
            box.reject()
            self.page(5)
            self.status.setText('Suggested destination drive   '+str(data.mounts[item.target]))
        review = self.button(layout,'Review selected recommendation',open_suggestion)
        def readings(uid):
            return storage.period(data.history.get(uid,[]),int(period.currentText().split()[0]))
        self.button(bar,'Map',lambda:self.source_map(data,ids[drive.currentIndex()]))
        self.button(bar,'Scan notes',lambda:self.report('Scan notes','\n'.join(map(str,data.notes)) or 'No notes'))
        note = label(layout,'')
        scene = QGraphicsScene(box)
        chart = QGraphicsView(scene)
        chart.setFixedHeight(124)
        layout.addWidget(chart)
        slider = QSlider(Qt.Horizontal)
        layout.addWidget(slider)
        view = table(layout,['Folder or file','Size','Change / evidence'])
        detail = label(layout,'')
        scene.setSceneRect(0,0,640,105)
        def scrub(i):
            uid = ids[drive.currentIndex()]
            series = readings(uid)
            scene.clear()
            fill(view,[])
            if not series:
                note.setText('No readings yet.')
                return
            point = series[i]
            note.setText(f'{point.day}   /   {size_text(point.used)} used   /   {size_text(point.free)} free   /   '+time_machine.forecast(series[:i+1]))
            points = [(x,100-95*p.used/max(1,p.total)) for x,p in zip(time_machine.positions(series,640),series)]
            pen = QPen(Qt.white,2)
            for a,b in zip(points,points[1:]): scene.addLine(*a,*b,pen)
            x,y = points[i]
            scene.addEllipse(x-4,y-4,8,8,pen)
            def folders(j): return time_machine.unpack(data.folder_days.get((uid,series[j].day)))
            changes = time_machine.compare(folders(i),folders(i-1) if i else None)
            fill(view,[(name,size_text(n),time_machine.delta(d) if d is not None else '—') for name,n,d in changes[:200]])
        def draw():
            uid = ids[drive.currentIndex()]
            m = mode.currentIndex()
            detail.clear()
            for item in (slider,chart,period): item.setVisible(m==0)
            review.setVisible(m==1)
            age.setVisible(m in (1,5))
            if not m:
                slider.blockSignals(True)
                slider.setRange(0,max(0,len(readings(uid))-1))
                slider.setValue(slider.maximum())
                slider.blockSignals(False)
                scrub(slider.value())
                return
            months = int(age.currentText().split()[0])
            stats = storage.breakdown(data.rows,uid,data.measured,months)
            note.setText(f"{len(stats['files']):,} eligible files · {size_text(stats['total'])} · Selected sources only")
            if m==1:
                suggestions[:] = recommendations.suggest(data,uid,stats,months)
                values = [(r.path,size_text(r.size),r.kind+' · '+str(data.mounts.get(r.target,'Review only'))+' · '+r.reason) for r in suggestions]
            elif m==2: values = [(k,size_text(n),'') for k,n in stats['types']]
            elif m==4: values = [(p,size_text(n),f'{count} direct files') for p,n,count in stats['folders'][:200]]
            else: values = [(r.src,size_text(r.sig[2]),storage.category(r.src)) for r in stats['files' if m==3 else 'old'][:200]]
            fill(view,values)
        view.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        view.itemClicked.connect(lambda item:detail.setText(item.text()))
        slider.valueChanged.connect(lambda i:self.safe(lambda:scrub(i)))
        for widget in (drive,age,mode,period): widget.currentIndexChanged.connect(lambda _:self.safe(draw))
        draw()
        box.exec()

    def bin_files(self,uid,path,rows):
        folder = volumes.resolve(uid,path,volumes.online())
        choices = manual_bin.prepare(folder,uid,rows,fs)
        text = 'Moves to the local bin can break links and free no space. Restore through Cleanup.\n\n'
        if self.review_text('Review manual quarantine',text+'\n'.join(str(x.path) for x in choices),'Move to bin'):
            self.staged = None
            self.job('Moving to bin',lambda p,c:manual_bin.move(self.directory,choices,fs,p),self.bin_done)

    def bin_done(self,key):
        self.pending_batch = key
        self.page(8)

    def duplicate_plan(self,plan):
        groups = list(plan.groups)
        box,layout = self.dialog('Review duplicate cleanup')
        label(layout,f'{len(groups)} eligible groups · {plan.skipped} skipped · {plan.shared_images} shared images · {plan.dependencies} dependencies. Select groups with Ctrl or Shift. Folder matches can be copied for archival.')
        view = table(layout,['Keeper','Copies','Extra'])
        view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        fill(view,[(g.copies[0].path,len(g.copies),size_text(g.size*(len(g.copies)-1))) for g in groups])
        bar = row(layout)
        days = combo(bar,['30 days','7 days','90 days'])
        def keeper():
            g = selected(view,groups)
            paths = [str(x.path) for x in g.copies]
            name,ok = QInputDialog.getItem(box,'Keeper','Keep this copy and quarantine the others',paths,0,False)
            if ok:
                i = paths.index(name)
                groups[view.currentRow()] = replace(g,copies=(g.copies[i],)+g.copies[:i]+g.copies[i+1:],chosen=True)
                view.item(view.currentRow(),0).setText(name)
                view.item(view.currentRow(),0).setToolTip(name)
        self.button(bar,'Choose keeper',keeper)
        def folders():
            dlg,body = self.dialog('Folder matches')
            label(body,'Folder sizes overlap. Managed folders cannot be sent to the archive planner. Only a copy can be planned here.')
            paths = [(uid,path,f) for f in plan.folders for uid,path in f.paths]
            table_view = table(body,['Saved path','Group','Size','Protection'])
            fill(table_view,[(path,f.number,size_text(f.size),f.guard) for uid,path,f in paths])
            def archive():
                uid,path,group = selected(table_view,paths)
                if 'Managed' in (group.guard or ''): raise ValueError('Managed folder. Use its owning application.')
                self.transfer_source = transfer_plan.endpoint(path,fs,uid)
                self.archive_copy_only = True
                dlg.accept()
                box.reject()
                self.page(5)
            self.button(body,'Plan archive copy',archive)
            dlg.exec()
        self.button(bar,'Folder matches',folders)
        self.button(bar,'Review selected',box.accept,'primary')
        if box.exec()!=QDialog.Accepted: return
        items = chosen(view,groups)
        interval = int(days.currentText().split()[0])
        text = f'No space freed. Links can break. Review after {interval} days. No automatic deletion.\n\n'
        text += '\n'.join(('BIN   ' if i else 'KEEP   ')+str(x.path) for g in items for i,x in enumerate(g.copies))
        if self.review_text('Confirm quarantine',text,'Quarantine listed copies'):
            self.staged = None
            self.job('Checking copies',lambda p,c:duplicate_cleanup.execute(self.directory,items,fs,p,interval,plan.minimum),self.bin_done)

    def source_matches(self,result):
        groups,summary = result
        box,layout = self.dialog('Source duplicates')
        label(layout,summary+' Changes only uncheck files in your current preview.')
        decisions = duplicates.Decisions(self.staged[0] if self.staged else [])
        view = table(layout,['First path','Copies','Extra','Decision'])
        fill(view,[(g.files[0].path,len(g.files),size_text(g.excess),'No change') for g in groups])
        def choose():
            group = selected(view,groups)
            names = ['Skip all checked copies']+[str(f.path) for f in group.files]
            name,ok = QInputDialog.getItem(box,'Compare paths','Keep checked if already selected',names,0,False)
            if ok:
                decisions.choose(group,group.files[names.index(name)-1] if name!=names[0] else None)
                view.item(view.currentRow(),3).setText(name)
        self.button(layout,'Inspect paths and choose',choose)
        if self.staged: self.button(layout,'Apply to preview',box.accept)
        if box.exec()==QDialog.Accepted:
            decisions.apply()
            self.preview()

    def archive_filters(self):
        drives,mounts,roots = archive_index.inventory(self.directory)
        ids = [None]+list(drives)
        bar = row(self.body)
        drive = combo(bar,['All drives']+[f"{v['label'] or v['mount']}  {k[-8:]}" for k,v in drives.items()])
        order = combo(bar,list(archive_index.SORTS))
        extensions = field(bar,'Extensions')
        minimum = field(bar,'Min MiB')
        after = field(bar,'From YYYY-MM-DD')
        before = field(bar,'To YYYY-MM-DD')
        def rename():
            uid = ids[drive.currentIndex()]
            if not uid: raise ValueError('Choose one drive first.')
            name,ok = QInputDialog.getText(self,'Name drive','Local display name')
            if ok:
                archive_index.nickname(self.directory,uid,name)
                self.page(4)
        def refresh():
            if not roots: raise ValueError('Index a folder first.')
            names = [f"{i+1}   {r['uid'][-8:]}   {r['rel']}" for i,r in enumerate(roots)]
            name,ok = QInputDialog.getItem(self,'Refresh archive','Saved folder',names,0,False)
            if not ok: return
            item = roots[names.index(name)]
            expected = item['uid'],item['rel']
            folder = volumes.resolve(*expected,volumes.online())
            self.job('Refreshing archive',lambda p,c:archive_index.index_folder(self.directory,folder,fs,p,c,expected),lambda _:self.page(4),True)
        actions = row(self.body)
        self.button(actions,'Name drive',rename)
        self.button(actions,'Refresh drives',lambda:self.page(4))
        self.button(actions,'Reindex saved folder',refresh)
        def options():
            return dict(uid=ids[drive.currentIndex()],order=order.currentText(),extensions=extensions.text(),
                        minimum=minimum.text(),after=after.text(),before=before.text())
        return options,actions

    def source_map(self,data,uid):
        if uid not in data.mounts: raise ValueError('Connect this drive first.')
        nav = constellation.Navigation(drive_map.hierarchy(data.mounts[uid],(r for r in data.rows if r.volume==uid)))
        box,layout = self.dialog('Eligible source folders')
        caption = label(layout,'')
        graph = qt_space.explorer()
        layout.addWidget(graph,2)
        view = table(layout,['Name','Type','Size'])
        def draw():
            caption.setText(f'{nav.current.path} · {size_text(nav.current.size)} · Double-click a row to enter. Map shows the first 60 entries.')
            fill(view,[(n.label,n.kind,size_text(n.size)) for n in nav.visible])
            graph.populate([(n.label,n.size) for n in nav.visible[:60]])
        def browse(i):
            if i<0: nav.up()
            elif not nav.activate(i):
                view.selectRow(i)
                return
            draw()
        graph.chosen.connect(browse)
        view.cellDoubleClicked.connect(lambda i,j:browse(i))
        self.button(layout,'Parent',lambda:browse(-1))
        draw()
        box.exec()
