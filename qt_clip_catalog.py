"""Project media rating controls, technical details and live filter editor."""
import json
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox,QDialog,QDialogButtonBox,QFormLayout,
    QLineEdit,QSpinBox,QDoubleSpinBox,QCheckBox,QMessageBox,QPushButton,
    QHBoxLayout,QLabel,QSizePolicy)
import clip_catalog as cat
from qt_clip_logging import colors


def smart_dialog(parent,name,rule):
    box = QDialog(parent)
    box.setWindowTitle('Smart bin · Match all conditions')
    layout = QHBoxLayout(box)
    form = QFormLayout()
    layout.addLayout(form)
    title = QLineEdit(name or '')
    title.setMaxLength(60)
    form.addRow('Name',title)
    fields = {}
    def add(k,label,w,get):
        fields[k] = get
        form.addRow(label,w)
    for k,label in [('favorite','Favorites only'),('unrated','Unrated only'),('marked','Has markers')]:
        w = QCheckBox()
        w.setChecked(rule.get(k,False))
        add(k,label,w,w.isChecked)
    for k,label,options in [('usage','Timeline',['Any','Used','Unused']),('kind','Media',['Any','Video','Audio'])]:
        w = QComboBox()
        w.addItems(options)
        w.setCurrentText(rule.get(k,'Any'))
        add(k,label,w,w.currentText)
    w = colors(rule.get('label','Any'))
    w.insertItem(0,'Any')
    w.setCurrentText(rule.get('label','Any'))
    add('label','Clip label',w,w.currentText)
    w = QLineEdit(rule.get('keyword',''))
    add('keyword','Exact keyword',w,w.text)
    for k,label in [('camera','Camera contains'),('codec','Codec contains')]:
        w = QLineEdit(rule.get(k,''))
        add(k,label,w,w.text)
    form = QFormLayout()
    layout.addLayout(form)
    for k,label,limit in [('rating','Minimum stars',5),('width','Minimum width (px)',65535),
                          ('height','Minimum height (px)',65535),('fps','Minimum fps',10000),
                          ('minimum','Minimum seconds',2147483),('maximum','Maximum seconds',2147483)]:
        w = QDoubleSpinBox() if k in ('fps','minimum','maximum') else QSpinBox()
        if isinstance(w,QDoubleSpinBox): w.setDecimals(3)
        w.setRange(0,limit)
        w.setSpecialValueText('Any')
        w.setValue(rule.get(k,0))
        add(k,label,w,w.value)
    note = QLabel('Use Read metadata for technical filters. Unknown values cannot match them.')
    note.setWordWrap(True)
    form.addRow(note)
    buttons = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    form.addRow(buttons)
    while box.exec():
        values = {k:get() for k,get in fields.items()}
        if values['rating'] and values['unrated']:
            QMessageBox.warning(box,'Rating','Clear Unrated only or set Minimum stars to Any.')
            continue
        try: return parent.catalog.save(title.text(),values,name)
        except ValueError as ex: QMessageBox.warning(box,'Smart bin',str(ex))


class Editorial:
    def setup_catalog(self,layout):
        self.catalog = cat.Catalog(self.store)
        line = QHBoxLayout()
        layout.addLayout(line)
        def button(text,fn):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _:self.p.w.safe(fn))
            line.addWidget(b)
            return b
        self.favorite = button('+ Fav',self.toggle_favorite)
        self.favorite.setAccessibleName('Toggle favorite')
        self.favorite.setToolTip('Toggle favorite for selected recordings')
        self.stars = QComboBox()
        self.stars.setAccessibleName('Clip rating')
        self.stars.addItems(['Unrated']+['★'*i for i in range(1,6)])
        self.stars.activated.connect(lambda n:self.p.w.safe(lambda:self.annotate(rating=n)))
        line.addWidget(self.stars)
        self.detail = QLabel()
        self.detail.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.detail.setTextFormat(Qt.PlainText)
        line.addWidget(self.detail,1)
        self.log = button('Log',lambda:self.log_dialog(self.selected()))
        self.details = button('Details',self.show_details)
        button('+ Smart bin',lambda:self.smart())
        self.tree.itemSelectionChanged.connect(self.selection_changed)

    def selected(self):
        return [json.loads(r.data(0,Qt.UserRole)) for r in self.tree.selectedItems()]

    def facts(self,item):
        k = cat.key(item)
        row = dict(self.notes.get(k,{}),**self.logs.get(k,{}))
        if not row.get('camera') and k in self.cameras: return dict(row,camera=self.cameras[k])
        return row

    def selection_changed(self):
        rows = [self.facts(item) for item in self.selected()]
        for w in (self.stars,self.favorite,self.log): w.setEnabled(bool(rows))
        self.details.setEnabled(len(rows)==1)
        self.favorite.setText('✓ Fav' if rows and all(r.get('favorite') for r in rows) else '+ Fav')
        ratings = {r.get('rating',0) for r in rows}
        self.stars.setCurrentIndex(next(iter(ratings)) if len(ratings)==1 else -1)
        self.stars.setPlaceholderText('Mixed' if rows else 'Rate')
        info = cat.summary(rows[0]) if len(rows)==1 else f'{len(rows)} selected' if rows else 'Select a recording'
        self.detail.setToolTip(info)
        self.detail.setText(self.detail.fontMetrics().elidedText(info,Qt.ElideRight,max(10,self.detail.width())))

    def toggle_favorite(self):
        self.annotate(favorite=not all(self.facts(i).get('favorite') for i in self.selected()))

    def annotate(self,**changes):
        items = self.selected()
        if not items: return
        self.catalog.write(items,**changes)
        self.notes,self.rules = self.catalog.read()
        self.populate({cat.key(i) for i in items})

    def smart(self,name=None):
        result = smart_dialog(self,name,self.rules.get(name,{}))
        if result: self.refresh('custom/'+result)

    def remove_smart(self,name):
        if QMessageBox.question(self,'Remove smart bin','Delete this filter? Recordings and ratings stay in place.',
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.catalog.delete(name)
            self.refresh()

    def read_metadata(self,items):
        from qt_shorts import worker
        if not items:
            self.p.note.setText('No new recordings to read.')
            return
        self.p.player.pause()
        if self.p.source: self.p.source.player.pause()
        result = worker(self.p,dict(items=items),'Reading local recording metadata…','clip_catalog.py')
        if not result: return
        facts = result['facts']
        self.catalog.write([i for i in items if cat.key(i) in facts],facts=facts)
        self.notes,self.rules = self.catalog.read()
        self.populate({cat.key(i) for i in self.selected()})
        self.p.note.setText(f'{len(facts)} read · {len(items)-len(facts)} unavailable or unsupported · Existing notes retained')
        return facts

    def show_details(self):
        item, = self.selected()
        row = self.facts(item)
        if not row.get('kind'):
            if not self.read_metadata([item]): return
            row = self.facts(item)
        box = QMessageBox(self)
        box.setWindowTitle('Recording details')
        box.setTextFormat(Qt.PlainText)
        box.setText(item['rel']+'\n\n'+cat.summary(row)+'\n\n'+
                    'Camera   '+(row.get('camera') or 'Unknown')+'\n'+
                    'Recorded tag   '+(row.get('created') or 'Unknown')+'\n'+
                    'Frame rate   '+(row.get('rate') or '—')+'\n'+
                    'Rotation   '+str(row.get('rotation',0))+'°\n'+
                    'Readable audio streams   '+str(row['streams'])+'\n'+
                    'File size   '+format(json.loads(item['signature'])[2],',')+' bytes')
        box.exec()
