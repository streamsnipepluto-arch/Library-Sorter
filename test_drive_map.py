"""Read-only scene tests. Fixtures model Windows paths without mounting disks."""
from pathlib import PureWindowsPath as Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock,patch
import archive_index
import drive_map as dm
import storage


def file(name,size):
    return SimpleNamespace(src=Path(name),sig=(0,0,size,0))


def snapshot():
    a=storage.Reading('2026-12-24',1000,500,500,1)
    b=storage.Reading('2026-12-26',1000,0,1000,2)
    return storage.Snapshot(2,{'old':'D:/','new':'D:/','other':'E:/'},
        {'new':Path('D:/'),'other':Path('E:/')},{'old':[a],'new':[b]},
        [],[],None,{'old':'Cold archive','new':'Studio'})


class DriveMapTests(TestCase):
    def test_reused_letter(self):
        s=snapshot()
        old,new,other=dm.cores(s,list(s.drives))
        self.assertEqual(old.mount,new.mount)
        self.assertEqual((old.name,old.state,old.usage),('Cold archive','Offline',.5))
        self.assertEqual((new.name,new.state,new.usage),('Studio','Online',0))
        self.assertIsNone(other.usage)

    def test_failed_read_retains_date(self):
        s=snapshot()
        s.measured+=1
        self.assertEqual(dm.cores(s,['new'])[0].state,'Last known')

    def test_nickname_from_archive(self):
        from pathlib import Path as Local
        with TemporaryDirectory() as tmp:
            folder=Local(tmp)
            with patch.object(storage.volumes,"online",return_value={}):
                archive_index.inventory(folder)
            archive_index.nickname(folder,'demo','Media')
            fs=MagicMock()
            fs.scan.return_value=([],[])
            with patch.object(storage.volumes,"online",return_value={}):
                result=storage.collect(folder,[],fs,lambda _:None)
            self.assertEqual(result.names['demo'],'Media')

    def test_recursive_totals(self):
        root=dm.hierarchy(Path('D:/'),[file('D:/Studio/RAW/a.cr3',10),
            file('D:/studio/RAW/b.cr3',15),file('D:/Studio/direct.wav',2),
            file('D:/notes.txt',7),file('E:/extra.txt',99),file('D:/../bad.txt',38)])
        self.assertEqual((root.count,root.size),(4,34))
        studio=root.entries()[0]
        self.assertEqual((studio.count,studio.size),(3,27))
        self.assertEqual(studio.entries()[0].size,25)

    def test_lazy_folders_and_pagination(self):
        root=dm.hierarchy(Path('D:/'),[file(f'D:/A/{i}.jpg',1) for i in range(101)])
        ui=dm.Map.__new__(dm.Map)
        ui.nodes,ui.pending,ui.pages={},{},{}
        ui.tree=MagicMock()
        ui.tree.insert.side_effect=map(str,range(1000))
        ui.populate('',root.entries())
        self.assertEqual(len(ui.nodes),1)
        ui.tree.focus.return_value='0'
        ui.expand(None)
        ui.expand(None)
        self.assertEqual(len(ui.nodes),101)
        ui.tree.focus.return_value=next(iter(ui.pages))
        ui.more(SimpleNamespace(keysym='Return'))
        self.assertEqual(len(ui.nodes),102)
        self.assertFalse(ui.pages)

    def test_layout_and_selection(self):
        s=snapshot()
        items=dm.cores(s,['old','new','other'])
        for count in range(1,7):
            ui=dm.Map.__new__(dm.Map)
            ui.root=None
            ui.choose=MagicMock()
            subset=(items*2)[:count]
            ui.hits,markers=dm.draw(MagicMock(),subset,'new',452,355)
            for core,x,y,r in dm.layout(subset,452,355):
                ui.click(SimpleNamespace(x=x,y=y))
                ui.choose.assert_called_with(core.uid)
            for _,x,y,right,bottom in ui.hits:
                self.assertTrue(0<=x<right<=452 and 0<=y<bottom<=355)

    def test_no_links_for_disconnected_archive(self):
        s=snapshot()
        hits,markers=dm.draw(MagicMock(),dm.cores(s,['new','old']),'new',700,460)
        self.assertEqual(len(hits),2)
        self.assertFalse(markers)

    def test_pause_and_hide_cancel_animation(self):
        ui=dm.Map.__new__(dm.Map)
        ui.canvas=MagicMock()
        ui.pause=MagicMock()
        ui.canvas.winfo_ismapped.return_value=True
        ui.markers=[(1,(50,20),(150,90))]
        ui.motion=True
        ui.phase=0
        ui.animate()
        ui.toggle()
        ui.canvas.after_cancel.assert_called_once()
        self.assertIsNone(ui.timer)
        ui.toggle()
        ui.stop()
        self.assertIsNone(ui.timer)
        ui.canvas.winfo_ismapped.return_value=False
        ui.animate()
        self.assertIsNone(ui.timer)

    def test_page_wrap(self):
        ui=dm.Map.__new__(dm.Map)
        ui.items=[SimpleNamespace(uid=str(i)) for i in range(8)]
        ui.first=6
        ui.choose=MagicMock()
        ui.turn(1)
        ui.choose.assert_called_with('0')
        ui.first=0
        ui.turn(-1)
        ui.choose.assert_called_with('6')
