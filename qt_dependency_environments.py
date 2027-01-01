"""05.58 · Review lockfiles before choosing one cache or recovery action."""
from collections import Counter
from PySide6.QtWidgets import QDialog,QPlainTextEdit,QVBoxLayout
import dependency_environments as env
from duplicates import size_text
from qt_tools import combo,fill,label,row,table
from qt_workspace_consolidation import choose,notice


def launch(w,root,group):
    w.job('Compare dependency environments',lambda p,c:env.scan(group,p,c),
          lambda items:show(w,root,group,items),True)


def show(w,root,group,items):
    from qt_git_worktrees import approve
    box = QDialog(w)
    box.setWindowTitle('Shared dependency intelligence')
    box.resize(min(1110,w.width()),min(760,w.height()))
    layout = QVBoxLayout(box)
    label(layout,'DEVELOPMENT   /   05.58','eyebrow')
    label(layout,'Dependency environments','title')
    keys = Counter(i.key for i in items if i.key)
    label(layout,f'{group.host} · {len(items)} checkouts · {len(keys)} npm input sets · '
          f'{sum(v>1 for v in keys.values())} shared sets')
    controls = row(layout)
    label(controls,'Compare from')
    baseline = combo(controls,[i.row.path.name for i in items])
    label(controls,'Review linked branches with tips aged')
    age = combo(controls,['90 days','60 days','30 days'])
    label(layout,'Commit age alone cannot establish inactivity. Close writers and confirm the checkout is idle. '
          'Use one private vault to share stored bytes. Each restored copy uses separate disk space.')
    view = table(layout,['Checkout','Lock SHA','Inputs','Packages','Installed size','Tip age','Review'])
    info = QPlainTextEdit()
    info.setReadOnly(True)
    info.setAccessibleName('Dependency comparison and reconstruction requirements')
    layout.addWidget(info,1)
    footer = row(layout)

    def days():
        return int(age.currentText().split()[0])

    def selected():
        n = view.currentRow()
        if 0<=n<len(items) and view.selectionModel().isRowSelected(n):
            return items[n]

    def selection():
        i = selected()
        cache.setEnabled(bool(i and not i.issue and i.output))
        cleanup.setEnabled(bool(i and i.dormant(days())))
        rebuild.setEnabled(False)
        info.clear()
        if not i:
            return
        lines = [str(i.row.path),i.row.branch or 'Detached HEAD']
        if i.issue:
            lines.append(i.issue)
        elif i.output:
            lines.append(f'{size_text(i.output.repeated)} also present elsewhere. '
                         'Cache saves a full snapshot without removal.')
        else:
            try:
                index = env.lookup(w.directory,group,i)
                lines.append(f'Local record · {index}\nReconstruction rechecks stored bytes before publication.')
                rebuild.setEnabled(True)
            except (OSError,ValueError):
                lines.append('No matching local record. Check the backup dashboard or review npm ci manually.')
        if i.key:
            lines.append(f'Exact inputs in {keys[i.key]} checkout(s) · {i.key}')
        base = items[baseline.currentIndex()]
        if base!=i:
            if base.key and i.key and base.key!=i.key:
                lines.append('Inputs differ. Check the manifest, lockfile and Node settings.')
            lines.extend(env.compare(base,i))
        info.setPlainText('\n'.join(lines))

    def render():
        n = max(view.currentRow(),0)
        fill(view,[(i.row.path.name,i.lock[:10] or '—',i.key[:10] or '—',len(i.versions) or '—',
                    size_text(i.output.size) if i.output else '—',f'{i.days} d' if i.days>=0 else '—',
                    'Manual' if i.issue else 'Review idle' if i.dormant(days()) else
                    'Installed' if i.output else 'Missing') for i in items])
        if items:
            view.selectRow(n)
        selection()

    def prepare(remove):
        item = selected()
        if not item or item.issue or not item.output or (remove and not item.dormant(days())):
            return
        dest = choose(box,'Choose private storage outside your worktrees. Reuse the same vault parent.')
        if dest:
            box.accept()
            w.job('Preview environment cache',lambda p,c:env.actions.preview(
                root,group,item.row,dest,p,c,output=env.MODULES),
                lambda plan:approve(w,plan,environment=item,cache_only=not remove),True)

    def restore():
        i = selected()
        index = env.lookup(w.directory,group,i)
        if w.confirm('Reconstruct from a trusted cache?',f'{index}\n→ {i.row.path/env.MODULES}\n'
                     'Stop writers. Dependencies can contain executable code. Only restore trusted snapshots. '
                     'Existing folders are protected. No package scripts will run.'):
            box.accept()
            w.job('Reconstruct dependencies',lambda p,c:env.reconstruct(root,group,i,w.directory,index,p,c),
                  lambda path:notice(w,'Dependency files verified',f'{path}\nTest the project before relying on it.'),True)

    cache = w.button(footer,'Preview cache…',lambda:prepare(False))
    cleanup = w.button(footer,'Preview idle cleanup…',lambda:prepare(True))
    footer.addStretch()
    rebuild = w.button(footer,'Reconstruct…',restore)
    w.button(footer,'Close',box.reject)
    baseline.currentIndexChanged.connect(selection)
    age.currentIndexChanged.connect(render)
    view.itemSelectionChanged.connect(selection)
    render()
    box.exec()
