"""Review a fixed command sequence before authorizing project execution."""
import shlex
import subprocess
import os

from PySide6.QtWidgets import QCheckBox, QDialog, QInputDialog, QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget

import migration_readiness as engine
import qt_migration_prevention as prevention
import qt_migration_knowledge as knowledge
from qt_project_backup import destination
from qt_tools import label, panel, row

WARNING = ('Only run trusted code. A temporary copy is not a sandbox. Builds and launches can access '
           'your files and network with your permissions.')


def launch(w,box,previous):
    def choose(found):
        plan,inventory = found
        names = sorted(inventory.targets,key=lambda n:(n.split('/')[-1] not in
                       ('main.py','app.py','main.js','index.js','Cargo.toml'),n))
        entry,ok = QInputDialog.getItem(w,'Build and launch','Entry file or project',names,0,False)
        if not ok:
            return
        source,ok = QInputDialog.getItem(w,'Package files','Choose a dependency source',
                                       ['No prepared packages','Use a provisioned folder'],0,False)
        if not ok:
            return
        folder = None
        if source.startswith('Use'):
            folder = destination(w,'Choose the environment folder containing provision.json')
            if not folder:
                return
        w.job('Check entry, tool and package evidence',lambda p,c:engine.preview(plan,entry,folder,p,c,directory=w.directory),
              lambda review:show(w,review),True)
    box.accept()
    w.job('Discover verification targets',lambda p,c:engine.discover(previous,p,c),choose,True)


def show(w,review,result=None):
    box = QDialog(w)
    box.setWindowTitle('Build and launch readiness')
    box.resize(min(w.width(),1020),min(w.height(),650))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(24,20,24,20)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.35','eyebrow')
    label(layout,'Build and launch readiness','title')
    label(layout,f'{review.kind}    /    {review.entry}')
    cards = row(layout)
    for i,(name,*_) in enumerate(review.steps):
        card = panel(cards)
        label(card,name.upper(),'eyebrow')
        step = result.steps[i] if result else None
        label(card,step.state if step else 'Not run','metric')
        label(card,f'{step.seconds:.2f} s   ·   exit {step.code}' if step and step.code is not None else
              '30 s limit' if name=='Launch' else '180 s limit')
    details = QPlainTextEdit()
    details.setReadOnly(True)
    render = subprocess.list2cmdline if os.name=='nt' else shlex.join
    commands = [render([str(review.tool),*args]) for _,*args in review.steps]
    details.setPlainText(f'Project    {review.report.root}\nPackages    {review.folder or "None supplied"}'
                         f'\nTool SHA-256    {review.tool_hash}\n\n'+'\n\n'.join(commands))
    if result and result.repair:
        repair = result.repair
        tabs = QTabWidget()
        page = QWidget()
        body = QVBoxLayout(page)
        body.setContentsMargins(16,16,16,16)
        body.setSpacing(12)
        label(body,f'{repair.stage.upper()}    /    {repair.signal}','eyebrow')
        label(body,repair.explanation,'metric')
        label(body,'SUGGESTED STEPS','eyebrow')
        for number,action in enumerate(repair.actions,1):
            label(body,f'{number:02}     {action}')
        body.addStretch()
        note = 'Only the beginning and end of the output were sampled. ' if repair.truncated else ''
        label(body,note+'Confirm the cause privately before making changes. No repairs applied.')
        tabs.addTab(page,'Repair plan')
        tabs.addTab(details,'Commands and inputs')
        layout.addWidget(tabs)
    else:
        layout.addWidget(details)
    actions = row(layout)
    if result:
        last = next((s for s in result.steps if s.state!='Passed'),None)
        summary = 'Each command exited successfully. Check the application’s behavior separately.'
        if last:
            summary = {'Not run':'Launch was not requested. Runtime behavior remains unchecked.',
                       'Timed out':'Time limit reached. Check long-running applications manually.',
                       'Failed':f'{last.name} failed. Check the toolchain and dependencies in a separate copy.'}[last.state]
        label(actions,'The receipt includes this plan. Raw command output is discarded.' if result.repair else summary)
        actions.addStretch()
        def save():
            folder = destination(box,'Save a private verification receipt')
            if folder:
                w.report('Receipt saved',str(engine.setup.save(result,folder)))
        w.button(actions,'Save receipt',save,'primary')
        if getattr(w,'directory',None) and knowledge.engine.identify(result):
            w.button(actions,'Compare projects',lambda:knowledge.launch(w,result))
        import qt_migration_build_repair as repairs
        if repairs.engine.options(result):
            w.button(actions,'Try repair',lambda:repairs.choose(w,box,result),'primary')
    else:
        label(layout,WARNING)
        run = QCheckBox('Also launch once after successful checks')
        trust = QCheckBox('I trust this project, tool and package files.')
        layout.addWidget(run)
        layout.addWidget(trust)
        remember = QCheckBox('Record recognized failure signals for local cross-project comparison')
        directory = getattr(w,'directory',None)
        if directory and knowledge.engine.history.tracked(directory,review.report):
            layout.addWidget(remember)
        actions = row(layout)
        summary = prevention.button(w,actions,review.forecast,review,box)
        def start():
            execute = run.isChecked()
            if not trust.isChecked() or not w.confirm('Run trusted project code?',
                    summary+WARNING+'\n\n'+'\n'.join(commands if execute else commands[:-1])):
                return
            record = remember.isChecked()
            def finished(outcome):
                if record and knowledge.engine.identify(outcome):
                    try:
                        knowledge.engine.remember(directory,outcome)
                    except (OSError,ValueError,knowledge.engine.history.sqlite3.Error):
                        w.warn('Checks finished. The failure signal could not be recorded.')
                show(w,review,outcome)
            box.accept()
            w.job('Verify build and launch',lambda p,c:engine.verify(review,p,c,approved=True,launch=execute),
                  finished,True)
        button = w.button(actions,'Run checks',start,'primary')
        button.setEnabled(False)
        trust.toggled.connect(button.setEnabled)
        actions.addStretch()
    w.button(actions,'Close',box.reject)
    box.exec()
