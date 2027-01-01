"""Project clip log editor and Source marker navigation."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QIcon,QPixmap
from PySide6.QtWidgets import (QComboBox,QDialog,QDialogButtonBox,QFormLayout,
    QLineEdit,QPlainTextEdit,QSpinBox,QPushButton,QHBoxLayout,QLabel,
    QVBoxLayout,QTreeWidget,QTreeWidgetItem,QHeaderView,QMessageBox)
import clip_catalog as cat
import clip_logging as logs
from qt_cut_playback import clock


def colors(initial,keep=False):
    combo = QComboBox()
    if keep: combo.addItem('Keep existing')
    for label,value in logs.COLORS.items():
        pix = QPixmap(12,12)
        pix.fill(QColor(value) if label!='None' else Qt.transparent)
        combo.addItem(QIcon(pix),label)
    combo.setCurrentText(initial)
    return combo


def buttons(box):
    bar = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
    bar.accepted.connect(box.accept)
    bar.rejected.connect(box.reject)
    return bar


def edit_marker(parent,frame,last,old=None):
    box = QDialog(parent)
    box.setWindowTitle('Edit marker' if old else 'Add source marker')
    form = QFormLayout(box)
    name = QLineEdit(old['name'] if old else 'Marker '+str(frame))
    name.setMaxLength(120)
    name.selectAll()
    form.addRow('Name',name)
    note = QPlainTextEdit()
    if old: note.setPlainText(old['note'])
    note.setMaximumHeight(95)
    form.addRow('Note',note)
    pos = QSpinBox()
    pos.setRange(0,last if last is not None else frame)
    pos.setValue(frame)
    pos.setEnabled(last is not None)
    form.addRow('Source frame (30 fps, from 0)',pos)
    form.addRow(buttons(box))
    try:
        while box.exec():
            try: return logs.marker(pos.value(),name.text(),note.toPlainText(),old['id'] if old else None)
            except ValueError as ex: QMessageBox.warning(box,'Marker',str(ex))
    finally: box.deleteLater()


class LogDialog(QDialog):
    def __init__(self,browser,items):
        super().__init__(browser)
        self.browser = browser
        self.refs = [cat.key(item) for item in items]
        self.one = len(items)==1
        self.previous = browser.logs
        self.target = None
        self.source = browser.p.source
        if not self.one or not self.source or not self.source.item or cat.key(self.source.item)!=self.refs[0]:
            self.source = None
        if self.source: self.source.player.pause()
        self.setWindowTitle('Berserk Studios   /   Clip log')
        body = QVBoxLayout(self)
        title = QLabel(Path(items[0]['rel']).name if self.one else f'{len(items)} recordings')
        title.setTextFormat(Qt.PlainText)
        title.setObjectName('brand')
        body.addWidget(title)
        form = QFormLayout()
        body.addLayout(form)
        row = self.previous.get(self.refs[0],{}) if self.one else {}
        self.color = colors(row.get('color','None') if self.one else 'Keep existing',not self.one)
        form.addRow('Color label',self.color)
        self.words = QLineEdit(', '.join(row.get('keywords',[])))
        self.words.setPlaceholderText('Separate keywords with commas')
        form.addRow('Keywords' if self.one else 'Add keywords',self.words)
        if self.one:
            self.resize(665,470)
            self.notes = QPlainTextEdit()
            self.notes.setMaximumHeight(104)
            self.notes.setPlainText(row.get('notes',''))
            self.notes.setPlaceholderText('Performance, continuity, camera or edit notes')
            form.addRow('Notes',self.notes)
            body.addWidget(QLabel('Source markers   /   Double-click to save and jump'))
            self.markers = list(row.get('markers',[]))
            self.table = t = QTreeWidget()
            t.setRootIsDecorated(False)
            t.setHeaderLabels(['Time','Frame','Marker','Note'])
            t.header().setSectionResizeMode(2,QHeaderView.Stretch)
            t.setColumnWidth(0,112)
            t.setColumnWidth(1,60)
            t.setColumnWidth(3,220)
            body.addWidget(t)
            line = QHBoxLayout()
            body.addLayout(line)
            def action(text,fn):
                btn = QPushButton(text)
                btn.setAutoDefault(False)
                btn.clicked.connect(lambda _:fn())
                line.addWidget(btn)
                return btn
            if self.source:
                action('+ At playhead',lambda:self.edit(True))
            else:
                body.addWidget(QLabel('Open this recording in Source to add or reposition markers.'))
            self.controls = [action('Edit',lambda:self.edit(False)),action('Remove',self.remove),
                             action('Save and jump',self.jump)]
            t.itemDoubleClicked.connect(lambda *_:self.jump())
            self.fill()
        else:
            body.addWidget(QLabel('Existing keywords, notes and markers are kept.'))
        body.addWidget(buttons(self))

    def fill(self,uid=None):
        self.markers.sort(key=lambda m:m['frame'])
        self.table.clear()
        for m in self.markers:
            row = QTreeWidgetItem(self.table,[clock((m['frame']*1000+29)//30),str(m['frame']),m['name'],m['note']])
            if m['id']==uid: self.table.setCurrentItem(row)
        if self.markers and not self.table.currentItem(): self.table.setCurrentItem(self.table.topLevelItem(0))
        for b in self.controls: b.setEnabled(bool(self.markers))

    def edit(self,add):
        i = self.table.currentIndex().row()
        old = None if add else self.markers[i]
        frame = self.source.player.current if add else old['frame']
        m = edit_marker(self,frame,self.source.player.last if self.source else None,old)
        if m:
            if add: self.markers.append(m)
            else: self.markers[i] = m
            self.fill(m['id'])

    def remove(self):
        self.markers.pop(self.table.currentIndex().row())
        self.fill()

    def jump(self):
        self.target = self.markers[self.table.currentIndex().row()]['frame']
        self.accept()

    def accept(self):
        try:
            changes = {}
            for ref in self.refs:
                row = dict(self.previous.get(ref,{}))
                if self.color.currentText() in logs.COLORS: row['color'] = self.color.currentText()
                words = self.words.text()
                if self.one: row.update(notes=self.notes.toPlainText(),markers=self.markers)
                else: words = ','.join([*row.get('keywords',[]),words])
                row['keywords'] = logs.keywords(words)
                changes[ref] = logs.normalize(row)
            self.browser.log_store.save(changes,self.previous)
        except Exception as ex:
            self.target = None
            QMessageBox.warning(self,'Clip log',str(ex))
            return
        super().accept()


class Logging:
    def reload_logs(self):
        self.logs = self.log_store.read()
        source = self.p.source
        if source: source.slider.update()

    def log_dialog(self,items):
        if not items: return
        dlg = LogDialog(self,items)
        accepted = dlg.exec()
        dlg.deleteLater()
        if accepted:
            self.reload_logs()
            self.populate(set(dlg.refs))
            if dlg.target is not None:
                s = self.open(items[0])
                if s:
                    if dlg.target>s.player.last: raise ValueError('Marker is outside this source.')
                    s.player.jump(dlg.target)

    def mark_source(self,s):
        if not s.item: return
        s.player.pause()
        ref = cat.key(s.item)
        mark = edit_marker(s,s.player.current,s.player.last)
        if not mark: return
        row = self.logs.get(ref,{})
        self.log_store.save({ref:dict(row,markers=[*row.get('markers',[]),mark])},self.logs)
        self.reload_logs()
        self.populate({ref})
        s.note.setText(f"Marker saved at frame {mark['frame']} · {mark['name']}")

    def nearby(self,s,forward):
        if not s.item: return
        row = self.logs.get(cat.key(s.item),{})
        m = logs.neighbor(row.get('markers',[]),s.player.current,forward)
        if not m:
            s.note.setText('No further source markers in this direction.')
            return
        if m['frame']>s.player.last: raise ValueError('Marker is outside this source.')
        s.player.jump(m['frame'])
        s.note.setText(f"Frame {m['frame']} · {m['name']}")
