"""Review verified candidates without changing an existing production."""
from pathlib import Path
from PySide6.QtWidgets import QComboBox,QDialog,QFileDialog,QPlainTextEdit
import production_recovery as recovery
from qt_tools import label,row
import volumes


def start(w,projects,revision):
    projects.accept()
    run(w,revision)


def run(w,revision,package=None):
    w.job('Checking production media',
          lambda p,c:recovery.scan(w.directory,revision,p,c,package),
          lambda result:review(w,revision,result),True)


def review(w,revision,result):
    data,tracks = result
    box,layout = w.dialog('Berserk Studios   /   Production integrity')
    label(layout,f'Revision #{revision}   /   Media integrity','title')
    label(layout,'A new baseline records today’s bytes for future checks. Only matching SHA-256 copies can be linked.')
    report = QPlainTextEdit()
    report.setReadOnly(True)
    layout.addWidget(report,1)
    lines = []
    choices = {}
    mounts = volumes.online()
    def location(item):
        return str(volumes.resolve(item['uid'],item['rel'],mounts)) if item['uid'] in mounts else item['uid']+' / '+item['rel']
    def browse(index):
        path = QFileDialog.getOpenFileName(box,'Choose a recording to verify')[0]
        if not path: return
        box.accept()
        w.job('Checking selected recording',lambda p,c:recovery.manual(result,index,Path(path),c),
              lambda checked:review(w,revision,checked),True)
    for i,t in enumerate(tracks):
        title = f"{i+1} · {data['labels'][i]}"
        lines.extend([title+'   /   '+t.status,location(data['items'][i]),
                      t.evidence+'   '+t.digest if t.digest else 'No fingerprint. Reconnect the unchanged original or use a trusted archive manifest.'])
        if t.status not in ('Verified','Baseline recorded'):
            if t.digest:
                lines.append(f'{t.checked} indexed candidates considered · {len(t.matches)} verified')
                if t.limited: lines.append('Search limited to 100 candidates per size and extension.')
                lines.extend('Offline · unverified · '+hint for hint in t.offline)
            if t.digest:
                bar = row(layout)
                label(bar,title[:34])
                menu = QComboBox()
                menu.setMinimumContentsLength(28)
                menu.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                menu.addItem('Choose a verified copy…')
                for item in t.matches: menu.addItem(location(item))
                bar.addWidget(menu,1)
                w.button(bar,'Browse…',lambda index=i:browse(index))
                if t.matches: choices[i] = menu
        lines.append('')
    report.setPlainText('\n'.join(lines))
    label(layout,'Missing a match? Refresh Whole PC or index the new folder in Archives. Reconnect offline drives and check again.')
    tools = row(layout)
    def manifest():
        path = QFileDialog.getExistingDirectory(box,'Trusted production archive containing production.json')
        if path:
            box.accept()
            run(w,revision,Path(path))
    w.button(tools,'Use trusted manifest…',manifest)
    w.button(tools,'Check again',lambda:(box.accept(),run(w,revision)))
    tools.addStretch()
    w.button(tools,'Close',box.reject)
    def save():
        selected = {i:tracks[i].matches[menu.currentIndex()-1] for i,menu in choices.items() if menu.currentIndex()}
        if len(selected)!=len(choices): raise ValueError('Choose a copy for every missing track.')
        text = 'Recheck all recordings and save a new revision. Replaced tracks lose their proxy links. No media will move.\n\n'
        text += '\n\n'.join(location(data['items'][i])+'\n→ '+location(item) for i,item in selected.items())
        if not w.review_text('Review recovered links',text,'Save recovered revision'): return
        box.accept()
        w.job('Rechecking production',lambda p,c:recovery.recover(w.directory,revision,result,selected,p,c),
              lambda new:w.report('Media recovered',f'Open revision #{new} in Media catalog → Projects. Original revision #{revision} is unchanged.'),True)
    button = w.button(tools,'Review links…',save,'primary')
    button.setEnabled(bool(choices) and all(i in choices or t.status in ('Verified','Baseline recorded') for i,t in enumerate(tracks)))
    box.exec()
