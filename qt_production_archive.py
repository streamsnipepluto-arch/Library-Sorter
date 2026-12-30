"""Production project package controls."""
from pathlib import Path
from PySide6.QtWidgets import QDialog,QFileDialog,QListWidget,QVBoxLayout
import production_archive as archive
import production_backups as backups
from qt_tools import row,label,size_text


def summary(meta,total,count):
    return (f"{meta['name']}   /   #{meta['revision']}   ·   {count} files   ·   {size_text(total)}\n"
            f"{len(meta['tracks'])} tracks   ·   {len(meta['warnings'])} dependency warnings\n"
            "Check proprietary formats and absolute links in the editor. External links are never followed.\n"
            + '\n'.join(meta['warnings']))


def create(w,box,revision):
    dialog = QDialog(box)
    dialog.setWindowTitle('Berserk Studios   /   Consolidate production')
    dialog.resize(720,400)
    layout = QVBoxLayout(dialog)
    label(layout,'Timeline originals are included. Add project files, sidecars and asset folders below.')
    label(layout,'Folders include every accepted file inside. Leave generated cache folders out.')
    listing = QListWidget()
    layout.addWidget(listing)
    tools = row(layout)
    def folder():
        path = QFileDialog.getExistingDirectory(dialog,'Include a project folder')
        if path: listing.addItem(path)
    def files():
        listing.addItems(QFileDialog.getOpenFileNames(dialog,'Include files')[0])
    w.button(tools,'Add folder…',folder)
    w.button(tools,'Add files…',files)
    w.button(tools,'Remove',lambda:listing.takeItem(listing.currentRow()))
    tools.addStretch()
    w.button(tools,'Cancel',dialog.reject)
    w.button(tools,'Choose destination…',dialog.accept,'primary')
    try:
        if not dialog.exec(): return
        extras = tuple(Path(listing.item(i).text()) for i in range(listing.count()))
    finally:
        dialog.deleteLater()
    chosen = QFileDialog.getExistingDirectory(box,'Create a new archive inside')
    if not chosen: return
    parent = Path(chosen)
    args = w.directory,revision,extras,parent
    def preview(plan):
        meta,entries,_,_ = plan
        text = summary(meta,sum(sig[2] for _,sig in entries.values()),len(entries))
        text += f'\nNew archive inside {parent}\nCopy only. Interrupted copies stay in .incomplete- folders.\n\n'
        text += '\n'.join(str(path) for path,_ in entries.values())
        if w.review_text('Archive revision',text,'Copy and verify'):
            w.job('Archiving production',lambda p,c:backups.create(*args,plan,p,c),
                  lambda path:w.report('Archive verified',f'{path}\nKeep production.json with Media. Test restore before retiring source drives.'),True)
    box.accept()
    w.job('Reviewing production',lambda p,c:archive.plan(*args,c),preview,True)


def open_package(w,box,restore):
    source = QFileDialog.getExistingDirectory(box,'Choose the folder containing production.json')
    if not source: return
    root = Path(source)
    if not restore:
        def done(meta):
            w.report('Archive verified',summary(meta,sum(x[0] for x in meta['files'].values()),len(meta['files']))+
                     '\nSHA-256 matches the manifest for every file.')
        expected = archive.identity(root)
        def verify(p,c):
            archive.require(archive.identity(root)==expected,'Archive folder changed')
            result = archive.verify(root,p,c)
            archive.require(archive.identity(root)==expected,'Archive folder changed')
            return result
        box.accept()
        w.job('Verifying archive',verify,done,True,verification=True)
        return
    chosen = QFileDialog.getExistingDirectory(box,'Restore into a new folder inside')
    if not chosen: return
    def preview(meta):
        text = summary(meta,sum(x[0] for x in meta['files'].values()),len(meta['files']))
        text += f'\nCopy to a new folder inside {chosen} and save a new revision. Use trusted archives only.\n\n'
        if w.review_text('Restore production',text+'\n'.join(meta['files']),'Restore and verify'):
            w.job('Restoring production',lambda p,c:archive.restore(w.directory,root,Path(chosen),meta,p,c),
                  lambda result:w.report('Production restored',f'{result[0]}\nOpen revision #{result[1]} in Production projects.'),True)
    box.accept()
    w.job('Reading archive',lambda p,c:archive.read(root),preview)
