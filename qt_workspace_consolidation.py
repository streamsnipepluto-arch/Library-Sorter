"""Review a single pair at a time. Move and restore require separate confirmations."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QInputDialog, QLineEdit, QMessageBox,
                               QPlainTextEdit, QVBoxLayout)
from duplicates import size_text
from qt_tools import label, row, table, fill, combo
import workspace_consolidation as engine


def choose(parent, title):
    return QFileDialog.getExistingDirectory(parent,title,'',
        QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)


def notice(w, title, text):
    box = QMessageBox(QMessageBox.Information,title,'',QMessageBox.Ok,w)
    box.setTextFormat(Qt.PlainText)
    box.setTextInteractionFlags(Qt.TextSelectableByMouse)
    box.setText(text)
    box.exec()


def launch(w):
    box = QDialog(w)
    box.setWindowTitle('Workspace consolidation')
    layout = QVBoxLayout(box)
    label(layout,'STORAGE   /   DEVELOPMENT   /   05.56','eyebrow')
    label(layout,'Workspace consolidation','title')
    label(layout,'Choose the parent of trusted local projects. The review hashes working files, including '
          'ignored files, and runs local Git checks. Git can invoke configured filters. Cached refs may be stale.')
    label(layout,'Nothing moves during the scan. Close editors and pause writers before quarantine. '
          'You can also restore a held folder without rescanning.')
    actions = row(layout)

    def start():
        root = choose(box,'Choose a trusted parent containing projects')
        if root and w.confirm('Review trusted projects?', f'{root}\nRun local Git checks and compare files?'):
            box.accept()
            w.job('Compare development workspaces',lambda p,c:engine.scan(root,p,c),
                  lambda result:show(w,root,*result),True)

    w.button(actions,'Receipts and restore',lambda:(box.accept(),history(w)))
    w.button(actions,'Cancel',box.reject)
    w.button(actions,'Review projects',start,'primary')
    box.resize(640,270)
    box.exec()


def describe(p, pair):
    lines = [str(p.path), f'{p.kind} · {p.repo or "No recognized origin"} · {p.branch} {p.head}']
    if pair:
        lines += [f'Keep · {pair.primary.path}',
                  f'Only here {len(pair.unique):,} · Modified {len(pair.modified):,} · '
                  f'Only in primary {len(pair.missing):,} · Matching content {size_text(pair.shared_bytes)}']
        flags = pair.blockers
    else:
        flags = p.blockers
    if pair and p.repo:
        lines.append(f'Primary branch · {pair.primary.branch} {pair.primary.head}')
    if flags:
        lines.append('Keep and review · '+' / '.join(flags))
    elif pair:
        lines.append('Check full backup before considering quarantine. Generated files and Git data require full coverage.')
    else:
        lines.append('Preserve this location. Suggestions favor worktree hosts, then independent copies, main or master and recent edits.')
    lines.extend(p.evidence)
    for name,size,count,unknown,stale in p.generated:
        lines.append(f'Generated candidate · {name} · {size_text(size)} · {count:,} entries · {unknown:,} unknown'
                     +(' · Dependency input newer than folder, check for stale environment' if stale else ''))
    if pair:
        for title,names in [('Only here',pair.unique),('Modified',pair.modified),('Only in primary',pair.missing)]:
            lines.extend(f'{title} · {name}' for name in names[:200])
            if len(names)>200:
                lines.append(f'{len(names)-200:,} more differences. Narrow the workspace for manual review.')
    return '\n'.join(lines)


def show(w, root, groups, warnings):
    box = QDialog(w)
    box.setWindowTitle('Workspace consolidation')
    box.resize(min(w.width(),1180),min(w.height(),810))
    layout = QVBoxLayout(box)
    label(layout,'05.56   /   WORKSPACE CONSOLIDATION','eyebrow')
    label(layout,'Project copies','title')
    label(layout,f'{root} · {sum(map(len,groups)):,} projects · {sum(len(g)>1 for g in groups)} groups with copies')
    label(layout,'Matching bytes exclude Git data and generated folders. Cached refs may be stale. '
          'Quarantine preserves the entire folder and frees 0 B.')
    estimate = label(layout,'')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search path, origin or branch')
    bar.addWidget(search,1)
    scope = combo(bar,['All projects','Groups with copies','Worktrees','Generated folders'])
    def worktrees():
        import qt_git_worktrees
        box.accept()
        qt_git_worktrees.start(w,root)
    w.button(bar,'Git worktrees',worktrees)
    if warnings:
        w.button(bar,'Scan notes',lambda:notes(box,warnings))
    view = table(layout,['Project','Type','Copies','Review','Matching bytes','Generated estimate'],
                 'No matching projects. Scan a trusted parent with Git or package markers.')
    details = QPlainTextEdit()
    details.setReadOnly(True)
    details.setAccessibleName('Evidence and file differences')
    layout.addWidget(details,1)
    footer = row(layout)
    keep = {g[0].key:g[0] for g in groups}
    entries, matches, pairs = [], [], {}
    offset = 0

    def selected():
        i = view.currentRow()
        if 0 <= i < len(entries) and view.selectionModel().isRowSelected(i):
            return entries[i]

    def selection():
        item = selected()
        primary.setEnabled(bool(item and item[1]))
        verify.setEnabled(bool(item and item[1] and not item[1].blockers))
        details.setPlainText(describe(*item) if item else '')

    def render(start):
        nonlocal offset
        offset = start
        page = matches[start:start+100]
        entries[:] = [entry for entry,row_data in page]
        fill(view,[row_data for entry,row_data in page])
        if entries:
            view.selectRow(0)
        previous.setEnabled(start>0)
        following.setEnabled(start+100<len(matches))
        count.setText(f'{start+bool(page)}–{start+len(page)} of {len(matches):,}')
        selection()

    def refresh():
        query = search.text().casefold()
        mode = scope.currentIndex()
        matches.clear()
        for group in groups:
            if mode == 1 and len(group)<2:
                continue
            for p in group:
                if mode == 2 and p.kind not in ('Worktree host','Linked worktree'):
                    continue
                if mode == 3 and not p.generated:
                    continue
                if query not in f'{p.path} {p.repo} {p.branch}'.casefold():
                    continue
                lead = keep[p.key]
                if p.path not in pairs:
                    pairs[p.path] = engine.compare(p,lead) if lead is not p else None
                pair = pairs[p.path]
                status = ('Keep' if len(group)==1 else 'Primary') if not pair else (
                    'Review' if pair.blockers else 'Needs full backup check')
                values = (p.path.name,p.kind,str(len(group)),status,
                             size_text(pair.shared_bytes) if pair else '—',
                             size_text(sum(i[1] for i in p.generated)))
                matches.append(((p,pair),values))
        potential = sum(pair.shared_bytes for (_,pair),_ in matches if pair and not pair.blockers)
        estimate.setText(f'Potential duplicate content in this view · {size_text(potential)} before full checks. '
                         'Blocked copies excluded. No physical space guarantee.')
        render(0)

    def designate():
        p,_ = selected()
        keep[p.key] = p
        pairs.clear()
        refresh()

    def check():
        _,pair = selected()
        location = choose(box,'Choose a trusted full project vault or its parent')
        if location:
            box.accept()
            w.job('Check complete workspace and full backup',
                  lambda p,c:engine.verify(pair,location,p,c),lambda plan:approve(w,plan),True)

    count = label(footer,'')
    previous = w.button(footer,'Previous',lambda:render(offset-100))
    following = w.button(footer,'Next',lambda:render(offset+100))
    primary = w.button(footer,'Use as primary',designate)
    verify = w.button(footer,'Check full backup…',check,'primary')
    footer.addStretch()
    w.button(footer,'Receipts and restore',lambda:(box.accept(),history(w)))
    w.button(footer,'Close',box.reject)
    view.itemSelectionChanged.connect(selection)
    search.textChanged.connect(refresh)
    scope.currentIndexChanged.connect(refresh)
    refresh()
    box.exec()


def notes(parent, warnings):
    box = QDialog(parent)
    box.setWindowTitle('Discovery limits and skipped locations')
    layout = QVBoxLayout(box)
    text = QPlainTextEdit()
    text.setReadOnly(True)
    text.setPlainText('\n'.join(warnings))
    layout.addWidget(text)
    box.resize(720,430)
    box.exec()


def approve(w, plan):
    source = plan.pair.candidate.path
    message = (f'Keep unchanged · {plan.pair.primary.path}\nMove entire project · {source}\n'
               f'Verified full snapshot · {plan.index}\n{plan.count:,} files · {size_text(plan.size)}\n\n'
               'Moves all files including ignored files and Git data to a unique .library-sorter-hold- '
               'folder beside the original. Nothing is deleted. This frees 0 B. '
               'References, registry entries and schedules using the old path can break. '
               'Close editors, stop writers and confirm you have tested recovery.')
    if not w.confirm('Quarantine this workspace?',message):
        return
    typed,ok = QInputDialog.getText(w,'Confirm folder name','Type the exact folder name to move')
    if ok and typed == source.name:
        directory = w.directory
        w.job('Recheck and quarantine project',lambda p,c:engine.quarantine(plan,directory,p,c),
              lambda r:notice(w,'Workspace quarantined',
                    f'{r.held}\nReceipt · {r.record}\nUse Workspace consolidation → Receipts and restore to undo.'),True)
    elif ok:
        notice(w,'Nothing moved','The folder name did not match.')


def history(w):
    directory = w.directory
    entries,errors = engine.receipts(directory)
    box = QDialog(w)
    box.setWindowTitle('Workspace quarantine receipts')
    box.resize(min(w.width(),980),min(w.height(),650))
    layout = QVBoxLayout(box)
    label(layout,'Receipts and restore','title')
    label(layout,'Only restore trusted receipts. The original path must be free and held files must match.')
    if errors:
        w.button(layout,'Unreadable receipts',lambda:notes(box,errors))
    view = table(layout,['Original path','Created UTC','Current location'],'No quarantine receipts.')
    fill(view,[(str(r.original),r.created,engine.state(r)) for r in entries])
    detail = label(layout,'')
    detail.setTextInteractionFlags(Qt.TextSelectableByMouse)

    def select():
        i = view.currentRow()
        r = entries[i] if i>=0 and view.selectionModel().isRowSelected(i) else None
        undo.setEnabled(bool(r and engine.state(r)=='Quarantined'))
        detail.setText(f'Held · {r.held}\nPrimary · {r.primary}\nBackup · {r.index}\nReceipt · {r.record}' if r else '')

    def recover():
        r = entries[view.currentRow()]
        if w.confirm('Restore original workspace?',f'Move {r.held}\nback to {r.original}?'):
            box.accept()
            w.job('Restore held workspace',lambda p,c:engine.restore(directory,r,p,c),
                  lambda path:notice(w,'Workspace restored',str(path)),True)

    actions = row(layout)
    undo = w.button(actions,'Restore original',recover,'primary')
    w.button(actions,'Close',box.reject)
    view.itemSelectionChanged.connect(select)
    if entries:
        view.selectRow(0)
    select()
    box.exec()
