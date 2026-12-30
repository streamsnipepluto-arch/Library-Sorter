"""Review exact Python requirements and approve wheel downloads and installation separately."""
from PySide6.QtWidgets import QCheckBox, QDialog, QInputDialog, QPlainTextEdit, QVBoxLayout

import migration_provision as engine
from qt_project_backup import destination
from qt_tools import fill, label, panel, row, table


def launch(w,box,plan):
    names = engine.manifests(plan)
    if plan.holds or not names:
        raise ValueError('Resolve holds and select a project with a pip requirements.txt.')
    name = names[0]
    if len(names)>1:
        name,ok = QInputDialog.getItem(box,'Python setup','Choose one component',list(names),0,False)
        if not ok:
            return
    parent = destination(box,'Choose private storage for a new environment outside the project')
    if not parent:
        return
    box.accept()
    w.job('Verify project and dependencies',lambda p,c:engine.request(plan,name,parent,p,c),
          lambda req:show(w,req),True)


def show(w,req,preview=None):
    box = QDialog(w)
    box.setWindowTitle('Python environment')
    box.resize(min(w.width(),1040),min(w.height(),690))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(22,18,22,18)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.29','eyebrow')
    label(layout,'Review Python installation' if preview else 'Choose a package source','title')
    label(layout,f'{req.report.root}    /    {req.manifest}')
    cards = row(layout)
    for title,value in [('PYTHON',engine.VERSION),('EXACT PINS',len(req.packages)),
                        ('WHEELS',len(preview.wheels) if preview else 'Pending'),('INSTALLATION','Pending')]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,str(value),'metric')
    columns = row(layout)
    left,right = panel(columns,4),panel(columns,6)
    label(left,'SELECT A WHEEL' if preview else 'REQUESTED PACKAGES','eyebrow')
    view = table(left,['Package','Version'])
    fill(view,req.packages)
    label(right,'WHEEL REVIEW' if preview else 'DESTINATION','eyebrow')
    detail = QPlainTextEdit()
    detail.setReadOnly(True)
    right.addWidget(detail)
    label(layout,'Only listed wheels will be installed. Include all required dependencies. The original project stays unchanged.')
    if preview:
        def select():
            index = view.currentRow()
            if 0<=index<len(preview.wheels):
                filename,digest = preview.wheels[index]
                detail.setPlainText(f'{filename}\n\nSHA-256\n{digest}\n\nWheel folder\n{preview.folder}\n\nNew environment\n{preview.target}')
        view.itemSelectionChanged.connect(select)
        view.selectRow(0)
        trust = QCheckBox('I trust these wheels and reviewed their fingerprints. Packages can run code when used.')
        layout.addWidget(trust)
        def install():
            if not trust.isChecked() or not w.confirm('Create a new Python environment?',
                    f'Install {len(req.packages)} reviewed wheels offline and verify dependencies?\n\n{preview.target}'):
                return
            box.accept()
            w.job('Create Python environment',lambda p,c:engine.install(preview,p,c,approved=True),
                  lambda exe:w.report('Python environment verified',
                     f'Choose this interpreter in your editor.\n{exe}\n\nReceipt\n{preview.target/"provision.json"}\n\nBuild and launch remain untested.'),True)
        actions = row(layout)
        primary = w.button(actions,'Create environment',install,'primary')
        primary.setEnabled(False)
        trust.toggled.connect(primary.setEnabled)
    else:
        detail.setPlainText(f'New environment under\n{req.parent}\n\nBase interpreter\n{engine.sys.executable}\n\nUse a trusted local wheel folder or download exact versions from PyPI. Downloaded wheels stay in a separate folder. Installation requires another approval.')
        def local():
            folder = destination(box,'Select a trusted wheel folder outside the project')
            if folder:
                box.accept()
                w.job('Review local wheels',lambda p,c:engine.preview(req,folder,p,c),lambda result:show(w,req,result),True)
        def download():
            if not w.confirm('Download from PyPI?',
                    'Send the listed names and versions to PyPI? Never send private package names. Downloaded wheels will be kept for review.'):
                return
            box.accept()
            w.job('Download exact wheels',lambda p,c:engine.download(req,p,c,approved=True),
                  lambda result:show(w,req,result),True)
        actions = row(layout)
        w.button(actions,'Local wheels',local,'primary')
        w.button(actions,'Download from PyPI',download)
    actions.addStretch()
    w.button(actions,'Cancel',box.reject)
    box.exec()
