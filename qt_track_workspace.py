"""Local layout preferences and auxiliary windows for the Tracks editor."""
import json
from pathlib import Path
from PySide6.QtCore import Qt,QSettings
from PySide6.QtWidgets import QWidget,QVBoxLayout,QSplitter,QMenu,QPushButton,QFrame


def divider(parent,orientation):
    split = QSplitter(orientation,parent)
    split.setChildrenCollapsible(False)
    split.setHandleWidth(7)
    split.setStyleSheet('QSplitter::handle {background:#28282b;} QSplitter::handle:hover {background:#919195;}')
    return split


def column(widget):
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0,0,0,0)
    return layout


class Floating(QWidget):
    def __init__(self,panel):
        super().__init__(panel.owner,Qt.Tool|Qt.WindowMinMaxButtonsHint|Qt.WindowCloseButtonHint)
        self.panel = panel
        self.setWindowTitle('Berserk Studios   /   '+panel.title)
        QVBoxLayout(self)

    def closeEvent(self,event):
        self.panel.dock()
        event.accept()


class Panel(QFrame):
    """Move only the controls, keeping the monitor in its original window."""
    def __init__(self,owner,split,title):
        super().__init__()
        self.owner,self.split,self.title = owner,split,title
        self.sizes = None
        self.floating = None
        self.button = QPushButton('Detach')
        self.button.setAutoDefault(False)
        self.button.clicked.connect(self.toggle)
        self.button.setAccessibleName('Detach '+title)
        self.button.setToolTip('Open '+title+' in a separate window')
        split.addWidget(self)

    def toggle(self):
        if self.sizes is not None: return self.dock()
        self.sizes = self.split.sizes()
        size = self.size()
        if self.floating is None: self.floating = Floating(self)
        self.floating.layout().addWidget(self)
        self.button.setText('Dock')
        self.button.setAccessibleName('Dock '+self.title)
        self.button.setToolTip('Return to the track editor')
        self.show()
        area = self.owner.screen().availableGeometry()
        self.floating.resize(min(area.width(),size.width()+24),min(area.height(),max(360,size.height()+50)))
        self.floating.move(area.center()-self.floating.rect().center())
        self.floating.showNormal()
        self.floating.raise_()

    def dock(self):
        if self.sizes is None: return
        sizes,self.sizes = self.sizes,None
        self.split.addWidget(self)
        self.button.setText('Detach')
        self.button.setAccessibleName('Detach '+self.title)
        self.button.setToolTip('Open '+self.title+' in a separate window')
        self.show()
        self.split.setSizes(sizes)
        self.floating.hide()


class Workspace:
    def __init__(self,owner,body,top):
        self.owner = owner
        self.settings = QSettings(str(Path(owner.w.directory)/'tracks-layout.ini'),QSettings.IniFormat)
        self.vertical = divider(owner,Qt.Vertical)
        body.addWidget(self.vertical,1)
        upper = QWidget()
        self.vertical.addWidget(upper)
        self.upper = column(upper)
        self.horizontal = divider(upper,Qt.Horizontal)
        self.upper.addWidget(self.horizontal,1)
        screen = QWidget()
        screen.setMinimumSize(240,120)
        self.horizontal.addWidget(screen)
        self.screen = column(screen)
        self.inspector = Panel(owner,self.horizontal,'Inspector')
        self.timeline = Panel(owner,self.vertical,'Timeline')
        self.timeline.setStyleSheet('QPushButton,QComboBox {padding:6px 10px;}')
        self.lower = column(self.timeline)
        menu = QMenu(owner)
        for name in ('Balanced','Picture','Audio'):
            menu.addAction(name,lambda checked=False,n=name:self.preset(n))
        menu.addSeparator()
        menu.addAction('Toggle inspector window',self.inspector.toggle)
        menu.addAction('Toggle timeline window',self.timeline.toggle)
        menu.addSeparator()
        menu.addAction('Reset workspace',lambda:self.preset('Balanced'))
        button = QPushButton('Workspace')
        button.setMenu(menu)
        button.setAutoDefault(False)
        top.addWidget(button)

    def preset(self,name):
        self.inspector.dock()
        self.timeline.dock()
        t = self.owner.tracks
        t.heights.clear()
        if name=='Audio':
            t.heights.update({k:116 for k in t.occupied if k.startswith('A')})
            t.heights.update({k:43 for k in t.occupied if k.startswith('V')})
        t.visual.setChecked(True)
        t.reflow()
        t.vertical.setValue(0)
        self.horizontal.setSizes([6500,3500])
        self.vertical.setSizes({'Balanced':[4600,5400],'Picture':[6800,3200],'Audio':[3500,6500]}[name])

    def restore(self):
        try:
            state = json.loads(self.settings.value('layout','{}'))
            if not isinstance(state,dict): raise ValueError
            for key in ('horizontal','vertical'):
                pair = state[key]
                if not isinstance(pair,list) or len(pair)!=2 or not all(type(x)==int and 0<x<=65536 for x in pair):
                    raise ValueError
            heights = state['heights']
            if not isinstance(heights,dict) or any(type(h)!=int or not 21<=h<=200 for h in heights.values()):
                raise ValueError
        except (KeyError,TypeError,ValueError):
            return self.preset('Balanced')
        t = self.owner.tracks
        t.heights = heights
        t.reflow()
        self.horizontal.setSizes(state['horizontal'])
        self.vertical.setSizes(state['vertical'])

    def save(self):
        state = dict(horizontal=self.inspector.sizes or self.horizontal.sizes(),
                     vertical=self.timeline.sizes or self.vertical.sizes(),
                     heights=self.owner.tracks.heights)
        self.settings.setValue('layout',json.dumps(state))
        self.settings.sync()
        for panel in (self.inspector,self.timeline):
            if panel.floating: panel.floating.hide()
