"""Review, run and keep one change without modifying the restored project."""
import os
import shlex
import subprocess

from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QInputDialog,
                               QPlainTextEdit, QVBoxLayout)

import migration_build_repair as engine
import migration_build_history as history
from qt_project_backup import destination
from qt_tools import label, panel, row, table, fill


def choose(w,box,before):
    choices = engine.options(before)
    action,ok = QInputDialog.getItem(box,'Trial repair','Change to test',list(choices),0,False)
    if not ok:
        return
    if action=='Prepared dependencies':
        folder = destination(box,'Choose a matching environment containing provision.json')
        if not folder:
            return
        change = dict(folder=folder)
    else:
        root = before.review.report.root
        original,_ = QFileDialog.getOpenFileName(box,'Select the original source in the restored copy',str(root))
        if not original:
            return
        replacement,_ = QFileDialog.getOpenFileName(box,'Select a trusted corrected file')
        if not replacement:
            return
        change = dict(original=original,replacement=replacement)
    box.accept()
    w.job('Review repair inputs',lambda p,c:engine.prepare(before,p,c,**change),
          lambda trial:show(w,trial),True)


def show(w,trial,result=None):
    from qt_migration_readiness import WARNING
    review = trial.review
    box = QDialog(w)
    box.setWindowTitle('Build repair')
    box.resize(min(w.width(),1030),min(w.height(),680))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(24,20,24,20)
    label(layout,'STORAGE   /   MIGRATIONS   /   05.33','eyebrow')
    label(layout,'Repair comparison' if result else 'Review repair','title')
    label(layout,f'{review.kind}    /    {review.entry}    /    {trial.action}')
    original = trial.before
    correction = trial.correction
    if result:
        cards = row(layout)
        for title,value in [('ORIGINAL FAILURE',original.repair.stage),('REVALIDATION',result.outcome),
                            ('LAUNCH',result.after.steps[-1].state)]:
            card = panel(cards)
            label(card,title,'eyebrow')
            label(card,value,'metric')
        view = table(layout,['Stage','Before','After','Elapsed'])
        def status(step):
            return step.state+(f'  ·  exit {step.code}' if step.code is not None else '')
        fill(view,[(a.name,status(a),status(b),f'{b.seconds:.2f} s' if b.state!='Not run' else '—')
                   for a,b in zip(original.steps,result.after.steps)])
        label(layout,'REPAIR EVIDENCE','eyebrow')
        label(layout,original.repair.signal+'    /    '+(correction.relative if correction else str(review.folder)))
        if result.after.repair:
            diagnosis = result.after.repair
            label(layout,diagnosis.explanation+' '+diagnosis.actions[0])
        else:
            label(layout,'The trial copy was discarded. Keep a clean copy to retain the tested inputs. '
                         'Application behavior still needs manual verification.')
        actions = row(layout)
        def save():
            folder = destination(box,'Choose private storage for the comparison')
            if folder:
                w.report('Receipt saved',str(engine.checks.setup.save(result,folder)))
        w.button(actions,'Save comparison',save)
        actions.addStretch()
        if result.passed:
            def keep():
                parent = destination(box,'Choose a parent folder for a new repaired copy')
                if not parent or not w.confirm('Keep a new working copy?',
                        f'{result.outcome}. Launch was {result.after.steps[-1].state.lower()}.\n\n'
                        f'Recreate the reviewed inputs in a new Repaired- folder under {parent}? '
                        'No commands will run. The original stays in place.'):
                    return
                box.accept()
                w.job('Recreate verified inputs',lambda p,c:history.accept(w.directory,result,parent,p,c,approved=True),
                      lambda path:w.report('Working copy created',str(path)),True)
            w.button(actions,'Keep clean copy',keep,'primary')
    else:
        render = subprocess.list2cmdline if os.name=='nt' else shlex.join
        commands = [render([str(review.tool),*args]) for _,*args in review.steps]
        details = QPlainTextEdit()
        details.setReadOnly(True)
        details.setPlainText(f'Original failure    {original.repair.signal}\nProject    {review.report.root}\n'
                             f'Packages    {review.folder or "None"}\nTool SHA-256    {review.tool_hash}\n\n'+
                             '\n'.join(commands)+'\n\n'+(f'{correction.relative}    /    Escaped diff\n{correction.diff}'
                             if correction else f'Package fingerprint    {review.fingerprint}'))
        layout.addWidget(details)
        label(layout,WARNING)
        required = original.repair.stage=='Launch'
        run = QCheckBox('Launch again to recheck the failure' if required else 'Also launch after successful checks')
        trust = QCheckBox('I reviewed and trust the proposed change, project and tools.')
        layout.addWidget(run)
        layout.addWidget(trust)
        directory = getattr(w,'directory',None)
        key = history.tracked(directory,review.report)
        record = QCheckBox('Track trial results, fingerprints, relative names and saved copy path in local history')
        record.setChecked(bool(key))
        if directory:
            layout.addWidget(record)
        if key:
            from qt_migration_build_history import hints
            suggestion = hints(directory,key,history.signature(original))
            if suggestion:
                label(layout,'Previous success for this failure · '+suggestion)
        actions = row(layout)
        def start():
            launch = run.isChecked()
            if not trust.isChecked() or (required and not launch):
                return
            if not w.confirm('Run this repair trial?',WARNING+'\n\n'+'\n'.join(commands if launch else commands[:-1])):
                return
            tracking = directory if record.isChecked() else None
            if tracking and not key:
                if not w.confirm('Track this migration?',f'Save the ZIP and project paths, trial evidence and kept copy locations in local migration history?\n\n{review.report.root}'):
                    return
                history.history.record(tracking,review.report,'Tracked',track=True)
            box.accept()
            w.job('Apply trial and revalidate',lambda p,c:history.execute(tracking,trial,p,c,approved=True,launch=launch),
                  lambda comparison:show(w,trial,comparison),True)
        button = w.button(actions,'Apply and recheck',start,'primary')
        def enable():
            button.setEnabled(trust.isChecked() and (run.isChecked() or not required))
        trust.toggled.connect(enable)
        run.toggled.connect(enable)
        enable()
        actions.addStretch()
    w.button(actions,'Close',box.reject)
    box.exec()
