"""05.57 · One trusted repository family and one approved operation at a time."""
from pathlib import Path

from PySide6.QtWidgets import QDialog, QInputDialog, QPlainTextEdit, QVBoxLayout

from duplicates import size_text
from qt_tools import combo, fill, label, panel, row, table
from qt_workspace_consolidation import choose, notice, notes
import project_backup as backup
import worktree_actions as actions
import worktree_review as engine
import dependency_environments as env
import qt_dependency_environments as environments
import qt_publication_audit as publication


def launch(w):
    box = QDialog(w)
    box.setWindowTitle('Git worktrees')
    layout = QVBoxLayout(box)
    label(layout,'DEVELOPMENT   /   05.57','eyebrow')
    label(layout,'Git worktrees','title')
    label(layout,'Select a trusted parent containing hosts, clones and linked worktrees. '
          'Review uses cached Git refs and measures generated files. Configured Git filters can run. '
          'No network fetch, cleanup or installation is requested during review.')
    bar = row(layout)
    def browse():
        root = choose(box,'Choose a trusted parent containing your checkouts')
        if root:
            box.accept()
            start(w,root)
    w.button(bar,'Recovery receipts',lambda:(box.accept(),history(w)))
    w.button(bar,'Cancel',box.reject)
    w.button(bar,'Review worktrees',browse,'primary')
    box.resize(630,250)
    box.exec()


def start(w,root):
    root = Path(root)
    w.job('Review Git worktrees',lambda p,c:engine.scan(root,p,c),
          lambda result:show(w,root,*result),True)


def details(group,item):
    lines = [str(item.path),f'{item.branch or "Detached HEAD"} · {item.head} · {item.changes}']
    if not item.branch:
        lines.append('Containing branches or tags · '+str(len(item.refs)) if item.refs else
                     'No containing branch or tag found. Preserve the commit before changing HEAD.')
    lines.append('Retirement blocked · '+' / '.join(item.blockers) if item.blockers else
                 'Eligible for full backup preview. Confirm the integration branch and stop writers first.')
    for output in item.generated:
        physical = size_text(output.allocated) if output.allocated is not None else 'unknown'
        lines.append(f'{output.name} · {output.count:,} files · {size_text(output.size)} logical · '
                     f'{physical} allocated · {size_text(output.repeated)} also elsewhere · {output.issue}')
    lines.extend(item.refs)
    return '\n'.join(lines)


def show(w,root,groups,warnings,position=0):
    if not groups:
        notes(w,('No accessible hosts. Choose a trusted folder containing the main checkout.',*warnings))
        return
    box = QDialog(w)
    box.setWindowTitle('Git worktrees and dependency reclamation')
    box.resize(min(1190,w.width()),min(840,w.height()))
    layout = QVBoxLayout(box)
    label(layout,'DEVELOPMENT   /   05.57','eyebrow')
    label(layout,'Git worktrees','title')
    group = groups[position]
    bar = row(layout)
    picker = combo(bar,[f'{g.host.name} · {len(g.rows)} checkout(s) · {g.origin or "Local repository"}'
                        for g in groups])
    picker.setCurrentIndex(position)
    if warnings:
        w.button(bar,'Scan notes',lambda:notes(box,warnings))
    live = w.button(bar,'Live GitHub audit…',lambda:publication.launch(w,box,group))
    live.setEnabled(bool(group.origin))
    live.setToolTip('Read current GitHub.com branches for the selected origin using GitHub CLI.')
    w.button(bar,'Rescan',lambda:(box.accept(),start(w,root)))
    label(layout,str(group.host))
    logical,excess = engine.storage(group)
    cards = row(layout)
    for title,value in [('CHECKOUTS',str(len(group.rows))),
                        ('DETACHED',str(sum(not r.branch for r in group.rows))),
                        ('GENERATED',size_text(logical)),('EXTRA LOGICAL COPIES',size_text(excess))]:
        card = panel(cards)
        label(card,title,'eyebrow')
        label(card,value,'metric')
    controls = row(layout)
    label(controls,'Integration branch')
    baseline = combo(controls,['Choose a local branch',*(b.name for b in group.branches)])
    if group.base:
        baseline.setCurrentText(group.base)
    mode = combo(controls,['Checkouts','All local branches','Detached HEAD','Generated folders'])
    label(layout,'Cached origin refs may be stale. Review marks tips at least 90 days old. '
          'Repeated bytes count matching content in other checkouts. Allocation and net savings can differ.')
    view = table(layout,['Location or branch','Role','Merge','Cached origin','Commit age','Generated','Repeated'])
    text = QPlainTextEdit()
    text.setReadOnly(True)
    text.setAccessibleName('Worktree evidence and protection reasons')
    layout.addWidget(text,1)
    text.setMaximumHeight(165)
    footer = row(layout)
    rows = []
    heads = {b.name:b for b in group.branches}
    checkouts = {r.branch:r for r in group.rows if r.branch}

    def selected():
        i = view.currentRow()
        if 0<=i<len(rows) and view.selectionModel().isRowSelected(i):
            return rows[i]
        return None,None

    def selection():
        item,branch = selected()
        retire.setEnabled(bool(item and not item.blockers))
        reclaim.setEnabled(bool(item and item.identity and item.branch and any(
            o.name.split('/')[-1] in actions.CACHES and not o.issue for o in item.generated)))
        if item:
            text.setPlainText(details(group,item))
        elif branch:
            text.setPlainText(f'{branch.name} · {branch.tip}\nNo registered checkout. Branch deletion is unavailable.')
        else:
            text.clear()

    def render():
        items = [(r,heads.get(r.branch)) for r in group.rows]
        if mode.currentIndex()==1:
            items = [(checkouts.get(b.name),b) for b in group.branches]
        elif mode.currentIndex()==2:
            items = [(r,b) for r,b in items if not r.branch]
        elif mode.currentIndex()==3:
            items = [(r,b) for r,b in items if r.generated]
        rows[:] = items
        values = []
        for r,b in items:
            age = f'{b.days} d' if b else '—'
            if b and b.days>=engine.IDLE_DAYS:
                age += ' · Review'
            merge = 'Unknown' if not b or not group.base else (
                'Base' if b.name==group.base else 'Merged' if b.merged else 'Unmerged')
            values.append((b.name if mode.currentIndex()==1 else r.path.name,
                           r.role if r else 'Branch',merge,b.publication if b else '—',age,
                           size_text(sum(o.size for o in r.generated)) if r else '—',
                           size_text(sum(o.repeated for o in r.generated)) if r else '—'))
        fill(view,values)
        if items:
            view.selectRow(0)
        selection()

    def change_family(i):
        box.accept()
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0,lambda:show(w,root,groups,warnings,i))

    def change_base(i):
        if not i:
            baseline.blockSignals(True)
            baseline.setCurrentText(group.base or 'Choose a local branch')
            baseline.blockSignals(False)
            return
        name = group.branches[i-1].name
        box.accept()
        def updated(g):
            changed = list(groups)
            changed[position] = g
            show(w,root,engine.repeated(changed),warnings,position)
        w.job('Compare branch ancestry',lambda p,c:engine.family(group.host,root,p,c,base=name),updated,True)

    def prepare(cache):
        item,_ = selected()
        output = ''
        if cache:
            names = [o.name for o in item.generated if not o.issue and o.name.split('/')[-1] in actions.CACHES]
            output,ok = QInputDialog.getItem(box,'Choose one ignored folder','Generated path',names,0,False)
            if not ok:
                return
        dest = choose(box,'Choose private backup storage outside the projects, preferably another drive')
        if dest:
            box.accept()
            w.job('Check cleanup eligibility',lambda p,c:actions.preview(root,group,item,dest,p,c,output=output),
                  lambda plan:approve(w,plan),True)

    w.button(footer,'Recovery receipts',lambda:(box.accept(),history(w)))
    w.button(footer,'Environments…',lambda:(box.accept(),environments.launch(w,root,group)))
    footer.addStretch()
    reclaim = w.button(footer,'Preview dependency cleanup…',lambda:prepare(True))
    retire = w.button(footer,'Preview retirement…',lambda:prepare(False))
    w.button(footer,'Close',box.reject)
    picker.currentIndexChanged.connect(change_family)
    baseline.currentIndexChanged.connect(change_base)
    mode.currentIndexChanged.connect(render)
    view.itemSelectionChanged.connect(selection)
    render()
    box.exec()


def approve(w,plan,*,environment=None,cache_only=False):
    snap = plan.snapshot
    directory = w.directory
    summary = (f'{plan.action} · {snap.source}\nHost · {plan.group.host}\nBranch · {plan.row.branch}  '
               f'{plan.row.head}\nIntegration · {plan.group.base}\n'
               f'{len(snap.files):,} files · {size_text(snap.total)} logical · '
               f'{size_text(snap.additional)} new backup content\nVault · {snap.vault}')
    if snap.identities[0][0] == snap.identities[1][0]:
        summary += '\nSame volume. Backup storage can consume all potential savings.'
    if plan.output:
        output = next(o for o in plan.row.generated if o.name==plan.output)
        summary += f'\nEstimated allocation before backup · {size_text(output.allocated)}. Net savings may differ.'
    def save(progress,cancel):
        before = env.free(snap.source.parent)
        if environment:
            env.guard(plan.group,environment,cancel)
        index = backup.create(snap,progress,cancel)
        if environment:
            env.remember(directory,plan,environment,index,progress,cancel)
        return index,before

    def created(result):
        index,before = result
        if cache_only:
            notice(w,'Environment cached',f'{index}\nNo files removed. Keep the vault and local reports together.')
            return
        impact = ('Removes only the reviewed ignored folder. Dependencies must be rebuilt or restored.'
                  if plan.output else 'Git will remove this checkout and its private Git administration data. '
                  'The branch and host remain. The file snapshot does not include shared history or private reflogs.')
        prompt = (f'{summary}\nVerified backup · {index}\n\n{impact}\nClose writers. Confirm cached refs '
                  'against your intended remote. This operation can release disk space and cannot be canceled '
                  'once removal starts. Type '+plan.phrase+' to proceed.')
        if not w.confirm('Review removal',prompt):
            return
        phrase,ok = QInputDialog.getText(w,plan.action,'Type '+plan.phrase+' to confirm')
        if not ok or phrase!=plan.phrase:
            notice(w,'No cleanup performed',f'Backup retained at {index}')
            return
        def execute(progress,cancel):
            if environment:
                env.guard(plan.group,environment,cancel)
                if env.lookup(directory,plan.group,environment)!=index:
                    raise ValueError('Cache reference changed. Rescan.')
            start = env.free(snap.source.parent)
            record = actions.execute(plan,index,directory,phrase,progress,cancel)
            end = env.free(snap.source.parent)
            return (f'Receipt · {record}\nBackup · {index}\n'
                    f'Source volume free space change during removal · {env.movement(start,end)}\n'
                    f'Net since backup started · {env.movement(before,end)}\n'
                    'Other disk activity affects both readings. Open Git worktrees → Recovery receipts to recover.')
        w.job('Recheck and execute approved cleanup',execute,
              lambda message:notice(w,'Cleanup complete',message),False)
    impact = 'No files will be removed.' if cache_only else 'Removal requires a separate approval.'
    if w.confirm('Create verified backup?',summary+'\n\nSave a full snapshot including potential private '
                 'files without encryption? '+impact):
        w.job('Create verified snapshot',save,created,True)


def history(w):
    directory = w.directory
    entries,errors = actions.receipts(directory)
    box = QDialog(w)
    box.setWindowTitle('Worktree recovery receipts')
    box.resize(min(w.width(),1050),min(w.height(),610))
    layout = QVBoxLayout(box)
    label(layout,'Recovery receipts','title')
    label(layout,'Receipts are recorded before removal. Confirm the actual state. Recover files creates '
          'a separate folder without the old Git pointer. Recreate checkout requires an unchanged branch.')
    if errors:
        w.button(layout,'Receipt issues',lambda:notes(box,errors))
    view = table(layout,['Original path','Action','Prepared UTC'],'No worktree cleanup receipts.')
    fill(view,[(r['source'],r['action'],r['utc']) for _,r in entries])
    detail = label(layout,'')
    footer = row(layout)

    def select():
        i = view.currentRow()
        r = entries[i][1] if i>=0 and view.selectionModel().isRowSelected(i) else None
        add.setEnabled(bool(r and r['action']==actions.RETIRE))
        recover.setEnabled(bool(r))
        detail.setText(f"{r['host']} · {r['branch']} · {r['head']}\n{r['index']}" if r else '')

    def restore(native):
        record,data = entries[view.currentRow()]
        if native:
            if not w.confirm('Recreate trusted checkout?',f"{data['host']}\n{data['branch']} → {data['source']}\n"
                             'Git filters may run. Only continue with a trusted repository.'):
                return
            fn = lambda p,c:actions.recreate(directory,record,p,c)
        else:
            target = choose(box,'Choose a private parent for a separate recovered copy')
            if not target or not w.confirm('Recover trusted files?',f"{data['index']}\nNew folder under {target}"):
                return
            fn = lambda p,c:backup.restore(Path(data['index']),target,p,c,omit_git_pointer=True)
        box.accept()
        w.job('Recover worktree files',fn,lambda path:notice(w,'Recovered',str(path)),not native)

    recover = w.button(footer,'Recover files',lambda:restore(False))
    add = w.button(footer,'Recreate checkout',lambda:restore(True))
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(select)
    if entries:
        view.selectRow(0)
    select()
    box.exec()
