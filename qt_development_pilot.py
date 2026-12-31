"""One-shot development acceptance checks. No project enrollment."""
from pathlib import Path
from PySide6.QtWidgets import (QCheckBox,QDialog,QDialogButtonBox,QFileDialog,
                               QVBoxLayout)
from qt_tools import label,row,table,fill
import development_pilot as pilot


def launch(w,hub):
    def pick(title):
        return QFileDialog.getExistingDirectory(hub,title,'',QFileDialog.ShowDirsOnly |
                                                 QFileDialog.DontResolveSymlinks)
    root = pick('Choose one local development folder')
    if not root:
        return
    box = QDialog(hub)
    box.setWindowTitle('Development pilot')
    layout = QVBoxLayout(box)
    label(layout,'ONE-TIME CHECK   /   05.52','eyebrow')
    label(layout,root)
    label(layout,'Read source and manifests, then compare discovery with a second inventory. '
                 'No registration or backup of your code. Choose a trusted folder.')
    git = QCheckBox('Run local Git commands on trusted checkouts')
    live = QCheckBox('Query owned GitHub repositories with signed-in gh')
    live.setEnabled(False)
    git.toggled.connect(live.setEnabled)
    git.toggled.connect(lambda enabled:None if enabled else live.setChecked(False))
    trial = QCheckBox('Test backup and restore with generated files')
    for option in (git,live,trial):
        layout.addWidget(option)
    label(layout,'The trial creates temporary folders on this PC and in a folder you choose next. '
                 'It removes those temporary files after verification. Use a separate, trusted drive.')
    buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('Continue')
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    layout.addWidget(buttons)
    if box.exec()!=QDialog.Accepted:
        return
    scratch = pick('Choose a scratch folder outside the project tree') if trial.isChecked() else None
    if scratch=='':
        return
    options = dict(git=git.isChecked(),live=live.isChecked(),scratch=scratch)
    hub.accept()
    w.job('Development pilot',lambda p,c:pilot.run(root,p,c,**options),lambda r:show(w,r),True)


def show(w,report):
    s = report.summary
    box = QDialog(w)
    box.setWindowTitle('Development pilot')
    box.resize(min(w.width(),1150),min(w.height(),720))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(24,20,24,20)
    label(layout,'DEVELOPMENT HUB   /   05.52','eyebrow')
    label(layout,'Development pilot','title')
    label(layout,f"{s['candidates']:,} candidates    /    {s['source_files']:,} source files    /    "
                 f"{s['git_source']}    /    {s['seconds']:.2f} s")
    view = table(layout,['Project','Source files','Git refs','Working tree','Review'])
    fill(view,[(r.path,r.files,r.git,r.work,', '.join(r.issues) or '—') for r in report.rows[:250]])
    if len(report.rows)>250:
        label(layout,'First 250 projects shown. Choose a narrower folder for details.')
    label(layout,'INVENTORY   /   '+s['inventory'].upper(),'eyebrow')
    label(layout,'    ·    '.join(f'{k}: {v}' for k,v in s['review'].items()) or 'No inventory discrepancies detected.')
    label(layout,f"Remote repositories outside this scan: {s['remote_only']}    /    Skips: "+
          (', '.join(f'{k} ({v})' for k,v in s['skipped'].items()) or 'none'))
    label(layout,'Generated restore trial: '+s['trial']+'. Physical acceptance pending. '
                 'Verify real backups separately before changing originals.')
    footer = row(layout)
    def export():
        path,_ = QFileDialog.getSaveFileName(box,'Save counts only','Development-pilot.json','JSON (*.json)')
        if path:
            with Path(path).open('x',encoding='utf-8') as out:
                out.write(report.public())
    w.button(footer,'Save counts only',export)
    footer.addStretch()
    w.button(footer,'Close',box.accept)
    box.exec()
