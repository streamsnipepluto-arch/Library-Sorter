"""Review local publishing copy before changing calendar fields."""
from PySide6.QtWidgets import QCheckBox,QLineEdit,QPlainTextEdit
from qt_speakers import dialog
from qt_tools import fill,label,row,table
import post_copy


def show(w,parent,post,working,original,apply):
    import brand_kit
    kit = brand_kit.active(w.directory)
    notes,source = post_copy.subtitles(post)
    box,body,head = dialog(parent,'Generate post copy')
    box.resize(min(980,w.width()-30),min(815,w.height()-30))
    label(head,kit.name,'eyebrow')
    label(body,('Caption source · '+source if source else 'No usable subtitles. Add a short description of what happens.')+
          '   ·   Check names and claims before publishing.','guide')
    top = row(body)
    label(top,'Subject')
    subject = QLineEdit(working)
    top.addWidget(subject,1)
    brief = QPlainTextEdit()
    brief.setPlainText(notes)
    brief.setPlaceholderText('Add a detail, a question or a line of dialogue…')
    brief.setMaximumHeight(76)
    body.addWidget(brief)
    view = table(body,['Suggested title','Approach'])
    view.setMinimumHeight(152)
    label(body,'Post title','eyebrow')
    title = QLineEdit()
    body.addWidget(title)
    label(body,'Description','eyebrow')
    description = QPlainTextEdit()
    description.setMaximumHeight(100)
    body.addWidget(description)
    label(body,'Hashtags','eyebrow')
    tags = QLineEdit()
    body.addWidget(tags)
    keep = QCheckBox('Keep existing description and links after the new copy')
    keep.setChecked(bool(original.strip()))
    keep.setVisible(bool(original.strip()))
    body.addWidget(keep)
    info = label(body,'','guide')
    actions = row(body)
    options = []
    active = None
    def count(*_):
        try:
            combined = post_copy.combine(description.toPlainText(),tags.text(),original if keep.isChecked() else '')
            info.setText(f'{len(title.text())} title characters   /   {len(combined)} description characters   ·   Review and save in the calendar.')
        except ValueError as err: info.setText(str(err))
    def select():
        nonlocal active
        i = view.currentRow()
        if i<0: return
        if active is not None:
            options[active] = post_copy.Copy(options[active].angle,title.text(),description.toPlainText(),tags.text())
            view.item(active,0).setText(title.text())
        active = i
        item = options[i]
        title.setText(item.title)
        description.setPlainText(item.description)
        tags.setText(item.tags)
        count()
    def generate():
        nonlocal active
        options[:] = post_copy.suggestions(subject.text(),brief.toPlainText(),kit)
        active = None
        view.blockSignals(True)
        try:
            fill(view,[(o.title,o.angle) for o in options])
            view.selectRow(0)
        finally: view.blockSignals(False)
        select()
    def use():
        if not title.text().strip(): raise ValueError('Enter a title.')
        combined = post_copy.combine(description.toPlainText(),tags.text(),original if keep.isChecked() else '')
        apply(title.text().strip(),combined)
        box.accept()
    w.button(top,'Regenerate',generate)
    w.button(actions,'Cancel',box.reject)
    actions.addStretch()
    w.button(actions,'Use draft',use,'primary')
    title.textChanged.connect(count)
    tags.textChanged.connect(count)
    keep.toggled.connect(count)
    description.textChanged.connect(count)
    view.itemSelectionChanged.connect(select)
    generate()
    box.open()
    return box
