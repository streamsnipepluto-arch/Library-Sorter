"""Destination environment check for a selected portability report."""
from pathlib import Path
from PySide6.QtWidgets import QDialog, QVBoxLayout
from duplicates import size_text
from qt_project_backup import destination
from qt_tools import fill, label, panel, row, table
import destination_compatibility as engine


def launch(w, parent, report):
    target = destination(parent, 'Choose a restore location on this PC')
    if not target:
        return
    folder = Path(target)
    engine.backup.directory(folder)
    approved = engine.resolve(report, folder)
    tools = '\n'.join(f'{name}  ·  {path}' for name, (path, _) in approved.items())
    if tools and not w.confirm('Trust these installed tools?',
            'Run version commands on this PC? Only continue if you recognize and trust each executable. '
            'The selected folder determines free space. A drive from another PC cannot report its installed tools.\n\n'+tools):
        return
    parent.accept()
    w.job('Destination compatibility', lambda p,c: engine.assess(report, folder, approved, p, c),
          lambda result: show(w, report, result), True)


def show(w, report, result):
    box = QDialog(w)
    box.setWindowTitle('Destination compatibility')
    box.resize(min(w.width(), 1060), min(w.height(), 740))
    layout = QVBoxLayout(box)
    layout.setContentsMargins(20, 18, 20, 16)
    label(layout, 'STORAGE   /   DEVELOPMENT   /   05.15', 'eyebrow')
    header = row(layout)
    label(header, 'Destination compatibility', 'title').setWordWrap(False)
    header.addStretch()
    label(header, result.status.upper(), 'eyebrow').setWordWrap(False)
    label(layout, f'{report.origin}    ·    {report.source}')
    label(layout, f'This PC    ·    {result.folder}')
    cards = row(layout)
    for name, value in [('PROJECT SIZE', size_text(result.required) if result.required is not None else 'Unknown'),
                        ('AVAILABLE', size_text(result.free)),
                        ('BLOCKED', sum(c.state == engine.BLOCK for c in result.checks)),
                        ('REVIEW', sum(c.state == engine.REVIEW for c in result.checks))]:
        card = panel(cards)
        label(card, name, 'eyebrow')
        label(card, str(value), 'metric')
    view = table(layout, ['Check', 'Required', 'This PC', 'Result'])
    checks = sorted(result.checks, key=lambda c: (engine.BLOCK, engine.REVIEW, engine.MATCH).index(c.state))
    fill(view, [(c.name, c.required, c.observed, c.state) for c in checks])
    label(layout, 'SELECTED CHECK', 'eyebrow')
    advice = label(layout, '')

    def selection():
        i = view.currentRow()
        advice.setText(checks[i].advice if 0 <= i < len(checks) else '')

    view.itemSelectionChanged.connect(selection)
    view.selectRow(0)
    selection()
    label(layout, 'Space covers project files only. Verify dependencies, access and a trial build before migrating.')
    footer = row(layout)

    def back():
        import qt_project_portability
        box.accept()
        qt_project_portability.show(w, report)

    w.button(footer, 'Back to portability', back)
    footer.addStretch()
    w.button(footer, 'Check again', lambda: launch(w, box, report), 'primary')
    w.button(footer, 'Close', box.reject)
    box.exec()
