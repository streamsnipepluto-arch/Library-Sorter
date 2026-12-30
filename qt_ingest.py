"""Berserk Studios · shared camera, storage and verification console."""
from pathlib import Path
import shutil

from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QComboBox,QDialog,QFileDialog,QLineEdit,QProgressBar,
                               QSpinBox,QTableWidgetItem,QVBoxLayout,QWidget)
from PySide6.QtGui import QPixmap
import berserk_brand as brand
import backup_repair
import card_readiness
import qt_readiness
import qt_identity
import camera_devices
import camera_import as camera
from duplicates import size_text
import ingest
import production_templates
import qt_media
from qt_tools import label,row,field,table,panel
import shoot_workflow as flow
import volumes
import workload_queue as jobs


def show(window):
    if window.worker: raise ValueError('Finish the active operation first.')
    Center(window).exec()


class Center(QDialog):
    def __init__(self,window,suggestion=None):
        super().__init__(window)
        self.setWindowTitle('Berserk Studios   /   Ingest command center')
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(min(window.width()-30,1050),min(window.height()-40,740))
        self.window = window
        self.suggestion = suggestion
        self.directory = window.directory
        self.saved = camera_devices.profiles(self.directory)
        self.layouts = {x.name:x for x in production_templates.load(self.directory)}
        self.sources = []
        self.targets = [None]*3
        self.plan = self.meter = self.running = None
        self.snapshot = None
        outer = QVBoxLayout(self)
        self.editor = QWidget()
        outer.addWidget(self.editor,1)
        layout = QVBoxLayout(self.editor)
        layout.setContentsMargins(0,0,0,0)
        head = row(layout)
        label(head,'').setPixmap(QPixmap(str(brand.LOGO)).scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        label(head,'Ingest','title')
        self.devices = label(head,'')
        self.devices.setWordWrap(False)
        head.addStretch()
        if suggestion:
            self.devices.setText('Incoming shoot · '+suggestion.window)
            window.button(head,'Recent shoots',self.history)
        else:
            window.button(head,'Refresh cards',window.devices.wake.set)
            window.button(head,'Add folder…',self.browse)
            window.button(head,'Recent shoots',self.history)
            qt_identity.controls(self,head)
        cards = row(layout)
        self.metrics = []
        for title in ('CAMERAS SELECTED','NEW COPIES','COPY SIZE','TO RECHECK'):
            part = panel(cards)
            part.setContentsMargins(14,8,14,8)
            label(part,title,'eyebrow')
            self.metrics.append(label(part,'—','metric'))
        self.view = table(layout,['Camera folder','Name','Clock','Card estimate'],
                          'Insert a mounted DCIM card or add a media folder.')
        self.view.setMinimumHeight(108)
        self.view.itemChanged.connect(lambda item:self.invalidate() if item.column()==0 else None)
        shoot = row(layout)
        self.name = field(shoot,'Shoot name, e.g. LA COMIC CON')
        self.name.textChanged.connect(self.invalidate)
        self.recipe = QComboBox()
        self.recipe.addItem('Standard · copies only',flow.Recipe('Standard import','Standard',False,0))
        if suggestion:
            for name in self.layouts:
                if name!='Standard':
                    self.recipe.addItem(name+' · copies only',flow.Recipe('Incoming shoot',name,False,0))
            self.recipe.setCurrentText(suggestion.layout+' · copies only')
        else:
            for r in flow.load(self.directory): self.recipe.addItem(r.name,r)
        shoot.addWidget(self.recipe)
        self.recipe.currentIndexChanged.connect(self.changed)
        self.policy = label(layout,'','guide')
        self.free = [None]*3
        self.paths = []
        self.lines = []
        for i,title in enumerate(('Primary','Backup','Proxies')):
            line = row(layout)
            button = window.button(line,title+'…',lambda n=i:self.browse_target(n))
            button.setFixedWidth(112)
            path = QLineEdit()
            path.setReadOnly(True)
            path.setPlaceholderText('Choose a folder')
            line.addWidget(path,1)
            capacity = label(line,'')
            capacity.setMinimumWidth(240)
            clear = window.button(line,'Clear',lambda n=i:self.set_target(n,None))
            self.lines.append((button,path,capacity,clear))
            self.paths.append(path)
        self.summary = label(layout,'','guide')
        self.progress = QProgressBar()
        outer.addWidget(self.progress)
        self.progress.hide()
        self.status = label(outer,'Select camera folders and preview before copying.')
        footer = row(outer)
        self.stop = window.button(footer,'Stop',window.request_stop)
        self.pause = window.button(footer,'Pause',window.toggle_pause)
        self.now = window.button(footer,'Run now',window.override_idle)
        self.check_button = window.button(footer,'Check cards…',self.check_cards)
        self.check_button.setAutoDefault(False)
        footer.addStretch()
        self.close_button = window.button(footer,'Close',self.reject)
        self.preview_button = window.button(footer,'Preview shoot',self.preview)
        self.review_button = window.button(footer,'Review && approve…',self.review,'primary')
        for b in (self.review_button,self.preview_button,self.stop,self.now,self.pause):
            b.setAutoDefault(False)
        self.close_button.setDefault(True)
        if suggestion:
            self.name.setText(suggestion.title)
            from cross_camera import members,Drift
            offsets = getattr(suggestion,'corrections',())
            for i,g in enumerate(members(suggestion)):
                offset = offsets[i] if offsets else 0
                drift = isinstance(offset,Drift)
                self.add(camera.Source(g.root,g.uid,g.camera,0 if drift else offset),f'{len(g.clips)} selected clips',True)
                if drift:
                    clock = self.view.cellWidget(i,2)
                    clock.setRange(0,0)
                    clock.setSpecialValueText('Drift')
                    clock.setEnabled(False)
                    self.view.item(i,3).setText(f'{len(g.clips)} clips · {offset.caption}')
                cell = self.view.item(i,0)
                cell.setFlags(cell.flags() & ~Qt.ItemIsUserCheckable)
            self.view.setHorizontalHeaderItem(3,QTableWidgetItem('Scope'))
        self.busy(False)
        self.changed()
        self.tick()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(350)

    def reject(self):
        if not self.running: super().reject()

    def check_cards(self):
        sources = tuple(s for i,s in enumerate(self.sources) if self.view.item(i,0).checkState()==Qt.Checked)
        roots = []
        mounts = volumes.online()
        for s in sources:
            root = mounts.get(s.uid)
            if not root or s.path!=root/'DCIM':
                raise ValueError('Check only mounted DCIM cards. Uncheck manual folders.')
            roots.append(str(root))
        if not roots: raise ValueError('Check at least one camera card.')
        if not self.window.confirm('Check entire cards?',
                'Inventory every folder on '+', '.join(roots)+
                ' including files outside DCIM. Read imported files and their recorded copies to verify them. '
                'This can take hours. Paths and hashes stay in local Reports. Nothing is erased.'): return
        self.invalidate()
        self.meter = None
        self.start('Card readiness',lambda p,c:card_readiness.audit(self.directory,sources,p,c),self.checked)

    def checked(self,report):
        self.status.setText('Last check · '+report.checked+' · '+report.filename)
        self.summary.setText('Two separate copies verified per file at last check. Rerun after changes.'
                             if report.covered else 'Keep your originals. Resolve review items and check again.')
        if qt_readiness.show(self,report):
            self.start('Planning backup repair',
                       lambda p,c:backup_repair.prepare(self.directory,report,p,c),self.review_repair)

    def review_repair(self,plan):
        if not plan.ready:
            self.window.report('Repair unavailable',plan.review())
            return
        if not self.window.review_text('Review missing copies',plan.review(),'Repair missing copies'):
            self.status.setText('Repair declined. No copies made.')
            return
        self.invalidate()
        self.meter = None
        def finished(batch):
            self.window.devices.wake.set()
            self.window.staged = None
            self.status.setText(f'{len(plan.copies):,} repairs verified · Recovery / {batch}')
            self.summary.setText('Checking all cards again. Keep your originals.')
            sources = tuple(camera.Source(Path(root)/'DCIM',uid,'Card') for uid,root in plan.report.roots.items())
            self.start('Card readiness',lambda p,c:card_readiness.audit(self.directory,sources,p,c),self.checked)
        self.start('Backup repair',lambda p,c:backup_repair.execute(self.directory,plan,p,c),finished)

    def history(self):
        rows = ingest.recent(self.directory,25)
        lines = ['Last recorded state only. Check Recovery before retrying unfinished work.','']
        lines.extend('   /   '.join(r) for r in rows)
        if not rows: lines.append('No workflow reports yet.')
        self.window.report('Recent shoots','\n'.join(lines))

    def add(self,source,estimate,checked=False):
        if not self.suggestion and any(s.path==source.path and s.uid==source.uid for s in self.sources): return
        i = len(self.sources)
        self.sources.append(source)
        self.view.insertRow(i)
        cell = QTableWidgetItem(str(source.path))
        cell.setToolTip(str(source.path))
        cell.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.view.setItem(i,0,cell)
        name = QLineEdit(source.label)
        name.setFixedWidth(155)
        clock = QSpinBox()
        clock.setRange(-86400,86400)
        clock.setSuffix(' s')
        clock.setValue(source.seconds)
        self.view.setCellWidget(i,1,name)
        self.view.setCellWidget(i,2,clock)
        self.view.setItem(i,3,QTableWidgetItem(estimate))
        name.textChanged.connect(self.invalidate)
        clock.valueChanged.connect(self.invalidate)

    def browse(self):
        path = QFileDialog.getExistingDirectory(self,'Choose camera media')
        if path:
            folder = Path(path)
            self.add(camera.Source(folder,volumes.key(folder)[0],folder.name),'Check in preview',True)

    def browse_target(self,i):
        path = QFileDialog.getExistingDirectory(self,'Choose destination')
        if path: self.set_target(i,Path(path))

    def set_target(self,i,path):
        target = jobs.folder(path) if path else None
        self.free[i] = shutil.disk_usage(path).free if path else None
        self.targets[i] = target
        self.paths[i].setText(str(path or ''))
        self.paths[i].setToolTip(str(path or ''))
        self.invalidate()

    def changed(self):
        recipe = self.recipe.currentData()
        for widget in self.lines[2]: widget.setVisible(bool(recipe.limit))
        self.policy.setText(recipe.layout+' layout   /   Backup '+('required' if recipe.backup else 'optional')+
            (f'   /   {recipe.limit}px video proxies · additional space varies' if recipe.limit else ''))
        self.invalidate()

    def invalidate(self):
        self.plan = None
        count = sum(bool(self.view.item(i,0) and self.view.item(i,0).checkState()==Qt.Checked) for i in range(len(self.sources)))
        self.metrics[0].setText(str(count))
        for metric in self.metrics[1:]: metric.setText('—')
        self.review_button.setEnabled(False)
        self.summary.setText('Preview includes matching companions. Check every source and destination before approval.'
                             if self.suggestion else 'Preview calculates new copies for each destination. Cards stay untouched.')
        self.status.setText('Ready for preview.')
        for i,(_,path,capacity,_) in enumerate(self.lines):
            if not path.text():
                capacity.setText('No backup selected' if i==1 else 'No folder selected')
                continue
            capacity.setText(size_text(self.free[i])+' free at selection')
        if self.targets[0] and self.targets[1] and self.targets[0]['uid']==self.targets[1]['uid']:
            self.summary.setText('Backup needs a separate volume.')

    def busy(self,state):
        self.editor.setEnabled(not state)
        self.check_button.setVisible(not state and not self.suggestion)
        self.close_button.setEnabled(not state)
        self.preview_button.setEnabled(not state)
        self.review_button.setEnabled(not state and self.plan is not None)
        for item in (self.pause,self.stop,self.progress): item.setVisible(state)
        self.now.hide()
        self.progress.setRange(0,0)

    def start(self,title,fn,done):
        if self.window.worker: raise ValueError('Another operation is running.')
        self.running = title
        self.busy(True)
        def complete(result):
            self.running = None
            self.busy(False)
            done(result)
        self.window.job(title,fn,complete,True,verification=title in ('Shoot workflow','Card readiness','Planning backup repair','Backup repair','Comparing media','Indexing media'))
        self.refresh_progress()

    def refresh_progress(self):
        w = self.window
        self.status.setText(w.status.text())
        self.now.setVisible(not w.run_now.isHidden())
        self.pause.setText(w.pause.text())
        self.pause.setEnabled(w.pause.isEnabled())
        self.stop.setEnabled(w.cancel.isEnabled())
        if self.meter:
            count,size = self.meter.done
            if self.meter.files:
                self.progress.setRange(0,1000)
                self.progress.setValue(int(1000*(size/self.meter.total if self.meter.total else count/self.meter.files)))
                self.progress.setFormat(f'{count:,} / {self.meter.files:,} new copies verified · {size_text(size)} / {size_text(self.meter.total)}')
            else: self.progress.setFormat('Rechecking or preparing proxies')
        else: self.progress.setFormat(self.running)

    def tick(self):
        if self.running:
            if self.window.worker:
                self.refresh_progress()
                return
            self.running = None
            self.busy(False)
            self.invalidate()
            self.status.setText(self.window.status.text())
        if self.suggestion: return
        monitor = self.window.devices
        self.devices.setText(monitor.status[:40])
        if self.snapshot==monitor.latest: return
        cards = [d for d in monitor.latest if d.hint]
        initial = not self.sources
        if self.plan:
            self.invalidate()
        self.snapshot = monitor.latest
        for d in cards:
            path = d.root/'DCIM'
            title,seconds,preset = self.saved.get(d.uid,(d.hint+' '+d.uid[-8:],0,d.workflow))
            estimate = ('Unknown' if d.fresh is None else f'{d.fresh:,} new/changed')+' · '+size_text(d.size)+' total'
            index = next((i for i,s in enumerate(self.sources) if (s.uid,s.path)==(d.uid,path)),None)
            if index is None:
                self.add(camera.Source(path,d.uid,title,seconds),estimate)
                if initial and len(cards)==1 and preset:
                    self.recipe.setCurrentIndex(max(0,self.recipe.findText(preset)))
            else:
                self.view.item(index,3).setText(estimate)
        for i,s in enumerate(self.sources):
            if s.path.name.lower()=='dcim' and not any(d.uid==s.uid and d.root/'DCIM'==s.path for d in cards):
                self.view.item(i,3).setText('Check connection')

    def preview(self,exclusions=()):
        sources = tuple(camera.Source(s.path,s.uid,self.view.cellWidget(i,1).text().strip(),
                                      self.view.cellWidget(i,2).value())
                        for i,s in enumerate(self.sources) if self.view.item(i,0).checkState()==Qt.Checked)
        recipe = self.recipe.currentData()
        if recipe.layout not in self.layouts: raise ValueError('Workflow template unavailable.')
        if recipe.backup and not self.targets[1]: raise ValueError('Choose a separate backup volume.')
        args = self.directory,sources,self.name.text().strip(),self.layouts[recipe.layout],recipe,tuple(self.targets)
        self.invalidate()
        self.meter = None
        self.start('Planning ingest',lambda p,c:ingest.prepare(*args,p,c,exclusions,self.suggestion),self.prepared)

    def prepared(self,result):
        self.plan,rows = result
        for i,d in enumerate(rows): self.lines[i][2].setText(d.describe())
        plan = self.plan.ingest
        self.metrics[1].setText(f'{len(plan.copies):,}')
        self.metrics[2].setText(size_text(sum(d.needed for d in rows)))
        self.metrics[3].setText(f'{len(plan.matches):,}')
        days = sorted({s.split(' ',1)[0] for s in plan.timeline})
        dates = ' · '.join(days[:3])+(' …' if len(days)>3 else '')
        self.summary.setText(f'Capture groups · {len(plan.timeline):,}   /   {dates} · {len(plan.notes):,} scan notes · '+
                             ('Separate backup volume selected' if len(rows)==2 else 'Primary only · no backup'))
        skipped = len(plan.request.exclusions)
        self.status.setText((f'{skipped:,} excluded by choice · ' if skipped else '')+'Check paths and scan notes in Review & approve.')
        self.review_button.setEnabled(True)

    def review(self):
        plan = self.plan
        if not plan: return
        if plan.videos and not qt_media.installed(): raise ValueError('Install media tools in Browse footage.')
        if not self.window.review_text('Review ingest',plan.review(),'Start verified ingest'): return
        if plan is not self.plan: raise ValueError('Devices changed. Preview again.')
        self.plan = None
        self.meter = ingest.Meter(plan)
        self.start('Shoot workflow',lambda p,c:flow.run(self.directory,plan,p,c,on_verified=self.meter.verified),
                   self.completed)

    def completed(self,result):
        self.window.staged = None
        self.review_button.setEnabled(False)
        for i in range(2):
            if self.targets[i]: self.lines[i][2].setText("Copies verified")
        self.status.setText(result)
        self.summary.setText('Workflow complete. See Recovery for receipts.' if self.suggestion else
                             'Workflow complete. Choose Check cards to verify coverage. See Recovery for receipts.')
