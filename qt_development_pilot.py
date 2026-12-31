"""One-shot development acceptance checks. No project enrollment."""
from pathlib import Path
from PySide6.QtWidgets import (QCheckBox,QDialog,QDialogButtonBox,QFileDialog,QLineEdit,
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
    label(layout,'ONE-TIME CHECK   /   05.53','eyebrow')
    label(layout,root)
    label(layout,'Read source and manifests, then compare discovery with a second inventory. '
                 'No registration or backup of your code. Choose a trusted folder.')
    expected = QLineEdit()
    expected.setPlaceholderText('Optional expected project folder relative to this root, e.g. UnityProjects/Game')
    layout.addWidget(expected)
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
    options = dict(git=git.isChecked(),live=live.isChecked(),scratch=scratch,diagnose=True,
                   expected=[expected.text()] if expected.text() else [])
    hub.accept()
    w.job('Development pilot',lambda p,c:pilot.run(root,p,c,**options),lambda r:show(w,r),True)


def show(w,report):
    s = report.summary
    box = QDialog(w)
    box.setWindowTitle('Pilot diagnostics')
    box.resize(min(w.width(),1200),min(w.height(),815))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(24,20,24,20)
    label(layout,'DEVELOPMENT HUB   /   05.53','eyebrow')
    title = row(layout)
    label(title,'Pilot diagnostics','title').setWordWrap(False)
    title.addStretch()
    label(title,f"{s['candidates']:,} candidates    /    {s['source_files']:,} source files    /    "
                f"{s['git_source']}").setWordWrap(False)
    label(layout,'    ·    '.join(f'{k.title()} {v:.3f} s' for k,v in s['stage_seconds'].items()))
    if s['changes']:
        label(layout,'Since last run    /    '+'    ·    '.join(f'{n} {k}' for k,n in s['changes'].items()))
    controls = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Find a project or warning')
    controls.addWidget(search)
    only = QCheckBox('Needs review')
    controls.addWidget(only)
    page = label(controls,'')
    page.setWordWrap(False)
    back = w.button(controls,'Previous',lambda:render(offset-100))
    forward = w.button(controls,'Next',lambda:render(offset+100))
    view = table(layout,['Project','Files','Git refs','Working tree','Finding'])
    detail = label(layout,'')
    detail.setMinimumHeight(48)
    offset = 0
    visible = []
    def select():
        i = view.currentRow()
        detail.setText(pilot.diagnostics.guidance(visible[i]) if 0<=i<len(visible) else 'Select a project for next steps.')
    def render(start=0):
        nonlocal offset,visible
        term = search.text().casefold()
        items = [r for r in report.rows if (not only.isChecked() or r.issues)
                 and term in ' '.join((r.path,r.git,r.work,r.hint,*r.issues)).casefold()]
        offset = max(0,start)
        visible = items[offset:offset+100]
        fill(view,[(r.path,r.files,r.git,r.work,', '.join(
            r.hint if issue=='No recognized source' else issue for issue in r.issues) or '—') for r in visible])
        page.setText(f'{offset+1 if visible else 0}–{offset+len(visible)} of {len(items)}')
        back.setEnabled(offset>0)
        forward.setEnabled(offset+100<len(items))
        if visible:
            view.selectRow(0)
        select()
    view.itemSelectionChanged.connect(select)
    search.textChanged.connect(lambda _:render())
    only.toggled.connect(lambda _:render())
    render()
    label(layout,'INVENTORY   /   '+s['inventory'].upper(),'eyebrow')
    label(layout,'    ·    '.join(f'{k}: {v}' for k,v in s['review'].items()) or 'No inventory discrepancies detected.')
    for key in ('No candidates','Incomplete inventory','GitHub unavailable','Trial failed','Volume changed'):
        if key in s['review']:
            label(layout,pilot.diagnostics.GUIDE[key])
    label(layout,f"Remote only: {s['remote_only']}    /    Skips: "+
          (', '.join(f'{k} ({v})' for k,v in s['skipped'].items()) or 'none'))
    trial = 'failed during '+s['trial_failure'] if s['trial_failure'] else s['trial']
    label(layout,'Generated restore trial: '+trial+'. Physical acceptance pending. Verify real backups separately.')
    footer = row(layout)
    def export():
        path,_ = QFileDialog.getSaveFileName(box,'Save counts only','Development-pilot.json','JSON (*.json)')
        if path:
            with Path(path).open('x',encoding='utf-8') as out:
                out.write(report.public())
    def repeat():
        root,_,git,live,scratch,expected = report.scope
        if not w.confirm('Repeat pilot',f'Rescan {root} with the same options?\n'
                         f'Git: {git}   GitHub: {live}\nTrial location: {scratch or "disabled"}'):
            return
        box.accept()
        w.job('Recheck development pilot',lambda p,c:pilot.run(root,p,c,git=git,live=live,scratch=scratch,
              expected=expected,previous=report,diagnose=True),lambda r:show(w,r),True)
    w.button(footer,'Recheck',repeat)
    w.button(footer,'Save counts only',export)
    footer.addStretch()
    w.button(footer,'Close',box.accept)
    box.exec()
