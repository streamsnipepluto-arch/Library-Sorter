"""Review saved project metadata and deliberately refresh tracked roots."""
from datetime import datetime
import json
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

import project_registry as registry
from qt_tools import combo, fill, label, panel, row, search_shortcut, table
import volumes

PAGE = 100


def date(stamp):
    return datetime.fromtimestamp(stamp / 1e9).strftime('%Y-%m-%d %H:%M') if stamp else 'Never'


def open_registry(w, selected=None, scan=False):
    directory = w.directory

    def load(progress, cancel):
        if scan:
            registry.refresh(directory, progress, cancel, root_id=selected)
        return registry.roots(directory), registry.records(directory), volumes.online()

    w.job('Refresh project registry' if scan else 'Open project registry', load,
          lambda result: show(w, *result, selected), True)


def track(w, parent, root):
    if not w.confirm('Track development folder', f'{root}\n\nSave local paths, project metadata and '
                     'change history on this PC? Refresh reads names, sizes and timestamps. '
                     'No source contents, Git or GitHub checks.'):
        return
    rid = registry.register(w.directory, root)
    parent.accept()
    open_registry(w, rid, True)


def show(w, roots, projects, mounts, selected=None):
    box = QDialog(w)
    box.setWindowTitle('Development project registry')
    box.resize(min(w.width(), 1160), min(w.height(), 800))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(18, 14, 18, 14)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.05', 'eyebrow')
    header = row(layout)
    label(header, 'Project registry', 'title')
    header.addStretch()
    paths, status = {}, {}
    by_id = {r['id']: r for r in roots}
    for r in roots:
        rid = r['id']
        if r['uid'] in mounts:
            paths[rid] = registry.location(r, mounts)
            status[rid] = r['status']
        else:
            paths[rid] = Path(r['mount'])/r['rel']
            status[rid] = 'Offline'

    def add():
        path = QFileDialog.getExistingDirectory(box, 'Track development folder', '',
                                               QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)
        if path:
            track(w, box, path)

    def refresh():
        box.accept()
        open_registry(w, scope.currentData(), True)

    def forget():
        rid = scope.currentData()
        if rid and w.confirm('Forget tracked folder', f'Remove saved records and history for {paths[rid]}? '
                             'The original files will stay on disk.'):
            registry.forget(w.directory, rid)
            box.accept()
            open_registry(w)

    w.button(header, 'Track folder', add, 'primary')
    scan = w.button(header, 'Refresh all', refresh)
    scan.setEnabled(bool(roots))
    remove = w.button(header, 'Forget folder', forget)
    cards = row(layout)
    metrics = []
    for title in ('SAVED PROJECTS', 'NEW', 'MODIFIED', 'MISSING', 'RETURNED'):
        card = panel(cards)
        label(card, title, 'eyebrow')
        metrics.append(label(card, '—', 'metric'))
    scope = combo(layout, ['All tracked folders'])
    for rid, path in paths.items():
        scope.addItem(f'{path}   ·   {status[rid]}', rid)
    if selected in paths:
        scope.setCurrentIndex(scope.findData(selected))
    summary = label(layout, '')
    bar = row(layout)
    search = QLineEdit()
    search.setPlaceholderText('Search saved path, project type or language')
    search_shortcut(search)
    bar.addWidget(search, 1)
    kind = combo(bar, ['All states', 'New', 'Modified', 'Missing', 'Returned', 'Unchanged', 'Offline'])
    view = table(layout, ['Project', 'Last state', 'Folder scan', 'Files', 'Main language', 'Last seen'],
                 'No matching records.' if roots else 'Track a folder to create your first snapshot.')
    details = QPlainTextEdit()
    details.setReadOnly(True)
    details.setMaximumHeight(138)
    details.setAccessibleName('Project history')
    layout.addWidget(details)
    footer = row(layout)
    count = label(footer, '')
    footer.addStretch()
    matches, page = [], []
    offset = 0

    def selection():
        i = view.currentRow()
        if not 0 <= i < len(page):
            details.clear()
            return
        p = page[i]
        path = paths[p['root']]/p['path']
        lines = [str(path), f'{p["kind"]}   ·   First seen {date(p["first_seen"])}',
                 '   ·   '.join(f'{name} {n}' for name, n in json.loads(p['languages']))]
        for event in registry.history(w.directory, p['id']):
            lines.append(f'{date(event["stamp"])}   ·   {event["action"]}   ·   '
                         f'{event["files"]} files   ·   {event["kind"]}')
        details.setPlainText('\n'.join(lines))

    def render(start):
        nonlocal offset
        offset = start
        page[:] = matches[start:start+PAGE]
        view.blockSignals(True)
        fill(view, [((paths[p['root']]/p['path']).name or str(paths[p['root']]), p['state'],
                     status[p['root']], p['files'], (json.loads(p['languages']) or [['—']])[0][0],
                     date(p['last_seen'])) for p in page])
        if page:
            view.selectRow(0)
        view.blockSignals(False)
        selection()
        previous.setEnabled(start > 0)
        following.setEnabled(start + PAGE < len(matches))
        count.setText(f'{start + bool(page)}–{start+len(page)} of {len(matches):,}')

    def filter_rows():
        rid = scope.currentData()
        remove.setEnabled(rid is not None)
        scan.setText('Refresh folder' if rid else 'Refresh all')
        if rid:
            summary.setText(f'{status[rid]}   ·   Last scan {date(by_id[rid]["scanned"])}')
        else:
            issues = sum(s != 'Complete' for s in status.values())
            summary.setText(f'{len(roots)} tracked folders   ·   {issues} offline or incomplete')
        term = search.text().strip().casefold()
        state = kind.currentText()
        matches[:] = [p for p in projects if (not rid or p['root'] == rid)
                      and (not kind.currentIndex() or p['state'] == state
                           or (state == 'Offline' and status[p['root']] == state))
                      and (not term or term in f"{paths[p['root']]/p['path']} {p['kind']} {p['languages']}".casefold())]
        metrics[0].setText(f'{len(matches):,}')
        for metric, value in zip(metrics[1:], ('New', 'Modified', 'Missing', 'Returned')):
            metric.setText(f'{sum(p["state"] == value for p in matches):,}')
        render(0)

    previous = w.button(footer, 'Previous', lambda: render(offset-PAGE))
    following = w.button(footer, 'Next', lambda: render(offset+PAGE))
    w.button(footer, 'Close', box.reject)
    label(layout, 'Last observed states across filtered records. Offline and incomplete scans retain previous '
          'evidence. Missing means no longer discovered at the saved path.')
    delay = QTimer(box)
    delay.setSingleShot(True)
    delay.timeout.connect(filter_rows)
    search.textChanged.connect(lambda: delay.start(150))
    kind.currentIndexChanged.connect(filter_rows)
    scope.currentIndexChanged.connect(filter_rows)
    filter_rows()
    box.exec()
