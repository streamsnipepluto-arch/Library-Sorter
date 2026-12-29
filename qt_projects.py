"""Browse saved timeline revisions without requiring the originals to be mounted."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QListWidget,QPlainTextEdit,QVBoxLayout,QLineEdit
import qt_media
import qt_production_backups
import qt_recovery_media
import qt_production_archive as packages
import media_cache
from qt_tools import row,label
import production_projects as projects


def show(w):
    from qt_multicam import Production
    box = QDialog(w)
    box.setWindowTitle('Berserk Studios   /   Production projects')
    box.resize(800,560)
    layout = QVBoxLayout(box)
    label(layout,'Production projects','title')
    search = QLineEdit()
    search.setPlaceholderText('Filter saved revisions by project name')
    layout.addWidget(search)
    listing = QListWidget()
    layout.addWidget(listing,1)
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    layout.addWidget(detail,1)
    actions = row(layout)
    def inspect():
        open_btn.setEnabled(False)
        archive.setEnabled(False)
        check.setEnabled(False)
        backups.setEnabled(False)
        protect.setEnabled(False)
        entry = listing.currentItem()
        if entry is None:
            detail.setPlainText('No matching revisions. Use Save project in the production timeline.')
            return
        revision,name = entry.data(Qt.UserRole)
        try:
            data = projects.load(w.directory,revision)
            missing = projects.unavailable(data)
        except Exception as error:
            detail.setPlainText(str(error))
            return
        check.setEnabled(True)
        backups.setEnabled(True)
        free = media_cache.released(w.directory,revision,data)
        protect.setText('Protect proxies' if free else 'Release proxies…')
        protect.setEnabled(any(data.get('proxies',[])))
        lines = ['Proxy protection released' if free else 'Proxy links protected','Reconnect unchanged originals and choose Refresh.' if missing else 'Ready to resume',*missing]
        for k,group in enumerate(data['groups'],1):
            lines.append(f'\nGroup {k}')
            for i,start in group:
                lines.append(f"{data['labels'][i]}   {start:+d} ms   ·   {len(data['favorites'][i])} favorites   ·   {data['items'][i]['rel']}")
        detail.setPlainText('\n'.join(lines))
        open_btn.setEnabled(not missing)
        archive.setEnabled(not missing)
        return name,data

    def resume():
        result = inspect()
        if not result or not open_btn.isEnabled(): return
        name,data = result
        if not qt_media.installed():
            detail.setPlainText('Use Browse footage to install the media preview tools first.')
            return
        viewer = Production(w,data['items'],snapshot=data,name=name)
        try: viewer.exec()
        finally:
            viewer.shutdown()
            viewer.deleteLater()
            refresh()

    def refresh():
        listing.blockSignals(True)
        listing.clear()
        for revision,name,date in projects.history(w.directory):
            if search.text().casefold() not in name.casefold(): continue
            listing.addItem(f'{name}    /    #{revision}    ·    {date}')
            listing.item(listing.count()-1).setData(Qt.UserRole,(revision,name))
        listing.setCurrentRow(0)
        listing.blockSignals(False)
        inspect()

    def toggle():
        revision,name = listing.currentItem().data(Qt.UserRole)
        data = projects.load(w.directory,revision)
        free = media_cache.released(w.directory,revision,data)
        if not free and not w.confirm('Release proxy protection?',
                f'{name} #{revision} will no longer prevent proxy cleanup. Other revisions keep their protection. '
                'Check external editor projects first. No files will move.'): return
        media_cache.set_released(w.directory,revision,not free)
        inspect()

    tools = row(layout)
    check = w.button(tools,"Check and recover…",lambda:qt_recovery_media.start(w,box,listing.currentItem().data(Qt.UserRole)[0]))
    archive = w.button(tools,"Archive revision…",lambda:packages.create(w,box,listing.currentItem().data(Qt.UserRole)[0]))
    w.button(tools,"Verify archive…",lambda:packages.open_package(w,box,False))
    w.button(tools,"Restore archive…",lambda:packages.open_package(w,box,True))
    tools.addStretch()
    backups = w.button(actions,"Backups…",lambda:qt_production_backups.start(w,box,listing.currentItem().data(Qt.UserRole)[0]))
    w.button(actions,'Refresh',refresh)
    protect = w.button(actions,'Release proxies…',toggle)
    actions.addStretch()
    w.button(actions,'Close',box.reject)
    open_btn = w.button(actions,'Open revision',resume,'primary')
    search.textChanged.connect(refresh)
    listing.currentRowChanged.connect(inspect)
    listing.itemDoubleClicked.connect(resume)
    try:
        refresh()
        box.exec()
    finally: box.deleteLater()
