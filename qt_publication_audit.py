"""Opt-in GitHub verification. No cleanup or Git mutation actions."""
from PySide6.QtWidgets import QDialog,QPlainTextEdit,QVBoxLayout

from qt_tools import combo,field,fill,label,row,table
import publication_audit as engine


def launch(w,parent,group):
    if not group.origin or not w.confirm('Read live GitHub branches?',
            f'Check github.com/{group.origin} using your signed-in GitHub CLI?\n'
            'This requests branch names and tips twice. File paths and local commits stay on this computer. '
            'Configured Git filters can run in trusted checkouts. No fetch, push or removal.'):
        return
    parent.accept()
    w.job('Live publication audit',lambda p,c:engine.audit(group,p,c),
          lambda result:show(w,group,result),True)


def show(w,group,report):
    box = QDialog(w)
    box.setWindowTitle('Live GitHub publication audit')
    box.resize(min(w.width(),1160),min(w.height(),800))
    layout = QVBoxLayout(box)
    label(layout,'DEVELOPMENT   /   05.59','eyebrow')
    label(layout,'GitHub publication','title')
    items = report.entries
    checkouts = [e for e in items if e.path]
    remote = 'Unavailable' if report.remote_count is None else f'{report.remote_count} live branches'
    label(layout,f'{report.repo} · {report.utc} · {remote} · {len(report.remote_only)} remote-only names')
    label(layout,f'{len(checkouts)} checkouts · {sum(e.coverage==engine.PUBLISHED for e in checkouts)} '
          f'with published HEAD · {sum(e.coverage==engine.LOCAL for e in checkouts)} local only · '
          f'{sum(bool(e.changes) for e in checkouts)} with local changes · '
          f'{sum(e.coverage==engine.UNKNOWN or e.changes is None for e in checkouts)} incomplete · '
          f'{report.stashes if report.stashes is not None else "Unknown"} local stashes')
    if report.notes:
        label(layout,' '.join(report.notes))
    label(layout,'Published covers commit history reachable through a live branch. Check local edits, ignored '
          'paths, stashes, submodules and LFS objects separately. No cleanup is authorized.')
    controls = row(layout)
    search = field(controls,'Search checkout, branch or commit')
    mode = combo(controls,['Checkouts','Needs review','Local changes','Local only','Ahead of GitHub',
                           'Diverged','Unknown','Detached HEAD','Other local branches','All'])
    view = table(layout,['Checkout or branch','Status','Same branch','History','Unpublished','Changes','Ignored'])
    info = QPlainTextEdit()
    info.setAccessibleName('Publication evidence and local paths')
    info.setReadOnly(True)
    layout.addWidget(info,1)
    visible = []

    def select():
        n = view.currentRow()
        if not 0<=n<len(visible):
            info.clear()
            return
        e = visible[n]
        lines = [str(e.path or 'No registered checkout'),f'{e.branch or "Detached HEAD"} · {e.head}',
                 f'GitHub same-name tip · {e.remote or e.relation}']
        if e.unpublished is not None:
            lines.append(f'Commits absent from all live branches · {e.unpublished:,} (can overlap across rows)')
        if e.witness:
            lines.append('Published through · '+e.witness)
        elif e.coverage==engine.LOCAL:
            lines.append('No live branch contains this commit. Preserve it before changing the checkout.')
        else:
            lines.append('Coverage unconfirmed. Preserve this checkout and review Git history.')
        if e.relation==engine.UNKNOWN and e.witness:
            lines.append('The same-name branch could not be compared. Another live branch covers this commit.')
        if e.path and e.changes is None:
            lines.append('Working files could not be fully checked.')
        info.setPlainText('\n'.join([*lines,*e.evidence]))

    def render():
        name = mode.currentText()
        query = search.text().strip().casefold()
        visible.clear()
        for e in items:
            if query not in f'{e.path or ""} {e.branch} {e.head} {e.witness} {e.remote}'.casefold():
                continue
            uncertain = e.coverage==engine.UNKNOWN or e.relation==engine.UNKNOWN or (e.path and e.changes is None)
            if (name=='All' or (name=='Checkouts' and e.path) or
                    (name=='Other local branches' and not e.path) or
                    (name=='Detached HEAD' and not e.branch) or (name=='Unknown' and uncertain) or
                    (name=='Needs review' and (uncertain or e.ignored or e.changes or e.relation!='Same tip')) or
                    name in (e.state,e.coverage,e.relation)):
                visible.append(e)
        fill(view,[(e.path.name if e.path else e.branch,e.state,e.relation,
                    'Published' if e.witness else e.coverage,
                    e.unpublished if e.unpublished is not None else '—',
                    e.changes if e.changes is not None else '?' if e.path else '—',
                    e.ignored if e.path and e.changes is not None else '—') for e in visible])
        if visible:
            view.selectRow(0)
        select()
        count.setText(f'{len(visible)} shown')

    footer = row(layout)
    count = label(footer,'')
    footer.addStretch()
    if report.remote_only:
        w.button(footer,'Remote-only names',lambda:info.setPlainText(
            'GitHub branches without a same-name local branch\n'+'\n'.join(report.remote_only)))
    w.button(footer,'Check again…',lambda:launch(w,box,group))
    w.button(footer,'Close',box.reject)
    search.textChanged.connect(render)
    mode.currentIndexChanged.connect(render)
    view.itemSelectionChanged.connect(select)
    render()
    box.exec()
