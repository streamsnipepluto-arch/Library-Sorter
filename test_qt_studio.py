"""Disposable Qt desktop tests, including a real Git fast-forward in a local repository."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
from unittest.mock import patch
import unittest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import qt_desktop as q
import launcher


class StudioTests(unittest.TestCase):
    def test_audio_clock_backlog_and_seek(self):
        from qt_layer_live import AudioClock
        import json
        class Feed:
            def __init__(self,*times): self.times = list(times)
            def canReadLine(self): return bool(self.times)
            def readLine(self):
                ms = self.times.pop(0)
                return json.dumps(dict(ms=ms,clipped=ms==145)).encode()
        clock = AudioClock(100,900)
        self.assertEqual(clock.read(Feed(100,145,190,170)),(190,True))
        self.assertEqual(clock.read(Feed(170,190)),(None,False))
        clock.observe(2)
        self.assertEqual(clock.peak,3)
        for bad in (-1,99,901,True,200.5):
            with self.assertRaises(ValueError): clock.read(Feed(bad))
        self.assertEqual(clock.read(Feed(900)),(900,False))
        self.assertEqual(AudioClock(34,900).read(Feed(50)),(50,False))

    def test_audio_clock_long_timeline(self):
        from qt_layer_live import AudioClock,Player
        from types import SimpleNamespace
        from unittest.mock import Mock
        end = 12*3600000+17
        from PySide6.QtWidgets import QSlider
        slider = QSlider()
        slider.setRange(0,end-1)
        p = SimpleNamespace(playing=True,audit=None,clock=AudioClock(0,end),
                            p=SimpleNamespace(duration=end,slider=slider,position=lambda:None),
                            current=0,last=(end*30-1)//1000,pause=Mock(),pump=lambda:None)
        for ms in range(0,end,7919):
            Player.advance(p,ms)
            self.assertEqual(p.current,ms*3//100)
        Player.advance(p)
        p.pause.assert_not_called()
        Player.advance(p,end)
        self.assertEqual(p.current,p.last)
        self.assertEqual(slider.value(),end-1)
        p.pause.assert_called_once()

    def test_audio_worker_lifetime(self):
        from qt_layer_live import AudioClock,Player
        from types import SimpleNamespace
        from unittest.mock import Mock
        import io
        class Feed(io.BytesIO):
            def readLine(self): return self.readline()
            def canReadLine(self): return self.tell()<len(self.getvalue())
        worker = Feed(b'{"ms":200,"clipped":false}\n{"ms":500,"clipped":true}\n')
        clock = AudioClock(100,1200)
        p = SimpleNamespace(clock=clock,audio=worker,audio_watch=Mock(),advance=Mock(),
                            p=SimpleNamespace(note=Mock()),cadence=SimpleNamespace(index=3),
                            fail=Mock())
        Player.read(p,Feed(b'invalid\n'),'audio')
        p.advance.assert_not_called()
        Player.read(p,worker,'audio')
        p.fail.assert_not_called()
        p.advance.assert_called_once_with(500)
        self.assertEqual(clock.peak,12)
        p.audio_watch.start.assert_called_once_with(6000)
        p.p.note.setText.assert_called_once()
        Player.audio_timeout(p)
        p.fail.assert_called_once()
        p.audio = None
        Player.audio_timeout(p)
        p.fail.assert_called_once()

    def test_layer_live_audio_clock(self):
        from types import SimpleNamespace
        import io,json,miniaudio as ma,audio_review,layer_live,multitrack as mt
        import test_cut_playback,cut_playback
        bundle,parts = test_cut_playback.example(self.root)
        item = cut_playback.Sequence(bundle,parts).rows[2]['item']
        data = mt.initial([dict(start=0,end=400,item=item,trim=1100)],None)
        data['clips'].append(mt.clip('A3',0,400,item,1100))
        data['solo'] = ['A3']
        request = json.dumps(dict(data=data,audio=100)).encode()+b'\n'
        events = []
        play = audio_review.play
        def output(chunks,start,end,notify):
            play(chunks,start,end,notify,[ma.Backend.NULL])
        with patch.object(layer_live.sys,'stdin',SimpleNamespace(buffer=io.BytesIO(request))), \
             patch.object(layer_live,'send',side_effect=events.append), \
             patch.object(audio_review,'play',side_effect=output):
            layer_live.serve()
        times = [e['ms'] for e in events]
        self.assertEqual(times,sorted(set(times)))
        self.assertGreaterEqual(times[0],100)
        self.assertEqual(times[-1],400)

    def test_live_cache_and_composition(self):
        from PySide6.QtGui import QImage,QPainter
        import qt_layer_live as live
        a = QImage(16,9,QImage.Format_RGB32)
        a.fill(0xff0000ff)
        b = QImage(8,9,QImage.Format_RGB32)
        b.fill(0xffff0000)
        layers = [(a,50,50,100),(b,100,0,50)]
        out = QImage(160,90,QImage.Format_RGB32)
        with QPainter(out) as painter: live.draw(painter,out.rect(),layers,16)
        self.assertEqual(out.pixelColor(12,20).blue(),255)
        self.assertLess(abs(out.pixelColor(140,20).red()-128),3)
        cache = live.Cache(900)
        for k in range(100): cache.add(k,layers)
        self.assertEqual(list(cache.frames),[99])
        self.assertEqual(cache.used,864)
        for k in range(40): cache.add(k,[])
        self.assertEqual(len(cache.frames),32)
        self.assertEqual(cache.used,0)

    def test_texture_owner_and_unmap(self):
        from types import SimpleNamespace as Obj
        from unittest.mock import Mock
        import texture_preview as gpu
        from concurrent.futures import Future
        import qt_layer_live as live
        slot = gpu.Slot.__new__(gpu.Slot)
        slot.texture = Obj(width=lambda:8,height=lambda:4)
        slot.resource = object()
        slot.driver = d = Mock()
        d.cuGraphicsMapResources.return_value = (0,)
        d.cuGraphicsSubResourceGetMappedArray.return_value = (0,object())
        d.cuMemcpy2D.return_value = (0,)
        d.cuGraphicsUnmapResources.return_value = (0,)
        array = Obj(shape=(4,8,4),itemsize=1,strides=(32,4,1),nbytes=128,
                    device=Obj(id=0),data=Obj(ptr=123))
        pixels = gpu.Pixels(array)
        self.assertEqual(pixels.sizeInBytes(),128)
        slot.copy(pixels)
        desc = d.cuMemcpy2D.call_args.args[0]
        self.assertEqual((desc.WidthInBytes,desc.Height,desc.srcPitch),(32,4,32))
        d.cuMemcpy2D.return_value = (1,)
        with self.assertRaises(RuntimeError): slot.copy(pixels)
        self.assertEqual(d.cuGraphicsUnmapResources.call_count,2)
        array.device.id = 1
        with self.assertRaises(ValueError): slot.copy(pixels)
        self.assertEqual(d.cuGraphicsMapResources.call_count,2)
        player = Mock(pending=(0,960),future=Future())
        player.future.set_exception(ValueError('Unsupported frame'))
        live.Player.receive_texture(player)
        player.fallback.assert_called_once_with('Unsupported frame')
        player.accept_frame.assert_not_called()

    def test_native_probe_rejects_wrong_output(self):
        from PySide6.QtGui import QImage
        import texture_probe
        img = QImage(16,8,QImage.Format_RGB32)
        img.fill(0xffff0000)
        texture_probe.validate(img,False)
        with self.assertRaises(RuntimeError): texture_probe.validate(img,True)
        img.setPixel(12,4,0xff800080)
        texture_probe.validate(img,True)
        with self.assertRaises(RuntimeError): texture_probe.validate(QImage(),False)

    def test_playback_probe_fixture(self):
        import av,playback_probe
        with av.open(playback_probe.fixture(av)) as source:
            frame = next(source.decode(video=0))
            self.assertEqual((frame.width,frame.height),(160,96))
            self.assertEqual((int(frame.color_range),int(frame.colorspace)),(1,1))
            self.assertAlmostEqual(bytes(frame.planes[0])[0],63,delta=3)

    def test_shared_surface_lifetime(self):
        import gc,os
        import qt_layer_live as live
        with patch.dict(os.environ,LIBRARY_SORTER_TRANSFER='auto'):
            pool = live.Surfaces()
        span = pool.available()
        self.assertGreater(span[1],64)
        header = dict(index=1,width=960,rows=[[4,4,12,0,50,50,100,'CPU']])
        size = live.packet_size(header,(1,960))
        raw,lease = pool.receive(span,0,size)
        raw[:] = bytes(size)
        layers = live.decode(header,raw,lease)
        raw[0] = 143
        self.assertEqual(layers[0][0].pixelColor(0,0).red(),143)
        del raw,lease
        gc.collect()
        self.assertGreaterEqual(pool.available()[0],size)
        cache = live.Cache()
        cache.add((1,960),layers)
        del layers
        self.assertGreaterEqual(pool.available()[0],size)
        self.assertEqual(cache.frames[(1,960)][0][0][0].pixelColor(0,0).red(),143)
        cache.frames.clear()
        gc.collect()
        self.assertEqual(pool.available(),span)
        with self.assertRaises(ValueError): pool.receive(span,4,4)
        with self.assertRaises(ValueError): pool.receive(span,0,span[1]+1)
        with self.assertRaises(ValueError): live.packet_size(header,(2,960))
        with self.assertRaises(ValueError): live.decode(header,b'')
        header['rows'][0][2] = 3
        with self.assertRaises(ValueError): live.packet_size(header,(1,960))

    def test_cuda_surface_packet(self):
        import layer_live,preview_cuda
        from types import SimpleNamespace as Obj
        from unittest.mock import Mock
        reader = Mock(backend='CUDA')
        frame = Obj(width=1920,height=1080,rotation=0)
        picture = Obj(layers=lambda at:[(dict(size=100,x=50,y=50,opacity=100),reader,frame)])
        mapped = Mock()
        mapped.write.return_value = 2880
        header,planes = layer_live.packet(picture,0,960,mapped,64,2000000)
        mapped.write.assert_called_once_with(frame,64,2000000,960,540)
        reader.verify.assert_called_once()
        self.assertEqual(header['rows'],[[960,540,2880,0,50,50,100,'CUDA']])
        self.assertEqual(planes,[])
        frame.format = Obj(name='cuda')
        frame.sw_format = Obj(name='nv12')
        frame.interlaced_frame = False
        frame.color_range,frame.colorspace,frame.color_trc = 1,1,1
        writer = Obj(cp=None,size=2000000)
        with self.assertRaises(ValueError):
            preview_cuda.Mapped.write(writer,frame,64,1000,960,540)
        frame.color_trc = 16
        with self.assertRaises(ValueError):
            preview_cuda.Mapped.write(writer,frame,64,2000000,960,540)

    def test_playback_gap_and_recovery(self):
        from qt_layer_live import Cadence
        c = Cadence()
        c.paint(0,0)
        c.paint(0,.09)  # a repaint is not a new frame
        c.paint(1,.11)
        level = c.choose(0,30,.12)
        self.assertEqual(level,1)
        c.paint(4,.14)
        self.assertEqual(c.choose(level,30,.15),2)
        for i in range(4):
            for f in range(1,31):
                c.paint(4+i*30+f,.14+i+f/30)
            self.assertEqual(c.choose(2,30,1.14+i),2 if i<3 else 1)
        self.assertEqual(c.choose(2,10,6),2)
        self.assertEqual(c.choose(0,25,7),1)

    def test_layer_pressure_and_recovery(self):
        from qt_layer_live import Cadence
        c = Cadence()
        c.paint(0,0)
        c.paint(2,.080)
        self.assertFalse(c.overloaded(.081,1,.032))
        self.assertFalse(c.overloaded(.081,3,.012))
        self.assertTrue(c.overloaded(.081,3,.032))
        self.assertEqual(c.choose(0,29,.081,layers=3,latency=.032),1)
        for i in range(8):
            for n in range(30):
                c.paint(3+i*30+n,.080+i+(n+1)/30)
            level = c.choose(1,30,1.080+i,layers=3,latency=.025 if i<4 else .010)
            self.assertEqual(level,1 if i<7 else 0)

    def test_layer_start_buffer_and_transition(self):
        from qt_layer_live import Cache,Player
        from PySide6.QtGui import QImage
        from types import SimpleNamespace
        frame = QImage(16,9,QImage.Format_RGB32)
        layers = [(frame,50,50,100)]*3
        cache = Cache()
        for i in range(3): cache.add((i,960),layers)
        self.assertFalse(cache.ready(0,960,30))
        self.assertTrue(cache.ready(0,960,2))
        cache.add((3,960),layers)
        self.assertTrue(cache.ready(0,960,30))
        cache.add((4,960),layers[:1])
        self.assertTrue(cache.ready(4,960,30))
        p = SimpleNamespace(cache=cache,sizes=Player.sizes,current=0,playing=False,
                            waiting=True,level=0,adaptive=lambda:False)
        self.assertTrue(Player.wanted(p,3,960))
        p.waiting = False
        self.assertFalse(Player.wanted(p,3,960))
        self.assertIsNone(Player.cached_width(p,1,640))
        p.adaptive = lambda:True
        p.level,p.playing = 1,True
        self.assertEqual(Player.cached_width(p,1,640),960)
        self.assertTrue(Player.wanted(p,2,960))
        self.assertIsNone(Player.cached_width(p,5,640))

    def test_playback_priority_and_budget(self):
        from qt_layer_live import Cache
        from PySide6.QtGui import QImage
        frame = QImage(16,9,QImage.Format_RGB32)
        size = frame.sizeInBytes()
        cache = Cache(size*4)
        focus = (9,960)
        for key in [focus,(10,960),(11,960),(8,960),(9,480),(7,960),(12,960)]:
            cache.add(key,[(frame,0,0,100)],focus,'CPU')
            self.assertLessEqual(cache.used,cache.budget)
        self.assertEqual(set(cache.frames),{(i,960) for i in range(9,13)})
        self.assertEqual(cache.frames[focus][2],'CPU')
        self.assertEqual(cache.horizon(960,True),1)
        cache.observe(.004)
        fast = cache.horizon(640,True)
        for _ in range(20): cache.observe(.040)
        self.assertGreater(cache.horizon(640,True),fast)
        self.assertLessEqual(cache.horizon(640,True),12)
        self.assertEqual(cache.horizon(640,False),2)
        cache.add(focus,[],focus)
        self.assertEqual(cache.used,3*size)

    def test_paint_audit(self):
        import playback_audit as pa
        a = pa.Audit(30,60,960,0)
        for i in range(30):
            a.painted(i+30,2,'CPU',1+i/30)
            a.painted(i+30,2,'CPU',1+i/30+.001)
        good = a.result(1,2)
        self.assertEqual(good['assessment'],'Smooth playback')
        self.assertEqual(good['layers_by_count'],{2:30})
        self.assertEqual(good['first_paint_ms'],1000)
        self.assertEqual(good['p95_gap_ms'],33.3)
        b = pa.Audit(0,60,480,0)
        for i in range(45): b.painted(i,1,'CPU',i/30)
        b.painted(60,1,'CPU',2)
        bad = b.result(0,2)
        self.assertEqual(bad['missed_frames'],15)
        self.assertGreater(bad['longest_gap_ms'],500)
        self.assertIn('Uneven',bad['assessment'])
        empty = pa.Audit(0,30,640,0).result(0,1)
        self.assertIsNone(empty['first_paint_ms'])
        self.assertEqual(empty['missed_frames'],30)
        self.assertIn('No visible',empty['assessment'])
        with self.assertRaises(ValueError): pa.Audit(0,301,960)

    def test_navigation_grid_and_priority(self):
        from types import SimpleNamespace
        from qt_layer_live import frame_ms,shuttle_frame,Cache,Player
        from PySide6.QtGui import QImage
        duration = 36000000
        for frame in range(0,1080000,31):
            ms = frame_ms(frame,duration)
            self.assertEqual(ms*30//1000,frame)
            self.assertLess((ms-1)*30//1000,frame)
        self.assertEqual(frame_ms(1,34),33)
        self.assertEqual(shuttle_frame(100,-2,.25,200),85)
        self.assertEqual(shuttle_frame(100,-4,10,200),0)
        self.assertEqual(shuttle_frame(100,4,10,200),200)
        state = SimpleNamespace(current=10,direction=-1,dragging=True)
        self.assertEqual(Player.requests(state,960),(10,))
        state.dragging = False
        self.assertEqual(Player.requests(state,960),(10,8,9))
        image = QImage(16,9,QImage.Format_RGB32)
        cache = Cache(3*image.sizeInBytes())
        for i in (10,11,9,8,12):
            cache.add((i,960),[(image,0,0,100)],(10,960),direction=-1)
        self.assertEqual(set(cache.frames),{(i,960) for i in (8,9,10)})

    def test_timeline_artwork(self):
        from array import array
        from timeline_preview import tiles,peaks
        # A transient in either channel must survive a block or column boundary.
        block = array('h',[0,0,1,-32768,25,12,-2,0,0,0]).tobytes()
        self.assertEqual(peaks([block[:4],block[4:12],block[12:]],5,3),[32768,25,0])
        with self.assertRaises(ValueError): peaks([block],6,3)
        for video in (False,True):
            pieces = list(tiles(100,70100,1024,video))
            self.assertEqual((pieces[0][0],pieces[-1][1]),(0,1024))
            self.assertTrue(all(a[1]==b[0] for a,b in zip(pieces,pieces[1:])))
            for left,right,times,sampled in pieces:
                self.assertFalse(sampled)
                if video:
                    self.assertLessEqual(len(times),6)
                    self.assertTrue(all(100<=ms<70100 for ms in times))
                else:
                    self.assertLessEqual(times[1]-times[0],15000)
        self.assertTrue(next(tiles(0,1000000,10,False))[-1])

    def test_live_transport(self):
        from types import SimpleNamespace
        import qt_layers,multitrack as mt,cut_playback,test_cut_playback
        bundle,parts = test_cut_playback.example(self.root)
        item = cut_playback.Sequence(bundle,parts).rows[2]['item']
        data = mt.initial([dict(start=0,end=2500,item=item,trim=0)],None)
        data['clips'].append(dict(mt.clip('V3',0,600,item,1200),opacity=50))
        rev = SimpleNamespace(name='Transport',number=1,project='live')
        self.w.gpu.enabled = True
        self.w.gpu.results = {'cpu':{'status':'Passed'}}
        self.w.gpu.stamp = 'checked'
        parent = q.QDialog(self.w)
        parent.w = self.w
        box = qt_layers.Layers(parent,rev,0,data)
        box.resize(1190,860)
        box.open()
        p = box.player
        def wait(condition):
            deadline = time.monotonic()+20
            while not condition() and time.monotonic()<deadline:
                self.app.processEvents()
                time.sleep(.003)
            self.assertTrue(condition(),box.note.text())
        try:
            wait(lambda:p.displayed==(0,960))
            self.assertEqual(len(box.monitor.layers),2)
            from PySide6.QtCore import QPoint,Qt
            from PySide6.QtTest import QTest
            t = box.tracks
            art = t.art
            wait(lambda:len(art.visible)==3 and not art.jobs and art.pending is None)
            self.assertTrue(all(art.current.get(k) for pieces in art.visible.values() for _,_,k,_ in pieces))
            self.assertEqual(t.lane(t.top(3)+1),3)
            t.visual.click()
            self.assertFalse(art.visible)
            self.assertIsNone(art.worker)
            self.assertEqual(t.top(12)-t.top(0),252)
            t.visual.click()
            desk = box.workspace
            y = t.top(4)-1
            QTest.mousePress(t,Qt.LeftButton,pos=QPoint(18,y))
            QTest.mouseRelease(t,Qt.LeftButton,pos=QPoint(18,y+41))
            self.assertEqual(t.row_height('V1'),107)
            self.assertEqual(t.lane(t.top(4)+1),4)
            monitor = box.monitor
            for panel in (desk.inspector,desk.timeline):
                panel.button.click()
                self.app.processEvents()
                self.assertIs(panel.window(),panel.floating)
                panel.floating.close()
                self.app.processEvents()
                self.assertIs(panel.window(),box)
            self.assertIs(box.monitor,monitor)
            self.assertEqual(p.current,0)
            self.assertFalse(box.model.undo)
            desk.save()
            desk.preset('Audio')
            self.assertEqual(t.row_height('A1'),116)
            desk.restore()
            self.assertEqual(t.row_height('V1'),107)
            desk.preset('Balanced')
            self.assertEqual(t.row_height('V1'),66)
            self.assertFalse(t.vertical.value())
            import archive_index,cut_mix,sorter
            path = archive_index.locate(item,sorter)
            source = box.source_panel()
            source.load(path,cut_mix.source(path),dict(length=3000,video=True,audio=True))
            wait(lambda:source.player.displayed==(0,960))
            source.player.jump(15)
            source.mark(True)
            source.player.jump(44)
            source.mark(False)
            self.assertEqual((source.first,source.stop),(15,45))
            self.assertEqual(p.current,0)
            p.jump(30)
            source.apply('insert')
            self.assertEqual(box.duration,3500)
            self.assertEqual(mt.find(box.data,box.selected)['trim'],500)
            box.replay()
            source.apply('overwrite')
            self.assertEqual(box.duration,2500)
            box.replay()
            self.assertEqual(box.data,data)
            browser = box.browser
            box.tabs.setCurrentWidget(browser)
            browser.import_paths([str(path),str(path)])
            self.assertEqual(browser.tree.topLevelItemCount(),1)
            browser.search.setText('missing.zzz')
            self.assertTrue(browser.tree.topLevelItem(0).isHidden())
            grid = browser.grid
            self.assertTrue(grid.isRowHidden(0))
            browser.search.clear()
            self.assertFalse(grid.isRowHidden(0))
            index = grid.model().index(0,0)
            key = index.data(Qt.UserRole)
            wait(lambda:(key,None) in grid.cache)
            self.assertEqual(grid.cache[key,None][1].width(),160)
            state = p.current,source.player.current,source.first,source.stop
            from PySide6.QtCore import QEvent,QPointF
            from PySide6.QtGui import QMouseEvent
            for x in (5,164):
                point = grid.visualRect(index).topLeft()+QPoint(x,24)
                event = QMouseEvent(QEvent.MouseMove,QPointF(point),QPointF(grid.viewport().mapToGlobal(point)),
                                    Qt.NoButton,Qt.NoButton,Qt.NoModifier)
                self.app.sendEvent(grid.viewport(),event)
                wait(lambda:grid.hover in grid.cache)
                self.assertEqual(grid.cache[grid.hover][2],0 if x==5 else grid.cache[grid.hover][0]-1)
            self.assertEqual(state,(p.current,source.player.current,source.first,source.stop))
            self.assertEqual(box.data,data)
            QTest.mouseClick(grid.viewport(),Qt.LeftButton,pos=grid.visualRect(index).topLeft()+QPoint(35,25))
            browser.view.click()
            self.assertIsNone(grid.worker)
            self.assertIsNone(grid.hover)
            self.assertEqual(len(browser.tree.selectedItems()),1)
            browser.view.click()
            browser.stars.activated.emit(5)
            browser.favorite.click()
            browser.read_metadata(browser.project_items)
            details = browser.facts(source.item)
            self.assertTrue(details['favorite'])
            self.assertEqual(details['rating'],5)
            self.assertEqual(details['kind'],'Video')
            self.assertGreater(details['width'],0)
            import clip_logging as logs,clip_catalog as cat
            from qt_clip_logging import LogDialog
            dialog = LogDialog(browser,[source.item])
            dialog.notes.setPlainText('Match the skyline')
            dialog.words.setText('Desert, Ranger, desert')
            dialog.color.setCurrentText('Blue')
            dialog.markers = [logs.marker(44,'Look','Helmet detail'),logs.marker(15,'Entry')]
            dialog.accept()
            browser.reload_logs()
            browser.populate()
            self.assertEqual(browser.facts(source.item)['keywords'],['Desert','Ranger'])
            for query in ('skyline','RANGER','Blue','entry','helmet detail'):
                browser.search.setText(query)
                self.assertFalse(browser.tree.topLevelItem(0).isHidden())
            browser.search.clear()
            browser.nearby(source,False)
            self.assertEqual(source.player.current,15)
            browser.nearby(source,True)
            self.assertEqual(source.player.current,44)
            self.assertEqual((source.first,source.stop),(15,45))
            self.assertEqual(box.data,data)
            browser.catalog.save('Selects',dict(favorite=True,rating=5,kind='Video',usage='Used',
                                                label='Blue',keyword='ranger',marked=True))
            browser.refresh('custom/Selects')
            self.assertEqual(browser.tree.topLevelItemCount(),1)
            browser.tree.topLevelItem(0).setSelected(True)
            browser.favorite.click()
            self.assertEqual(browser.tree.topLevelItemCount(),0)
            browser.refresh()
            self.assertEqual(browser.tree.topLevelItemCount(),1)
            from PySide6.QtCore import QMimeData,QUrl
            from PySide6.QtGui import QDragEnterEvent,QDropEvent
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(path))])
            point = QPoint(t.x(1000),t.top(mt.TRACKS.index('V2'))+6)
            for cls in (QDragEnterEvent,QDropEvent):
                event = cls(point,Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
                self.app.sendEvent(t,event)
                self.assertTrue(event.isAccepted())
            self.assertEqual(box.duration,3500)
            self.assertEqual({c['track'] for c in box.data['clips'] if c['trim']==500},{'V2','A2'})
            box.replay()
            box.model.change('locked',track='A2')
            locked = box.data
            with self.assertRaises(ValueError): browser.place(source.item,'V2',30,'overwrite')
            self.assertIs(box.data,locked)
            box.replay()
            browser.place(source.item,'A2',30,'overwrite')
            self.assertEqual(mt.find(box.data,box.selected)['track'],'A2')
            box.replay()
            self.assertEqual(box.data,data)
            import subclips
            panel = box.selects
            box.tabs.setCurrentWidget(panel)
            with patch('qt_selects.QInputDialog.getText',return_value=('First',True)):
                panel.create()
            a, = panel.store.rows
            second = subclips.take('Second',source.item,source.info,45,60)
            panel.commit([a,second],1)
            panel.move(-1)
            panel.recall()
            self.assertEqual((source.first,source.stop,source.player.current),(45,60,45))
            panel.table.topLevelItem(1).setCheckState(0,Qt.Unchecked)
            panel.reload()
            self.assertFalse(panel.store.rows[1]['checked'])
            with patch('qt_shorts.worker',return_value=None): panel.assemble()
            self.assertEqual(box.data,data)
            panel.assemble()
            self.assertEqual(box.duration,3000)
            self.assertEqual(mt.find(box.data,box.selected)['take_name'],'Second')
            box.replay()
            self.assertEqual(box.data,data)
            box.tabs.setCurrentIndex(0)
            source.close_source()
            self.assertIsNone(source.player.video)
            p.jump(0)
            wait(lambda:p.displayed==(0,960))
            t.zoom(2,600)
            self.assertLessEqual(abs(t.ms(t.x(600))-600),2)
            self.assertEqual(t.span,1250)
            t.zoom(0)
            y = t.top(mt.TRACKS.index('V1'))+9
            QTest.mousePress(t,Qt.LeftButton,pos=QPoint(t.left+2,y))
            QTest.mouseRelease(t,Qt.LeftButton,pos=QPoint(t.x(600)+6,y))
            self.assertEqual([c['start'] for c in box.data['clips'][:2]],[600,600])
            box.replay()
            p.jump(30)
            box.trim_out.click()
            self.assertEqual(box.data['clips'][0]['length'],1034)
            box.replay()
            p.jump(0)
            wait(lambda:p.displayed==(0,960))
            box.tool.setCurrentIndex(box.tool.findData('ripple'))
            box.earlier.click()
            self.assertEqual((box.duration,p.last,box.slider.maximum()),(2467,74,2466))
            box.replay()
            self.assertEqual((box.duration,t.span),(2500,2500))
            box.tool.setCurrentIndex(0)
            wait(lambda:p.displayed==(0,960))
            worker = p.video
            if not q.qt_gpu.manual():
                self.assertEqual(worker.processEnvironment().value('LIBRARY_SORTER_DECODE'),'cpu')
            p.scrub(1700)
            p.scrub(900)
            wait(lambda:p.displayed==(27,480) and box.thumbnail.picture is not None)
            self.assertEqual(box.thumbnail.picture_index,27)
            p.scrub(1234,True)
            wait(lambda:p.displayed==(37,960))
            self.assertTrue(box.thumbnail.isHidden())
            self.assertEqual(box.slider.value(),1234)
            for speed in (1,2,4,4):
                p.shuttle(1)
                self.assertEqual(p.rate,speed)
            p.shuttle(-1)
            self.assertEqual(p.rate,-1)
            wait(lambda:p.current<37)
            p.stop_navigation()
            self.assertFalse(p.shuttle_timer.isActive())
            self.assertIsNone(p.audio)
            p.jump(0)
            wait(lambda:p.displayed==(0,960))
            p.step(1)
            wait(lambda:p.displayed==(1,960))
            self.assertEqual(box.slider.value(),34)
            p.toggle()
            wait(lambda:box.slider.value()>650)
            p.pause()
            self.assertFalse(p.tick.isActive())
            self.assertIs(p.video,worker)
            box.slider.setValue(2000)
            box.slider.setValue(1000)
            wait(lambda:p.displayed==(30,960))
            self.assertEqual(len(box.monitor.layers),1)
            box.change('muted',track='V1')
            wait(lambda:p.displayed==(30,960))
            self.assertFalse(box.monitor.layers)
            box.replay()
            p.quality.setCurrentIndex(3)
            wait(lambda:p.displayed==(30,480))
            self.assertTrue(box.monitor.layers)
            box.slider.setValue(0)
            box.change('add',clips=[mt.clip('V2',0,500,item)])
            with patch('playback_audit.show_report') as report:
                p.benchmark()
                p.pause()
                self.assertIsNone(p.audit)
                report.assert_not_called()
                p.benchmark()
                wait(lambda:report.called)
                result = report.call_args.args[1]
                self.assertEqual(result['target_frames'],75)
                self.assertIn('Shared view' if p.shared.isAttached() else 'Pipe',result['transport'])
                self.assertEqual(result['resolution'],270)
                self.assertGreater(result['painted_frames'],0)
                self.assertIsNone(p.audio)
                self.assertIsNone(p.audit)
            box.slider.setValue(2450)
            p.toggle()
            wait(lambda:not p.playing and not p.waiting)
            self.assertEqual(box.slider.value(),2499)
        finally:
            box.saved = box.data
            box.reject()
        self.assertIsNone(p.video)
        self.assertIsNone(p.audio)

    def test_three_point_edit(self):
        import multitrack as mt
        base = mt.initial([dict(start=0,end=3000,item={'rel':'camera'},trim=300)],
                          {'master':0,'dialogue_ranges':[(0,3000,700)]})
        base['clips'].append(mt.clip('V2',1700,800,{'rel':'overlay'}))
        model = mt.Layers(base)
        info = dict(length=5000,audio=True,video=True)
        def mark(v='V1',a='A1'):
            return mt.marked_clips({'rel':'shot'},info,15,45,30,v,a)
        for action in ('insert','overwrite'):
            added = mark()
            model.change(action,clips=added)
            edited = model.data
            self.assertEqual(edited['duration'],4000 if action=='insert' else 3000)
            self.assertEqual(mt.find(edited,added[0]['id'])['link'],added[1]['id'])
            self.assertEqual((added[0]['head'],added[0]['tail']),(500,3500))
            right = next(c for c in edited['clips'] if c['track']=='A1' and c['start']==2000)
            self.assertEqual(right['origin'],1700 if action=='insert' else 2700)
            self.assertEqual(right['trim'],1300 if action=='insert' else 2300)
            self.assertEqual(mt.find(edited,right['link'])['length'],right['length'])
            overlay = mt.find(edited,base['clips'][2]['id'])
            self.assertEqual(overlay['start'],2700 if action=='insert' else 1700)
            model.replay()
            self.assertEqual(model.data,base)
            model.replay(True)
            self.assertEqual(model.data,edited)
            model.replay()
        with self.assertRaises(ValueError): model.change('overwrite',clips=mark(a=None))
        with self.assertRaises(ValueError): mark(None,None)
        with self.assertRaises(ValueError): mt.marked_clips({},info,15,15,30,'V1',None)
        model.change('locked',track='V2')
        before = model.data
        with self.assertRaises(ValueError): model.change('insert',clips=mark())
        self.assertIs(model.data,before)
        model.change('overwrite',clips=mark())
        model.change('locked',track='A1')
        with self.assertRaises(ValueError): model.change('overwrite',clips=mark())
        self.assertEqual(mt.marked_clips({},info,1,2,1,'V1',None)[0]['start'],33)

    def test_selects_list(self):
        import media_bins,subclips
        store = media_bins.Bins(self.folder,'one')
        first = subclips.Selects(store)
        stale = subclips.Selects(store)
        info = dict(video=True,audio=True,length=3000)
        path = self.root/'missing.mov'
        path.write_bytes(b'fixture')
        item = media_bins.scan_file(path)
        a = subclips.take('Opening',item,info,0,30)
        b = subclips.take('Closing',item,info,60,90)
        first.save([b,dict(a,checked=False)])
        self.assertEqual(subclips.Selects(store).rows,[b,dict(a,checked=False)])
        self.assertFalse(subclips.Selects(media_bins.Bins(self.folder,'two')).rows)
        with self.assertRaises(ValueError): stale.save([a])
        with self.assertRaises(ValueError): first.save([a,a])
        with self.assertRaises(ValueError): subclips.take('Bad',item,info,60,91)
        self.assertEqual(path.read_bytes(),b'fixture')
        path.rename(self.root/'offline.mov')
        with self.assertRaisesRegex(ValueError,'Closing'): subclips.verify([b])

    def test_stringout(self):
        import subclips,multitrack as mt
        item = dict(rel='Take')
        info = dict(video=True,audio=True,length=10000)
        rows = [subclips.take(str(i),item,info,i,i+1) for i in range(90)]
        data = mt.initial([dict(start=0,end=2000,item=item)],None)
        model = mt.Layers(data)
        clips = subclips.assemble(rows,30,'V2','A2')
        model.change('stringout',clips=clips)
        self.assertEqual(model.data['duration'],5000)
        self.assertEqual(len(model.undo),1)
        self.assertEqual([c['start'] for c in clips[::2]],[f*1000//30 for f in range(30,120)])
        self.assertEqual(sum(c['length'] for c in clips[::2]),3000)
        self.assertTrue(all(mt.find(model.data,c['link'])['link']==c['id'] for c in clips))
        self.assertCountEqual([(c['start'],c['trim']) for c in model.data['clips']
                          if c['track']=='V1'],[(0,0),(4000,1000)])
        model.replay()
        self.assertEqual(model.data,data)
        model.replay(True)
        self.assertEqual(model.data['duration'],5000)
        model.replay()
        model.change('locked',track='A2')
        before = model.data
        with self.assertRaises(ValueError): model.change('stringout',clips=clips)
        self.assertIs(before,model.data)
        with self.assertRaises(ValueError): subclips.assemble([],0,'V1','A1')
        silent = subclips.take('Silent',item,dict(info,audio=False),0,60)
        sound = subclips.take('Sound',item,dict(info,video=False),0,60)
        mixed = subclips.assemble([silent,sound],60,'V1','A1')
        self.assertEqual([c['track'] for c in mixed],['V1','A1'])
        with self.assertRaises(ValueError): subclips.assemble([silent,sound],60,'V1',None)
        model.change('stringout',clips=mixed)
        self.assertEqual(model.data['duration'],6000)

    def test_clip_logs(self):
        import clip_catalog as cat,clip_logging as logs,media_bins
        path = self.root/'Take.mov'
        path.write_bytes(b'original')
        ref = cat.key(media_bins.scan_file(path))
        store = media_bins.Bins(self.folder,'project')
        db = logs.Logs(store)
        a,b = logs.marker(17,'Look'),logs.marker(0,'First frame')
        db.save({ref:dict(notes='A',markers=[a,b],color='Green',keywords=['Dust','dust'])},{})
        state = logs.Logs(store).read()
        row = state[ref]
        self.assertEqual(row['markers'],[b,a])
        self.assertEqual(row['keywords'],['Dust'])
        self.assertTrue(cat.matches(dict(marked=True,keyword='DUST',label='Green'),row,True))
        self.assertFalse(cat.matches(dict(keyword='Dus'),row,True))
        self.assertFalse(cat.matches(dict(marked=True),{},False))
        self.assertFalse(logs.Logs(media_bins.Bins(self.folder,'other')).read())
        with self.assertRaises(ValueError): db.save({'new':{},ref:{}},{})
        self.assertEqual(db.read(),state)
        with self.assertRaises(ValueError): logs.marker(-1,'Invalid')
        with self.assertRaises(ValueError): logs.normalize(dict(markers=[a,a]))
        with self.assertRaises(ValueError): logs.normalize(dict(color='Unknown'))
        db.save({ref:dict(row,markers=[logs.marker(20,'Later',uid=a['id'])])},state)
        self.assertEqual(db.read()[ref]['markers'][0]['id'],a['id'])
        self.assertEqual(len(db.read()[ref]['markers']),1)
        self.assertEqual(path.read_bytes(),b'original')
        path.write_bytes(b'replacement')
        self.assertNotIn(cat.key(media_bins.scan_file(path)),db.read())

    def test_clip_catalog(self):
        import clip_catalog as cat,media_bins
        path = self.root/'test.mov'
        path.write_bytes(b'clip')
        item = media_bins.scan_file(path)
        db = cat.Catalog(media_bins.Bins(self.folder,'one'))
        db.write([item],rating=4)
        db.write([item],favorite=True)
        k = cat.key(item)
        db.write([item],facts={k:dict(camera='Camera B',width=3840,height=2160,
                                     fps=29.97003,ms=23000,kind='Video',codec='hevc')})
        rule = dict(camera='camera b',width=3840,height=2160,fps=29.97,minimum=23,maximum=23,
                    kind='Video',rating=4,favorite=True,usage='Unused',codec='HEVC')
        db.save('Selects',rule)
        rows,rules = cat.Catalog(media_bins.Bins(self.folder,'one')).read()
        self.assertTrue(cat.matches(rules['Selects'],rows[k],False))
        self.assertFalse(cat.matches(rule,rows[k],True))
        self.assertFalse(cat.matches(rule,{},False))
        self.assertFalse(cat.matches(dict(maximum=30),{},False))
        self.assertFalse(cat.matches(dict(fps=30),rows[k],False))
        self.assertEqual(cat.Catalog(media_bins.Bins(self.folder,'two')).read(),({},{}))
        with self.assertRaises(ValueError): db.write([item],rating=6)
        with self.assertRaises(ValueError): db.save('selects',rule)
        db.save('Edited',rule,'Selects')
        self.assertEqual(list(db.read()[1]),['Edited'])
        db.delete('Edited')
        self.assertEqual(db.read(),(rows,{}))
        path.write_bytes(b'replacement')
        self.assertNotIn(cat.key(media_bins.scan_file(path)),rows)

    def test_project_bins(self):
        import media_bins as b
        folder = self.root/'Camera A'
        folder.mkdir()
        path = folder/'Take.MOV'
        path.write_bytes(b'original')
        (folder/'note.txt').write_text('ignored')
        item, = b.scan([self.root,path])['items']
        store = b.Bins(self.folder,'shoot')
        n = store.edit(name='Selects',add=[item,item])
        store = b.Bins(self.folder,'shoot')
        self.assertEqual(store.read()[n],('Selects',[item]))
        other = b.Bins(self.folder,'another')
        self.assertFalse(other.read())
        with self.assertRaises(ValueError): other.edit(n,delete=True)
        self.assertEqual(b.resolve(item)[0],path)
        store.edit(n,name='Keep')
        self.assertEqual(store.read()[n][0],'Keep')
        path.write_bytes(b'new recording')
        with self.assertRaises(ValueError): b.resolve(item)
        with self.assertRaises(ValueError): store.edit(n,add=[b.scan_file(path)])
        store.edit(n,remove=[item])
        self.assertEqual(store.read()[n][1],[])
        store.edit(n,delete=True)
        self.assertFalse(store.read())
        self.assertEqual(path.read_bytes(),b'new recording')

    def test_edit_modes(self):
        import multitrack as mt
        base = mt.initial([dict(start=0,end=3000,item={'rel':'test'},trim=100)],
                          {'master':0,'dialogue_ranges':[(0,3000,500)]})
        model = mt.Layers(base)
        first = base['clips'][0]['id']
        model.change('split',first,at=1000)
        mid = model.data['clips'][2]['id']
        model.change('split',mid,at=2000)
        original = model.data
        for action,edge,delta,duration,starts,lengths,offsets in [
            ('roll','tail',200,3000,[0,1000,2200],[1000,1200,800],[0,1000,2200]),
            ('roll','head',-200,3000,[0,800,2000],[800,1200,1000],[0,800,2000]),
            ('slip','tail',-200,3000,[0,1000,2000],[1000]*3,[0,800,2000]),
            ('slide','head',200,3000,[0,1200,2200],[1200,1000,800],[0,1000,2200]),
            ('ripple','tail',-200,2800,[0,1000,1800],[1000,800,1000],[0,1000,2000]),
            ('ripple','head',-200,3200,[0,1000,2200],[1000,1200,1000],[0,800,2000]),
            ('ripple_delete','tail',0,2000,[0,1000],[1000,1000],[0,2000])]:
            with self.subTest(action=action,edge=edge):
                model.change(action,mid,edge=edge,delta=delta)
                self.assertEqual(model.data['duration'],duration)
                clips = model.data['clips']
                for lane in (clips[::2],clips[1::2]):
                    self.assertEqual([c['start'] for c in lane],starts)
                    self.assertEqual([c['length'] for c in lane],lengths)
                    self.assertEqual([c['trim']-100 for c in lane],offsets)
                self.assertEqual([c['origin']-500 for c in clips[1::2]],offsets)
                model.replay()
                self.assertEqual(model.data,original)
                model.replay(True)
                self.assertEqual(model.data['duration'],duration)
                model.replay()

        for action,delta in [('roll',990),('slide',1000),('slip',1001)]:
            with self.assertRaises(ValueError): model.change(action,mid,delta=delta)
            self.assertIs(model.data,original)
        model.change('locked',track='A1')
        for action in ('roll','ripple','slip','slide','ripple_delete'):
            with self.assertRaises(ValueError): model.change(action,mid,delta=100)
        model.replay()
        model.change('add',clips=[mt.clip('V2',2200,500,{'rel':'overlay'})])
        model.change('locked',track='V2')
        with self.assertRaises(ValueError): model.change('ripple_delete',mid)
        model.replay()
        model.change('ripple_delete',mid)
        self.assertEqual(model.data['clips'][-1]['start'],1200)
        model.replay()
        model.change('add',clips=[mt.clip('V3',1500,600,{'rel':'cross'})])
        with self.assertRaises(ValueError): model.change('ripple',mid,delta=-100)
        with self.assertRaises(ValueError): model.change('slide',first,delta=100)

    def test_trim_handles(self):
        import multitrack as mt
        base = mt.initial([dict(start=0,end=1000,item={'rel':'a'},trim=20)],
                          {'master':0,'dialogue_ranges':[(0,1000,3000)]})
        model = mt.Layers(base)
        v,a = [c['id'] for c in base['clips']]
        model.change('trim',v,edge='head',at=200)
        model.change('trim',a,edge='tail',at=800)
        video,audio = model.data['clips']
        self.assertEqual((audio['origin'],video['trim'],audio['trim']),(3200,220,220))
        self.assertEqual([c['length'] for c in model.data['clips']],[600,600])
        model.replay()
        self.assertEqual(model.data['clips'][0]['length'],800)
        model.replay(True)
        model.change('locked',track='A1')
        before = model.data
        with self.assertRaises(ValueError): model.change('trim',v,edge='tail',at=950)
        self.assertIs(model.data,before)
        model.replay()
        model.change('move',v,track='V1',start=250)
        for edge,at in [('tail',1051),('head',49),('tail',280)]:
            with self.assertRaises(ValueError): model.change('trim',v,edge=edge,at=at)
        model.replay()
        model.change('split',v,at=500)
        left,right = model.data['clips'][::2]
        self.assertEqual((left['tail'],right['head']),(500,500))
        self.assertEqual((left['head'],right['tail']),(200,200))
        model.replay()
        model.change('add',clips=[mt.clip('V1',0,150,{'rel':'b'})])
        with self.assertRaises(ValueError): model.change('trim',a,edge='head',at=100)
        model.replay()
        model.change('trim',v,edge='head',at=0)
        model.change('trim',a,edge='tail',at=1000)
        self.assertEqual(model.data,base)

    def test_layer_model(self):
        import multitrack as mt
        from types import SimpleNamespace
        rows = [dict(start=0,end=1000,item={'rel':'x.mov'},trim=200)]
        base = mt.initial(rows,{'master':0,'dialogue_ranges':[(0,1000,3200)]})
        model = mt.Layers(base)
        v,a = base['clips']
        model.change('locked',track='A1')
        before = model.data
        with self.assertRaises(ValueError): model.change('remove',v['id'])
        self.assertIs(model.data,before)
        model.replay()
        model.change('split',v['id'],at=350)
        right = model.data['clips'][-1]
        self.assertEqual((right['trim'],right['origin']),(550,3550))
        model.change('link',v['id'])
        model.change('move',a['id'],track='A8',start=100)
        with self.assertRaises(ValueError): model.change('link',v['id'],other=a['id'])
        model.change('move',a['id'],track='A8',start=0)
        model.change('link',v['id'],other=a['id'])
        with self.assertRaises(ValueError): model.change('move',v['id'],track='V1',start=50)
        model.change('move',v['id'],track='V4',start=0)
        model.change('solo',track='A8')
        self.assertFalse(mt.enabled(model.data,'A1'))
        self.assertTrue(mt.enabled(model.data,'V1'))
        model.change('muted',track='A8')
        self.assertFalse(mt.enabled(model.data,'A8'))
        rev = SimpleNamespace(project='test',number=1)
        store = mt.Store(self.folder,rev,1)
        store.save(model.data,0,0)
        self.assertEqual(store.read(1),model.data)
        with self.assertRaises(ValueError): store.save(model.data,0,0)
        self.assertEqual(mt.Store(self.folder,rev,2).latest(),0)

    def test_layer_editor(self):
        import qt_layers,qt_nonlinear,cut_projects as cuts,test_cut_projects,transcript_library
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        state = f.state
        for part in transcript_library.assembly(state):
            if part.reason=='Review': state.edits[part.start] = None
        rev = cuts.save(self.folder,'Layer test',state)
        parent = qt_nonlinear.Editor(self.w,self.w,state,rev)
        parent.open()
        parent.save()
        box = qt_layers.show(parent,rev)
        box.selected = box.data['clips'][0]['id']
        box.sync()
        box.opacity.setValue(49)
        self.button('Apply',box).click()
        self.assertEqual(box.data['clips'][0]['opacity'],49)
        self.button('Save layers',box).click()
        self.assertEqual(box.store.read(1),box.data)
        box.reject()
        parent.reject()

    def test_layer_delivery(self):
        import layer_render as render,multitrack as mt,cut_playback,test_cut_playback,av
        from contextlib import ExitStack
        bundle,parts = test_cut_playback.example(self.root)
        item = cut_playback.Sequence(bundle,parts).rows[2]['item']
        d = mt.initial([dict(start=0,end=400,item=item,trim=0)],None)
        d['clips'].append(dict(mt.clip('V4',0,400,item,1200),opacity=50))
        d['clips'].append(mt.clip('A8',0,400,item,1200))
        d['solo'] = ['A8']
        with ExitStack() as stack:
            color = render.Picture(d,stack).frame(0,(320,180)).getpixel((160,90))
        self.assertGreater(color[2]-color[0],100)
        self.assertGreater(color[0],45)
        pcm = b''.join(render.audio(d,0,400,lambda:None))
        self.assertEqual(len(pcm),400*192)
        self.assertTrue(any(pcm))
        dest = self.root/'layers.mp4'
        render.encode(dest,d,0,400,(320,180),lambda n:None)
        with av.open(str(dest)) as video:
            frames = list(video.decode(video=0))
            self.assertEqual(len(frames),12)
            pixel = frames[0].to_image().getpixel((160,90))
            self.assertLess(max(abs(a-b) for a,b in zip(color,pixel)),10)
        with av.open(str(dest)) as audio:
            self.assertTrue(any(any(bytes(f.planes[0])) for f in audio.decode(audio=0)))
        d['muted'] = ['A8','V4']
        self.assertFalse(any(b''.join(render.audio(d,0,400,lambda:None))))
        with ExitStack() as stack:
            self.assertLess(render.Picture(d,stack).frame(0,(320,180)).getpixel((160,90))[0],10)
        with self.assertRaises(FileExistsError): render.encode(dest,d,0,400,(320,180),lambda n:None)

    def test_nonlinear_linked_ripple(self):
        import nonlinear,rough_cut
        from dataclasses import dataclass
        @dataclass
        class Clip:
            start:int
            end:int
        shots = [rough_cut.Part(start,start+1000,Clip(800,5000),'Manual') for start in (1000,2000,3000)]
        m = nonlinear.Sequence(shots,'30')
        m.split(400)
        self.assertEqual(m.edges,(0,400,1000,2000,3000))
        self.assertEqual(m.snap(995,8),1000)
        self.assertEqual(m.move(0,1500),1100)
        self.assertEqual(m.edges,(0,600,1100,1500,2000,3000))
        parts,mix = m.build({'offset':150})
        self.assertEqual(mix['dialogue_ranges'],[(0,600,400),(600,1100,1000),(1100,1500,0),
                                                 (1500,2000,1500),(2000,3000,2000)])
        self.assertEqual([p.start-p.clip.start for p in parts],[600,1200,200,1700,2200])
        self.assertEqual(shots[0].clip.start,800)
        m.trim(0,500,850)
        m.splice(2)
        self.assertEqual(m.edges[-1],2350)
        m.replay()
        self.assertEqual(m.edges[-1],2750)
        m.replay(True)
        self.assertEqual(m.edges[-1],2350)
        before = m.items
        for fn in (lambda:m.move(0,355),lambda:m.split(1),lambda:m.trim(0,-1,10),lambda:m.set(())):
            with self.assertRaises(ValueError): fn()
            self.assertEqual(m.items,before)

    def test_nonlinear_versions(self):
        from types import SimpleNamespace as Item
        import nonlinear
        m = nonlinear.Sequence([Item(start=0,end=2000)],'24')
        history = nonlinear.History(self.folder,Item(project='x',number=1))
        m.split(500)
        one = m.items
        history.save(m,0,0)
        m.move(1,0)
        with self.assertRaises(ValueError): history.save(m,0,0)
        history.save(m,1,1)
        self.assertEqual(history.read(m,1),one)
        self.assertEqual(history.read(m,0),m.base)
        self.assertFalse(nonlinear.History(self.folder,Item(project='x',number=2)).list())

    def test_sequence_editor(self):
        import qt_nonlinear,cut_projects as cuts,test_cut_projects
        from PySide6.QtCore import Qt,QPointF
        from unittest.mock import Mock
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        rev = cuts.save(self.folder,'Original',fixture.state)
        p = qt_nonlinear.Editor(self.w,self.w,fixture.state,rev)
        p.open()
        self.app.processEvents()
        p.seek(500)
        self.button('Split',p).click()
        self.assertEqual(p.seq.starts[1],500,self.errors)
        p.jump(-1)
        self.assertEqual(p.pos,0)
        t = p.timeline
        def point(x):
            e = Mock()
            e.button.return_value = Qt.LeftButton
            e.position.return_value = QPointF(x,50)
            return e
        t.mousePressEvent(point(t.margin+1))
        t.mouseReleaseEvent(point(t.width()-1))
        self.assertEqual(p.model.items[-1],(0,0,500))
        p.remove()
        self.assertEqual(p.seq.duration,p.model.edges[-1])
        p.replay()
        p.save()
        expected = p.model.items
        p.reject()
        second = qt_nonlinear.Editor(self.w,self.w,fixture.state,rev)
        self.assertEqual(second.model.items,expected)
        self.assertEqual(cuts.history(self.folder),[rev])
        second.reject()

    def test_timeline_audio_worker(self):
        import qt_media,cut_playback,test_cut_playback,json
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        bundle,parts = test_cut_playback.example(self.root)
        rows = cut_playback.Sequence(bundle,parts).rows
        raw = subprocess.check_output([str(qt_media.PYTHON),'-I','-B',str(qt_media.ROOT/'cut_playback.py')],
              input=(json.dumps(dict(rows=rows,waveform=True))+'\n').encode(),timeout=30)
        data = json.loads(raw)
        self.assertEqual(data['missing'],1)
        peaks = data['peaks']
        self.assertEqual(len(peaks),1600)
        self.assertFalse(any(peaks[:800]))
        self.assertTrue(any(peaks[800:1280]))
        self.assertFalse(any(peaks[1280:]))

    def test_timeline_peaks_and_coverage(self):
        import cut_playback,qt_visual_timeline
        from array import array
        from types import SimpleNamespace as Item
        data = array('h',[0,-32768,100,50]*4800).tobytes()
        peaks,width = cut_playback.envelope([data[:124],data[124:]],200)
        self.assertEqual(width,6)
        self.assertEqual(peaks,[32768]*1600)
        with self.assertRaises(ValueError): cut_playback.envelope([data[:-4]],200)
        clip = Item(track=1)
        windows = [Item(start=i,clips=[clip]) for i in range(3)]
        self.assertEqual(qt_visual_timeline.angles(windows,2,0,1),dict.fromkeys(range(3),clip))
        for options in ([],[clip,clip]):
            windows[1].clips = options
            with self.assertRaises(ValueError): qt_visual_timeline.angles(windows,0,2,1)

    def test_visual_camera_decisions(self):
        import qt_rough_cut,cut_projects as cuts,test_cut_projects
        from PySide6.QtCore import Qt,QPointF
        from unittest.mock import Mock
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        state = f.state
        rev = cuts.save(self.w.directory,'Visual cut',state)
        editor = qt_rough_cut.show(self.w,self.w,state.bundle,state.data,state.cache,state,rev)
        with patch('qt_audio_review.install',return_value=True):
            player = editor.preview_cut()
        self.app.processEvents()
        t = player.timeline
        player.seek(0)
        first = t.parts[0].clip
        track = 1-first.track
        t.wave = dict(peaks=[0],width=1)
        def point(row):
            e = Mock()
            e.button.return_value = Qt.LeftButton
            e.position.return_value = QPointF(t.margin+1,32+t.lane*row)
            return e
        t.mousePressEvent(point(first.track))
        t.mouseReleaseEvent(point(track))
        self.assertEqual(t.parts[0].clip.track,track,self.errors)
        self.assertIsNone(t.wave)
        self.assertIs(player.seq,player.audio_seq)
        self.button('Undo',player).click()
        self.assertEqual(t.parts[0].clip,first)
        self.button('Redo',player).click()
        self.button('Save',player).click()
        latest = cuts.history(self.w.directory)[0]
        self.assertEqual(latest.parent,1,self.errors)
        self.assertEqual(cuts.load(self.w.directory,latest).edits[t.windows[0].start].track,track)
        self.assertEqual(cuts.load(self.w.directory,rev).edits,state.edits)
        player.reject()
        editor.reject()

    def test_cinematic_studio(self):
        from PySide6.QtWidgets import QTableWidget,QLineEdit
        import qt_cut_projects,qt_rough_cut,cut_projects as cuts,transcript_library as lib,test_cut_projects
        from dataclasses import replace
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        root = self.w.directory
        box = qt_cut_projects.show(self.w)
        self.assertFalse(self.button('Open revision',box).isEnabled())
        box.reject()
        first = cuts.save(root,'Workshop',f.state)
        parts = lib.assembly(f.state)
        source = lib.key(lib.Sequence(f.state.bundle,parts).rows,None)
        cues = [[0,1600,'Why silicone?'],[1650,3700,'Because it bends.'],[4000,7600,'The finished helmet.']]
        lib.save(root,first,source,'en',0,cues,['Host']*3,None)
        cuts.save(root,'Workshop',replace(f.state,edits={0:None}),first)
        box = qt_cut_projects.show(self.w)
        self.app.processEvents()
        history = box.findChildren(QTableWidget)[1]
        create = self.button('Create shorts…',box)
        self.assertFalse(create.isEnabled())
        history.selectRow(1)
        self.assertTrue(create.isEnabled())
        from PySide6.QtWidgets import QListWidget
        cues = box.findChild(QListWidget,'studioDialogue')
        self.assertEqual(cues.count(),3)
        with patch.object(qt_rough_cut,'show') as show:
            cues.itemActivated.emit(cues.item(1))
            player = show.return_value.preview_cut.return_value
            player.seek.assert_called_once_with(1650)
        strip = box.findChild(qt_rough_cut.Strip)
        strip.pick(0)
        self.button('Open revision',box).click()
        self.app.processEvents()
        editor = self.app.activeModalWidget()
        self.assertEqual(editor.findChild(qt_rough_cut.Strip).active,0)
        editor.reject()
        self.assertEqual(history.currentRow(),1)
        self.assertEqual(cuts.load(root,first).selected,2)
        create.click()
        self.app.processEvents()
        shorts = self.app.activeModalWidget()
        self.assertTrue(self.button('Preview short',shorts).isEnabled(),self.errors)
        shorts.reject()
        self.app.processEvents()
        self.app.activeModalWidget().reject()
        box.findChild(QLineEdit).setText('missing')
        self.assertFalse(create.isEnabled())
        self.assertFalse(self.button('Open revision',box).isEnabled())
        box.reject()

    @classmethod
    def setUpClass(cls):
        cls.app = q.QApplication.instance() or q.QApplication([])
        cls.app.setStyleSheet(q.STYLE)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root/'Reports'
        self.folder.mkdir()
        for ctx in (patch.object(q.fs,'logdir',return_value=self.folder),
                    patch.object(q.fs,'defaults',return_value=[]),
                    patch.dict(os.environ,LOCALAPPDATA=str(self.root))):
            ctx.start()
            self.addCleanup(ctx.stop)
        if os.name!="nt":
            rename = patch.object(q.fs,"rename_new",side_effect=os.rename)
            rename.start()
            self.addCleanup(rename.stop)
        self.w = q.Studio()
        self.addCleanup(self.w.close)
        self.errors = []
        self.w.warn = self.errors.append
        self.w.show()

    def wait(self):
        deadline = time.monotonic()+30
        while self.w.worker:
            self.app.processEvents()
            time.sleep(.01)
            self.assertLess(time.monotonic(),deadline)
        self.assertFalse(self.errors)

    def test_background_navigation_close_and_manual_restart(self):
        import threading
        entered = threading.Event()
        def hold(directory,progress,cancel,*args,**kwargs):
            entered.set()
            cancel.stop.wait(5)
            raise q.Cancelled()
        with patch.object(q.volumes,'online',return_value={'test':self.root}), \
                patch.object(q.index,'scan',side_effect=hold),patch.object(self.w,'confirm',return_value=True):
            self.w.page(2)
            self.button('Scan all drives').click()
            self.assertTrue(entered.wait(3))
            self.w.tabs[3].click()
            self.assertEqual(self.w.current_page,3)
            self.assertFalse(self.button('Plan quarantine').isEnabled())
            self.w.tabs[5].click()
            self.assertFalse(self.w.content.isEnabled())
            self.w.toggle_pause()
            self.w.close()
            self.wait()
            self.assertFalse(self.w.isVisible())
        with patch.object(q.volumes,'online',return_value={'test':self.root}), \
                patch.object(q.volumes,'identify',return_value='test'):
            self.w=q.Studio()
            self.addCleanup(self.w.close)
            self.w.warn=self.errors.append
            self.w.show()
            self.assertIsNone(self.w.worker)
            self.button('Resume scan').click()
            self.w.page(3)
            self.wait()
            self.assertEqual(self.w.current_page,3)
            self.assertTrue(self.button('Compare indexed').isEnabled())
            self.assertIsNone(q.scan_jobs.read(self.folder))

    def test_scheduling_dialog_and_dispatch(self):
        from datetime import datetime
        def enable(dialog):
            dialog.findChildren(q.QCheckBox)[0].setChecked(True)
            return q.QDialog.Accepted
        with patch.object(q.QDialog,'exec',enable):
            self.w.schedule_dialog()
        self.assertTrue(q.schedule.load(self.folder).enabled)
        plan = q.schedule.Plan(day=7).advance(datetime(2020,1,1))
        q.schedule.save(self.folder,plan)
        with patch.object(q.schedule,'execute',return_value=[]) as execute, patch.object(q.volumes,'online',return_value={'a':self.root}):
            self.w.page(7)
            self.w.check_schedule()
            execute.assert_not_called()
            self.w.page(0)
            self.w.check_schedule()
            self.w.check_schedule()
            self.wait()
            self.w.check_schedule()
            execute.assert_called_once()
            self.assertIn('Finished',q.schedule.load(self.folder).last)

    def test_hidden_schedule_notification_and_restore(self):
        from datetime import datetime
        with patch.object(q.qt_tray.Tray,'available',return_value=True), \
                patch.object(q.qt_tray.QSystemTrayIcon,'supportsMessages',return_value=True):
            self.w.launch(True)
            tray=self.w.tray
            self.assertFalse(self.w.isVisible())
            self.assertTrue(tray.hidden)
            plan=q.schedule.Plan(day=7).advance(datetime(2020,1,1))
            q.schedule.save(self.folder,plan)
            with patch.object(q.schedule,'execute',return_value=[]) as execute, \
                    patch.object(q.volumes,'online',return_value={'a':self.root}), \
                    patch.object(tray.icon,'showMessage') as message:
                self.w.check_schedule()
                self.wait()
                execute.assert_called_once()
                message.assert_called_once_with('Library Sorter','Scheduled scan · Finished')
                tray.messages.setChecked(False)
                tray.notify('Scan','Cancelled')
                message.assert_called_once()
            self.assertFalse(self.w.isVisible())
            tray.request.parent.mkdir(parents=True,exist_ok=True)
            tray.request.touch()
            tray.poll()
            self.assertTrue(self.w.isVisible())
            self.assertFalse(tray.request.exists())
            tray.close_option.setChecked(True)
            self.w.close()
            self.assertTrue(tray.hidden)
            self.assertTrue(self.w.scheduler.isActive())
            tray.quit()
            self.assertFalse(self.w.scheduler.isActive())
            self.assertFalse(tray.icon.isVisible())

    def test_unavailable_tray_never_hides_window(self):
        with patch.object(q.qt_tray.Tray,'available',return_value=False):
            self.w.launch(True)
            self.assertTrue(self.w.isVisible())
            self.assertFalse(self.w.tray.hide())
            self.w.tray.close_option.setChecked(True)
            self.w.close()
            self.assertFalse(self.w.scheduler.isActive())

    def test_dashboard_charts(self):
        import qt_operations as ops
        box,layout = self.w.dialog('Operations')
        view = ops.Dashboard(self.w,box,layout)
        now = time.monotonic()
        view.monitor.samples = ((now-1,{'CPU':20}),(now,{'CPU':0,'Read':2**20}))
        view.tick()
        self.assertEqual(view.cards['CPU'][0].text(),'0%')
        self.assertEqual(view.cards['GPU'][0].text(),'—')
        self.assertEqual(view.cards['Read'][0].text(),'1.0 MiB/s')
        self.assertFalse(box.grab().isNull())
        view.close()
        box.reject()

    def test_operations_queue(self):
        import workload_queue as jobs
        def choose():
            dlg = q.QApplication.activeModalWidget()
            buttons = {b.text():b for b in dlg.findChildren(q.QPushButton)}
            buttons['+ Inventory'].click()
            buttons['Run queue'].click()
            dlg.reject()
        with patch.object(jobs,'execute',return_value='ok'):
            q.QTimer.singleShot(0,choose)
            self.w.operations()
            self.wait()
        self.assertEqual(jobs.rows(self.folder)[0]['state'],'Done')

    def test_waiting_job_controls(self):
        self.w.idle_only = True
        ran = []
        with patch('workload_schedule.idle_enough',return_value=False):
            self.w.job('Check',lambda p,c:ran.append(1),lambda _:None,True,verification=True)
            self.assertTrue(self.w.run_now.isVisible())
            self.w.run_now.click()
            self.wait()
            self.assertEqual(ran,[1])
            self.w.job('Scan',lambda p,c:ran.append(2),lambda _:None,True,background=True)
            self.w.request_stop()
            self.wait()
            self.assertEqual(ran,[1])
            self.w.job('Unmanaged',lambda p,c:ran.append(3),lambda _:None)
            self.assertIsNone(self.w.worker.stop.gate)
            self.wait()
            self.assertEqual(ran,[1,3])

    def test_gpu_rank_and_fallback(self):
        import gpu_benchmark as b
        passed = {k:dict(status='Passed') for k in q.qt_gpu.NAMES}
        keys = b.candidates(passed)
        self.assertEqual(keys,['cpu:software','cpu:gl','cuda:gl','d3d11va:gl','mapped:gl','texture:gl'])
        passed['gl']['status'] = 'Failed'
        self.assertNotIn('texture:gl',b.candidates(passed))
        passed['cpu']['status'] = 'Failed'
        self.assertEqual(b.candidates(passed),[])
        key = 'texture:gl'
        trial = dict(automatic_profile=b.profile(key),decoders=['CUDA'],compositors=['OpenGL'],
                     transport=['CUDA → GL texture'],painted_frames=60,target_frames=60,start_frame=0,
                     resolution=540,missed_frames=0,layers_by_count={'2':60},fps=30,seconds=2,
                     p95_gap_ms=35,longest_gap_ms=42,first_paint_ms=70)
        gpu = b.summarize(key,[trial]*3)
        for bad in (dict(decoders=['CPU']),dict(compositors=['CPU']),dict(transport=['Shared view']),
                    dict(layers_by_count={'1':60}),dict(fps=float('nan')),dict(missed_frames=3)):
            with self.assertRaises(ValueError): b.summarize(key,[trial,trial,dict(trial,**bad)])
        with self.assertRaises(ValueError): b.summarize(key,[trial])
        results = {'cpu:software':dict(gpu),'cpu:gl':dict(status='Failed'),key:gpu}
        self.assertEqual(b.rank(results)[0],'cpu:software')
        results['cpu:software']['worst_gap_ms'] = 140
        self.assertEqual(b.rank(results)[0],key)
        gpu['missed_frames'] = 3
        self.assertEqual(b.rank(results)[0],'cpu:software')

    def test_gpu_no_partial_selection(self):
        d = self.w.gpu
        with patch.object(q.qt_gpu,'manual',return_value=False):
            d.enabled = True
            d.results = dict(cpu=dict(status='Passed'),cuda=dict(status='Passed'))
            d.measurements = {'cuda:gl':dict(status='Measured')}
            self.assertEqual(d.profile()['mode'],'cpu')
            self.assertIsNone(d.report()['selected_profile'])
            d.measurements = {'cuda:gl':dict(status='Failed')}
            d.stamp = 'done'
            self.assertTrue(d.profile()['software'])
            with self.assertRaises(ValueError): d.configure(True)
            d.enabled = False

    def test_gpu_priority_and_messages(self):
        from qt_gpu import choose,parse
        results = {key:dict(status='Passed') for key in q.qt_gpu.NAMES}
        for mode in ('texture','mapped','cuda','d3d11va','cpu'):
            self.assertEqual(choose(results),mode)
            results[mode]['status'] = 'Failed'
        self.assertIsNone(choose(results))
        results['texture']['status'] = results['cpu']['status'] = 'Passed'
        results['gl']['status'] = 'Failed'
        self.assertEqual(choose(results),'cpu')
        report = b'{"probe":"gl","passed":true,"detail":"ok"}'
        self.assertEqual(parse('gl',0,report)['status'],'Passed')
        for name,rc,data in [('gl',1,report),('cuda',0,report),('gl',0,b''),('gl',0,b'invalid')]:
            self.assertEqual(parse(name,rc,data)['status'],'Failed')

    def test_gpu_preferences_and_override(self):
        d = self.w.gpu
        with patch.object(q.qt_gpu,'manual',return_value=False):
            d.stamp = 'checked'
            d.results = dict(cpu=dict(status='Passed'),mapped=dict(status='Passed'))
            d.measurements = {'mapped:software':dict(status='Measured',missed_frames=0,worst_gap_ms=40,
                                                     p95_gap_ms=35,first_paint_ms=300)}
            d.configure(True)
            self.assertEqual(d.profile(),dict(mode='mapped',decode='cuda',software=True))
            again = q.qt_gpu.Diagnostics(self.w)
            self.assertTrue(again.enabled)
            self.assertEqual(again.profile()['mode'],'cpu')
            self.assertIsNone(again.report()['recommendation'])
            d.configure(False)
            self.assertFalse(d.marker.exists())
            self.assertEqual(d.profile(),{})
        with patch.dict(os.environ,LIBRARY_SORTER_DECODE='cpu'):
            self.assertEqual(again.profile(),{})
            self.assertIn('Manual',again.active())

    def test_gpu_isolated_reference(self):
        d = self.w.gpu
        with patch.object(q.qt_gpu,'NAMES',{'cpu':'CPU reference'}):
            d.start()
            deadline = time.monotonic()+80
            while d.process and time.monotonic()<deadline:
                self.app.processEvents()
                time.sleep(.01)
            self.assertEqual(d.report()['recommendation'],'cpu',d.report())
            self.assertEqual(len(d.measurements['cpu:software']['trials']),3)
            self.assertIsNone(d.temp)
            d.start()
            d.timeout()
            self.assertIn('Timed out',d.results['cpu']['detail'])
            d.start()
            d.stop()
            self.assertFalse(d.process)
            self.assertFalse(d.results)
            self.assertIsNone(d.stamp)

    def test_gpu_diagnostics_dialog(self):
        def check():
            dialog = q.QApplication.activeModalWidget()
            self.gpu_buttons = [b.text() for b in dialog.findChildren(q.QPushButton)]
            dialog.reject()
        q.QTimer.singleShot(0,check)
        q.qt_gpu.show(self.w)
        self.assertIn('Use automatic',self.gpu_buttons)
        self.assertIn('Save report…',self.gpu_buttons)

    def test_scan_performance_dialog(self):
        def choose():
            dlg = q.QApplication.activeModalWidget()
            dlg.findChild(q.QComboBox).setCurrentText('Editing')
            dlg.findChild(q.QPushButton).click()
        q.QTimer.singleShot(0,choose)
        self.w.speed.click()
        self.assertEqual(q.performance.load(self.folder),'Editing')
        self.assertEqual(self.w.mode,'Editing')

    def test_tray_quit_paused_scan_saves_checkpoint(self):
        import threading
        entered=threading.Event()
        def hold(directory,progress,cancel,*args,**kwargs):
            entered.set()
            cancel.stop.wait(5)
            raise q.Cancelled()
        with patch.object(q.qt_tray.Tray,'available',return_value=True), \
                patch.object(q.volumes,'online',return_value={'test':self.root}), \
                patch.object(q.index,'scan',side_effect=hold),patch.object(self.w,'confirm',return_value=True):
            self.w.launch()
            tray=self.w.tray
            tray.close_option.setChecked(True)
            self.w.scan_job('index')
            self.assertTrue(entered.wait(3))
            self.w.close()
            self.assertTrue(tray.hidden)
            tray.refresh()
            tray.pause.trigger()
            self.assertFalse(self.w.worker.stop.go.is_set())
            tray.quit()
            self.wait()
            self.assertFalse(self.w.isVisible())
            self.assertFalse(tray.icon.isVisible())
            self.assertFalse(self.w.scheduler.isActive())
            self.assertEqual(q.scan_jobs.read(self.folder)['kind'],'index')

    def test_startup_entry_owns_only_this_installation(self):
        from unittest.mock import MagicMock
        import sys
        registry=MagicMock()
        with patch.dict(sys.modules,winreg=registry),patch.object(launcher,'startup_value',return_value=None) as current, \
                patch.object(Path,'is_file',return_value=True),patch.object(sys,'base_prefix',str(self.root/'Python Home')):
            command=launcher.startup_command()
            self.assertIn('pythonw.exe"',command)
            self.assertTrue(command.endswith('--tray'))
            launcher.set_startup(True)
            registry.SetValueEx.assert_called_once_with(registry.CreateKey().__enter__(),launcher.RUN_NAME,0,registry.REG_SZ,command)
            current.return_value='unrelated'
            with self.assertRaises(ValueError): launcher.set_startup(False)
            registry.DeleteValue.assert_not_called()
            current.return_value=command
            launcher.set_startup(False)
            registry.DeleteValue.assert_called_once()

    @unittest.skipUnless(os.name=='nt','Native Windows launcher lock')
    def test_tray_signin_skips_updates_and_reopen_signals_existing_instance(self):
        import sys
        python=self.root/'.venv'/('studio-'+launcher.QT)/'Scripts'/'pythonw.exe'
        python.parent.mkdir(parents=True)
        python.touch()
        launcher.set_updates(True)
        def child(command):
            self.assertEqual(command[0],str(python))
            self.assertEqual(command[-1],'--tray')
            with patch.object(sys,'argv',['launcher.py','--desktop']):
                self.assertEqual(launcher.main(),0)
            self.assertTrue((launcher.marker().parent/'show-window').exists())
            return 0
        with patch.object(launcher,'ROOT',self.root),patch.object(sys,'argv',['launcher.py','--tray']), \
                patch.object(launcher,'update') as update,patch.object(subprocess,'call',side_effect=child) as launch:
            self.assertEqual(launcher.main(),0)
            update.assert_not_called()
            launch.assert_called_once()

    def test_live_changes_opt_in_and_review(self):
        source=self.root/'Inbox'
        source.mkdir()
        path=source/'film.mov'
        path.write_bytes(b'camera')
        uid,rel=q.volumes.key(source)
        self.w.sources=[(uid,rel)]
        self.assertIsNone(self.w.monitor)
        def enable(box):
            self.button('Start monitoring',box).click()
            return q.QDialog.Rejected
        with patch.object(q.QDialog,'exec',enable),patch.object(q.live_sources.threading.Thread,'start'):
            self.w.live_dialog()
        self.assertTrue((self.folder/'live-enabled').exists())
        changes={(uid,path):q.fs.stamp(path)}
        self.w.monitor.latest=('Ready',changes)
        self.w.live_update()
        self.assertIn('1',self.w.live_button.text())
        with patch.object(q.QDialog,'exec',return_value=q.QDialog.Accepted),patch.object(self.w,'week') as week:
            self.w.live_dialog()
            week.assert_called_once_with(changes=changes)
        def dismiss(box):
            self.button('Dismiss changes',box).click()
            self.assertFalse(self.w.monitor.latest[1])
            self.button('Stop monitoring',box).click()
            return q.QDialog.Rejected
        with patch.object(q.QDialog,'exec',dismiss),patch.object(self.w,'confirm',return_value=True): self.w.live_dialog()
        self.assertFalse((self.folder/'live-enabled').exists())
        self.assertIsNone(self.w.monitor)
        self.assertEqual(path.read_bytes(),b'camera')

    def test_smart_inbox_filters_and_pages_only_matching_imports(self):
        source=self.root/'Media'
        source.mkdir()
        uid,rel=q.volumes.key(source)
        self.w.sources=[(uid,rel)]
        self.w.monitor=q.live_sources.Monitor(self.folder,self.w.sources,q.fs)
        files={(uid,source/'LA COMIC CON'/f'clip{i}.mov'):(1,i,10,0) for i in range(205)}
        other={(uid,source/'Studio'/'clip.mov'):(1,500,3,0)}
        self.w.monitor.latest=('Ready',files|other)
        def select(box):
            groups=box.findChild(q.QComboBox)
            self.assertEqual(groups.count(),3)
            groups.setCurrentIndex(1)
            self.button('Next',box).click()
            self.assertEqual(box.findChild(q.QTableWidget).rowCount(),5)
            box.findChild(q.QLineEdit).setText('clip')
            return q.QDialog.Accepted
        with patch.object(q.QDialog,'exec',select),patch.object(self.w,'week') as week:
            self.w.live_dialog()
            week.assert_called_once_with(changes=files)

    def test_import_sessions_preserve_checked_files_and_filter(self):
        from test_import_sessions import sample
        rows=[sample('LA COMIC CON/card/a.jpg','2026-12-28 11:00:00'),
              sample('LA COMIC CON/card/b.jpg','2026-12-28 15:00:00')]
        self.w.staged=rows,(),'Weekly'
        self.w.preview()
        with patch.object(q.QDialog,'exec',return_value=q.QDialog.Accepted):
            self.button('Import sessions').click()
            self.wait()
        table=self.w.content.findChild(q.QTableWidget)
        self.assertEqual(table.rowCount(),1)
        self.assertEqual(table.item(0,0).text(),'a.jpg')
        self.button('Clear visible').click()
        self.assertEqual([r.checked for r in rows],[False,True])
        with patch.object(self.w,'review_text',return_value=False) as confirm:
            self.w.approve()
            self.assertIn('b.jpg',confirm.call_args.args[1])
        self.button('All files').click()
        self.assertEqual(self.w.content.findChild(q.QTableWidget).rowCount(),2)

    def test_raw_studio(self):
        import json, importlib.util, qt_media
        if not qt_media.installed() or not importlib.util.find_spec('rawpy'):
            self.skipTest('Optional RAW tools unavailable')
        from test_raw_engine import dng
        import qt_inspection, raw_engine
        from PIL import Image
        path = self.root/'IMG_001.DNG'
        path.write_bytes(dng())
        path.with_suffix('.xmp').write_bytes(b'keep')
        Image.new('RGB',(160,120),'gray').save(path.with_suffix('.JPG'))
        before = {p:p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        uid,rel = q.volumes.key(path)
        rows = raw_engine.pair(dict(uid=uid,rel=rel,signature=json.dumps(q.fs.stamp(path))))
        box = qt_inspection.Inspection(self.w,rows,studio=True)
        def wait():
            end = time.monotonic()+35
            while box.busy or box.debounce.isActive():
                self.app.processEvents()
                time.sleep(.01)
                self.assertLess(time.monotonic(),end)
            self.assertFalse(box.closed,box.status.text())
        try:
            box.show()
            wait()
            a,b = box.panels
            initial,reference = a.info['histogram'],b.info['crop']
            box.ev.setValue(-1)
            box.recover.click()
            box.balance.setCurrentIndex(2)
            wait()
            self.assertIn('Daylight WB',box.status.text())
            self.assertNotEqual(initial,a.info['histogram'])
            box.fit.click()
            wait()
            self.assertTrue(box.overlay.isEnabled())
            self.assertEqual(reference,b.info['crop'])
            self.button('Reset',box).click()
            wait()
            self.assertEqual(initial,a.info['histogram'])
        finally:
            box.stop()
            box.close()
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.iterdir() if p.is_file()})

    def test_inspect_original_pixels_and_clipping(self):
        import qt_media
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import original_inspection as oi
        from PIL import Image
        from io import BytesIO
        import base64
        path = self.root/'frame.png'
        photo = Image.new('RGB',(2010,370),(31,45,50))
        photo.putpixel((2009,369),(255,1,3))
        photo.save(path)
        uid,rel = q.volumes.key(path)
        item = dict(uid=uid,rel=rel,sig=q.fs.stamp(path))
        session = oi.Session([item,item])
        req = dict(items=[item,item],center=(1,1),overlay=False)
        data = session.render(req)['images'][0]
        self.assertEqual(data['size'],(2010,370))
        self.assertEqual(data['rect'],(1650,130,2010,370))
        self.assertEqual(data['focus'],(1882,242,2010,370))
        self.assertEqual(sum(data['histogram']),2010*370*3)
        self.assertEqual(data['saturated'],[1,0,0])
        self.assertEqual(data['clipped'],1)
        def pixel(row):
            with Image.open(BytesIO(base64.b64decode(row['crop']))) as frame:
                return frame.getpixel((359,239))
        self.assertEqual(pixel(data),(255,1,3))
        marked = session.render(dict(req,overlay=True))['images'][0]
        self.assertEqual(pixel(marked),(255,0,200))
        self.assertEqual(marked['sharpness'],data['sharpness'])
        self.assertEqual(pixel(session.render(req)['images'][0]),(255,1,3))
        with patch.object(q.volumes,'online',return_value={}):
            with self.assertRaises(ValueError): session.render(req)
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError): session.render(req)

    def test_inspection_orientation_and_small_images(self):
        import qt_media
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import original_inspection as oi
        from PIL import Image
        path = self.root/'rotated.jpg'
        tags = Image.Exif()
        tags[274] = 6
        Image.new('RGB',(300,160),'orange').save(path,exif=tags)
        uid,rel = q.volumes.key(path)
        item = dict(uid=uid,rel=rel,sig=q.fs.stamp(path))
        session = oi.Session([item,item])
        self.assertEqual(session.frames[0].size,(160,300))
        self.assertEqual(oi.bounds((160,300),(0,0),oi.CROP),(0,0,160,240))
        self.assertIsNone(oi.region(Image.new('RGB',(15,10)),(.5,.5),False)['sharpness'])
        with self.assertRaises(ValueError): oi.Session([dict(item,rel='../wrong.jpg'),item])

    def test_inspection_process_and_linked_navigation(self):
        import qt_media
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import json
        import qt_inspection as inspect
        from PIL import Image,ImageDraw,ImageFilter
        rows = []
        for i,scale in enumerate((1,2)):
            path = self.root/f'test{i}.png'
            pic = Image.new('RGB',(800*scale,600*scale),'#252525')
            draw = ImageDraw.Draw(pic)
            for x in range(0,pic.width,16): draw.rectangle((x,0,x+5,pic.height-1),fill='white')
            if i: pic = pic.filter(ImageFilter.GaussianBlur(2))
            pic.save(path)
            uid,rel = q.volumes.key(path)
            rows.append(dict(uid=uid,rel=rel,signature=json.dumps(q.fs.stamp(path))))
        box = inspect.Inspection(self.w,rows)
        def wait():
            end = time.monotonic()+35
            while box.busy:
                self.app.processEvents()
                time.sleep(.01)
                self.assertLess(time.monotonic(),end)
        try:
            box.show()
            wait()
            self.assertFalse(box.closed,box.status.text())
            a,b = box.panels
            self.assertGreater(a.info['sharpness'],b.info['sharpness'])
            self.assertEqual(a.info['rect'],[220,180,580,420])
            box.move_to(.25,.25)
            box.move_to(.75,.5)
            box.overlay.click()
            wait()
            self.assertEqual(a.info['rect'],[420,180,780,420])
            self.assertEqual(b.info['rect'],[1020,480,1380,720])
            self.assertEqual(a.canvas.pixmap().width(),360)
            self.assertEqual(a.info['saturated'],[300*600]*3)
            path.write_bytes(b'replaced')
            box.pan(-1,0)
            wait()
            self.assertTrue(box.closed)
            self.assertEqual(a.canvas.text(),'Original unavailable')
        finally:
            box.stop()
            box.close()
        self.assertEqual(box.proc.state(),inspect.QProcess.NotRunning)

    def test_portrait_detector(self):
        import importlib.util
        if not importlib.util.find_spec('cv2'): self.skipTest('Optional OpenCV unavailable')
        import portrait
        import numpy as np
        from PIL import Image,ImageFilter
        from unittest.mock import Mock
        for name in ('frontalface_default','eye_tree_eyeglasses'):
            self.assertFalse(portrait.cascade(name).empty())
        frame = Image.new('L',(300,300),180)
        self.assertNotIn('score',portrait.analyze(frame))
        faces,eyes = Mock(),Mock()
        faces.detectMultiScale.return_value = [(0,0,280,280)]
        eyes.detectMultiScale.return_value = []
        with patch.object(portrait,'cascade',side_effect=lambda name:faces if 'face' in name else eyes):
            self.assertIn('uncertain',portrait.analyze(frame)['note'])
            gray = np.array(frame)
            gray[112:118,:] = 30
            self.assertIn('blink',portrait.analyze(Image.fromarray(gray))['note'])
            eyes.detectMultiScale.return_value = [(60,90,50,50),(170,90,50,50)]
            gray[:,::10] = 50
            pic = Image.fromarray(gray)
            a = portrait.analyze(pic)
            self.assertEqual(len(a['eyes']),2)
            self.assertGreater(a['score'],portrait.analyze(pic.filter(ImageFilter.GaussianBlur(1.4)))['score'])
            faces.detectMultiScale.return_value *= 2
            self.assertIn('Multiple',portrait.analyze(pic)['note'])

    def test_portrait_worker_and_eye_positions(self):
        import importlib.util,json,qt_media,qt_stacks,qt_inspection,visual_stacks
        if not qt_media.installed() or not importlib.util.find_spec('cv2'):
            self.skipTest('Optional portrait tools unavailable')
        from PIL import Image
        rows = []
        for i in range(2):
            path = self.root/f'eye{i}.jpg'
            Image.new('RGB',(1000,600),'gray').save(path)
            uid,rel = q.volumes.key(path)
            rows.append(dict(uid=uid,rel=rel,mount=self.root,signature=json.dumps(q.fs.stamp(path))))
        result = visual_stacks.Result([(rows[0],[(rows[1],0,True)])],2,0)
        qt_stacks.analyze_portraits(result,str,None)
        self.assertEqual(rows[0]['portrait']['note'],'No clear frontal face')
        for i,item in enumerate(rows):
            item['portrait'] = dict(eyes=[[.3+.05*i,.4],[.6+.05*i,.4]])
        box = qt_inspection.Inspection(self.w,rows)
        def check(left,right):
            end = time.monotonic()+30
            while box.busy:
                self.app.processEvents()
                time.sleep(.01)
                self.assertLess(time.monotonic(),end)
            self.assertFalse(box.closed,box.status.text())
            self.assertEqual([panel.info['rect'][0] for panel in box.panels],[left,right])
        try:
            box.show()
            check(120,170)
            self.button('Right eye',box).click()
            check(420,470)
            self.button('Center',box).click()
            check(320,320)
        finally:
            box.stop()
            box.close()
        path.write_bytes(b'changed')
        rows[0]['mount'] = None
        qt_stacks.analyze_portraits(result,str,None)
        self.assertIn('Offline',rows[0]['portrait']['note'])
        self.assertIn('changed',rows[1]['portrait']['note'])

    def test_burst_review_offline(self):
        import qt_catalog,qt_stacks,qt_media,media_metadata
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        from PIL import Image,ImageDraw,ImageFilter
        folder = self.root/'Bursts'
        folder.mkdir()
        photo = Image.new('RGB',(384,288),'#343849')
        pen = ImageDraw.Draw(photo)
        for x in range(0,384,40):
            for y in range(0,288,40):
                pen.rectangle((x,y,x+18,y+18),fill='#dfad7f')
        for second,radius in [(0,4),(1,0),(8,0),(9,0)]:
            photo.filter(ImageFilter.GaussianBlur(radius)).save(folder/f'{second}.jpg',quality=95)
        def metadata(path,size):
            return media_metadata.Capture(f'2026-11-01 10:00:0{path.stem}',model='R50',status='Capture')
        before = {p:p.read_bytes() for p in folder.iterdir()}
        with patch.object(media_metadata,'extract',metadata):
            qt_catalog.build(self.folder,folder,False,True,str,None)
        seen = []
        def inspect(box):
            def labels(): return ' '.join(node.text() for node in box.findChildren(qt_stacks.QLabel))
            self.assertFalse(self.button('Inspect originals at 100%',box).isEnabled())
            seen.append(labels())
            self.button('Next undecided',box).click()
            seen.append(labels())
            box.accept()
        with patch.object(q.volumes,'online',return_value={}),patch.object(q.QDialog,'exec',inspect):
            qt_stacks.run(self.w,('','Photos','Offline',0,'',''),bursts=True)
            self.wait()
        self.assertIn('Suggested keeper',seen[0])
        self.assertIn('sharper edges',seen[0])
        self.assertIn('Too close',seen[1])
        self.assertEqual(before,{p:p.read_bytes() for p in folder.iterdir()})

    def test_quality_suggestion_offline(self):
        import qt_catalog
        import qt_stacks
        import qt_media
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        from PIL import Image,ImageDraw,ImageFilter
        folder = self.root/'Shots'
        folder.mkdir()
        photo = Image.new('RGB',(384,288),'#343849')
        pen = ImageDraw.Draw(photo)
        for x in range(0,384,40):
            for y in range(0,288,40):
                pen.rectangle((x,y,x+18,y+18),fill='#dfad7f')
        for i,radius in enumerate((4,3,0)):
            photo.filter(ImageFilter.GaussianBlur(radius)).save(folder/f'{i}.jpg',quality=95)
        qt_catalog.build(self.folder,folder,False,True,str,None)
        self.assertIsNone(qt_stacks.assess(b'broken'))
        path = folder/'0.jpg'
        pick = q.fs.Row(path,folder,q.fs.stamp(path),'','',volume=q.volumes.key(path)[0])
        qt_catalog.media_ratings.save(self.folder,pick,stars=5,flag='Pick')
        inspected = []
        def inspect(box):
            self.assertFalse(self.button('Inspect originals at 100%',box).isEnabled())
            button = self.button('Show suggestion',box)
            self.assertTrue(button.isEnabled())
            button.click()
            self.assertEqual(box.findChildren(qt_stacks.QSpinBox)[1].value(),2)
            inspected.extend(node.text() for node in box.findChildren(qt_stacks.QLabel))
            box.accept()
        with patch.object(q.volumes,'online',return_value={}),patch.object(q.QDialog,'exec',inspect):
            qt_stacks.run(self.w,('','Photos','Offline',0,'',''))
            self.wait()
        self.assertTrue(any('Sharpness' in text for text in inspected))
        self.assertTrue(any('sharper edges' in text for text in inspected))
        self.assertEqual(qt_catalog.media_ratings.load(self.folder,[pick]),{0:(5,'Pick')})

    def test_visual_stacks_read_only_review(self):
        import qt_catalog
        import qt_stacks
        import qt_media
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        from PIL import Image,ImageDraw
        folder = self.root/'Gallery'
        folder.mkdir()
        original = Image.new('RGB',(640,480),'navy')
        ImageDraw.Draw(original).rectangle((32,32,200,200),fill='green')
        original.save(folder/'one.jpg')
        variant = original.resize((320,240))
        ImageDraw.Draw(variant).ellipse((180,110,195,125),fill='white')
        variant.save(folder/'two.jpg',quality=85)
        qt_catalog.build(self.folder,folder,False,True,str,None)
        self.w.page(4,catalog=True)
        self.wait()
        seen = []
        def inspect(box):
            switch = box.findChild(qt_stacks.QCheckBox)
            switch.click()
            seen.extend(b.text() for b in box.findChildren(q.QPushButton))
            self.assertTrue(switch.isChecked())
            box.accept()
        with patch.object(q.QDialog,'exec',inspect):
            self.button('Visual stacks').click()
            self.wait()
        self.assertIn('Back to catalog',seen)
        self.assertFalse(any('Delete' in s or 'Quarantine' in s for s in seen))
        self.assertEqual(len(list(folder.iterdir())),2)

    def test_editor_handoff_actions(self):
        import qt_editors as ed
        import json
        from PySide6.QtCore import Qt
        from unittest.mock import Mock
        path = self.root/'R50.CR3'
        path.write_bytes(b'unchanged')
        side = self.root/'R50.xmp'
        side.write_bytes(b'sidecar')
        uid,rel = q.volumes.key(path)
        row = dict(uid=uid,rel=rel,signature=json.dumps(q.fs.stamp(path)))
        box = ed.Review(self.w,[row])
        self.addCleanup(box.close)
        box.show()
        box.check.click()
        self.assertFalse(box.drag.isEnabled())
        box.ack.click()
        self.assertTrue(box.drag.isEnabled())
        with patch.object(ed,'QDrag') as drag:
            box.send(True)
            drag.return_value.exec.assert_called_once_with(Qt.CopyAction)
            urls = drag.return_value.setMimeData.call_args.args[0].urls()
            self.assertEqual([Path(u.toLocalFile()) for u in urls],[path])
        clipboard = Mock()
        with patch.object(ed.QApplication,'clipboard',return_value=clipboard):
            box.copy.click()
            self.assertEqual(clipboard.setMimeData.call_args.args[0].text(),str(path))
            side.write_bytes(b'changed sidecar file')
            box.copy.click()
            self.assertEqual(clipboard.setMimeData.call_count,1)
            self.assertFalse(box.drag.isEnabled())
        box.editor.setCurrentText('Blender')
        box.check.click()
        self.assertFalse(box.copy.isEnabled())
        self.assertIn('outside',box.status.text())
        with patch.object(ed.QInputDialog,'getText',return_value=('BS Scene',True)):
            self.button('Save layout…',box).click()
        self.assertEqual(ed.layouts.load(self.folder)[-1].name,'BS Scene')
        self.assertEqual(path.read_bytes(),b'unchanged')
        self.assertFalse(self.errors)

    def test_contact_sheet_pages_marks_and_handoff(self):
        import qt_contact as sheet,qt_catalog,qt_stacks
        from PySide6.QtCore import Qt
        folder = self.root/'Shoot'
        folder.mkdir()
        for i in range(50):
            (folder/f'{i:02}.jpg').write_bytes(b'fixture')
        qt_catalog.build(self.folder,folder,False,False,str,None)
        items = sheet.catalog.search(self.folder,kind='Photos',consume=list,sheet=True)
        self.assertEqual(len(items),50)
        self.assertNotIn('jpeg',items[0])
        box = sheet.Sheet(self.w,items)
        self.addCleanup(box.close)
        box.show()
        self.button('Pick · P',box).click()
        self.button('5',box).click()
        self.button('Add all picks',box).click()
        box.nxt.click()
        self.assertEqual(box.grid.count(),2)
        box.toggle.click()
        self.assertEqual(len(box.selected),2)
        self.button('Reject · X',box).click()
        self.assertFalse(box.compare.isEnabled())
        self.assertFalse(box.toggle.isEnabled())
        box.undo.click()
        self.assertTrue(box.compare.isEnabled())
        seen = []
        def compare(dialog):
            seen.append(dialog.windowTitle())
            self.assertTrue(self.button('Inspect originals at 100%',dialog).isEnabled())
            dialog.accept()
        with patch.object(q.QDialog,'exec',compare):
            box.compare.click()
        self.assertIn('Compare photos',seen[0])
        self.assertFalse(self.errors)
        refs = sheet.references(box.selected.values(),lambda _:True)
        self.assertEqual([Path(url.toLocalFile()).name for url in refs.urls()],['00.jpg','48.jpg'])
        self.assertIsNone(sheet.references(box.selected.values(),lambda n:n<1))
        def remove(dialog):
            dialog.findChild(sheet.QListWidget).item(1).setCheckState(Qt.Unchecked)
            dialog.accept()
            return q.QDialog.Accepted
        with patch.object(q.QDialog,'exec',remove):
            box.list_button.click()
        self.assertEqual(len(box.selected),1)
        box.prev.click()
        self.assertIn('Pick',box.grid.item(0).text())
        stored = sheet.catalog.search(self.folder,kind='Photos',flag='Pick')[2]
        self.assertEqual((len(stored),stored[0]['stars']),(1,5))
        path = folder/'00.jpg'
        self.assertEqual(path.read_bytes(),b'fixture')
        path.write_bytes(b'replaced file')
        with self.assertRaises(ValueError): sheet.references(box.selected.values(),lambda _:True)
        with self.assertRaises(ValueError): sheet.mark(self.folder,items[0],stars=1)
        self.assertFalse(self.errors)

    def test_contact_sheet_catalog_offline_and_filter(self):
        import qt_contact as sheet,qt_catalog
        folder = self.root/'Shoot'
        folder.mkdir()
        for name in ('frame.jpg','other.jpg','frame.mp4'):
            (folder/name).write_bytes(b'fixture')
        qt_catalog.build(self.folder,folder,False,False,str,None)
        seen = []
        def inspect(box):
            seen.append(box.grid.count())
            box.toggle.click()
            self.assertFalse(box.copy.isEnabled())
            self.assertFalse(box.markers[0].isEnabled())
            box.accept()
        with patch.object(q.volumes,'online',return_value={}),patch.object(q.QDialog,'exec',inspect):
            sheet.run(self.w,('frame','','Offline',0,'',''),lambda:seen.append('refresh'))
            self.wait()
        self.assertEqual(seen,[1,'refresh'])
        with self.assertRaises(ValueError):
            sheet.references([dict(flag='Reject')],lambda _:True)
        with self.assertRaises(ValueError):
            sheet.run(self.w,('','Video','',0,'',''),lambda:None)

    def test_media_catalog_gallery_and_offline(self):
        import qt_catalog
        import qt_media
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        from PIL import Image
        folder = self.root/'Shoot'
        folder.mkdir()
        photo = folder/'frame.jpg'
        Image.new('RGB',(270,180),'orange').save(photo)
        self.w.page(4)
        self.button('Media catalog').click()
        self.wait()
        grid = self.w.content.findChild(qt_catalog.QListWidget)
        with patch.object(qt_catalog.QFileDialog,'getExistingDirectory',return_value=str(folder)),patch.object(self.w,'confirm',return_value=True):
            self.button('Index media folder…').click()
            self.wait()
        self.assertEqual(grid.count(),1)
        self.assertTrue(qt_catalog.catalog.search(self.folder)[2][0]['jpeg'])
        grid.setCurrentRow(0)
        with patch.object(qt_catalog.QInputDialog,'getInt',return_value=(4,True)):
            self.button('Rate').click()
            self.wait()
        self.assertIn('4 ★',grid.item(0).text())
        with patch.object(q.volumes,'online',return_value={}):
            self.button('Search').click()
            self.wait()
            self.assertIn('Offline',grid.item(0).text())
            grid.setCurrentRow(0)
            self.assertFalse(self.button('Show folder').isEnabled())
            self.assertFalse(self.button('Rate').isEnabled())
            with patch.object(qt_catalog.QInputDialog,'getText',return_value=('Event',True)):
                self.button('Set event').click()
                self.wait()
            self.assertEqual(qt_catalog.catalog.search(self.folder)[3],['Event'])
        self.button('← Archives').click()
        self.assertEqual(self.w.title.text(),'Archives')

    def test_shoot_workflow_single_approval(self):
        import qt_camera
        import shoot_workflow as flow
        src,dest = self.root/'Camera',self.root/'Studio'
        src.mkdir()
        dest.mkdir()
        (src/'shot.jpg').write_bytes(b'photo')
        flow.change(self.folder,flow.Recipe('Photo day','Photography',False,0))
        def select_workflow():
            dlg = self.app.activeModalWidget()
            dlg.findChildren(q.QComboBox)[0].setCurrentText('Photo day')
            self.button('Use workflow',dlg).click()
        def preview():
            dialog = self.app.activeModalWidget()
            self.button('Add camera folder…',dialog).click()
            title = next(e for e in dialog.findChildren(q.QLineEdit) if e.placeholderText().startswith('Shoot name'))
            title.setText('Demo')
            self.button('Primary folder…',dialog).click()
            q.QTimer.singleShot(0,select_workflow)
            self.button('Workflow…',dialog).click()
            self.button('Preview workflow',dialog).click()
            if dialog.isVisible(): dialog.reject()
        with patch.object(qt_camera.QFileDialog,'getExistingDirectory',side_effect=[str(src),str(dest)]),patch.object(self.w,'review_text',return_value=True) as review,patch.object(self.w,'report'):
            q.QTimer.singleShot(0,preview)
            qt_camera.configure(self.w,[])
            self.wait()
            review.assert_called_once()
            self.assertIn('Photo day',review.call_args.args[1])
            self.assertEqual(len(list((dest/'Photo - Demo').rglob('*.jpg'))),1)
            self.assertTrue((src/'shot.jpg').exists())

    def test_visual_tags(self):
        import media_catalog,visual_tags
        from PySide6.QtWidgets import QCheckBox,QPushButton
        from PySide6.QtCore import QTimer
        folder = self.root/'Visual'
        folder.mkdir()
        path = folder/'test.jpg'
        path.write_bytes(b'original')
        media_catalog.cache_folder(self.folder,folder,lambda *_:b'preview',str)
        self.button('Asset library').click()
        self.wait()
        self.assertFalse(self.button('Review tags…').isEnabled())
        with patch.object(self.w,'confirm',return_value=True), \
             patch.object(visual_tags,'PACKAGES',{}),patch.object(visual_tags,'prepare'), \
             patch.object(visual_tags,'Classifier',return_value=lambda _:['workshop']):
            self.button('Auto-tag…').click()
            self.wait()
        self.assertTrue(self.button('Review tags…').isEnabled())
        def change():
            box = self.app.activeModalWidget()
            box.findChild(QCheckBox).click()
            next(b for b in box.findChildren(QPushButton) if b.text()=='Save changes').click()
        for count in (0,1):
            QTimer.singleShot(50,change)
            self.button('Review tags…').click()
            self.wait()
            import asset_library
            self.assertEqual(asset_library.search(self.folder,'visual:workshop')[0],count)
        self.assertEqual(path.read_bytes(),b'original')

    def test_smart_collections(self):
        import qt_collections as ui
        self.button('Asset library').click()
        self.wait()
        picker = self.w.content.findChild(ui.QComboBox,'collections')
        query = self.w.content.findChild(q.QLineEdit)
        picker.activated.emit(picker.findText('Canon R50'))
        self.wait()
        self.assertIn('camera:R50',query.text())
        self.assertFalse(self.button('Remove').isEnabled())
        with patch.object(ui.QInputDialog,'getText',return_value=('My filter',True)):
            self.button('Save as…').click()
            self.wait()
            query.setText('ext:mov')
            self.button('Update…').click()
            self.wait()
        self.button('Clear').click()
        self.wait()
        picker.activated.emit(picker.findText('My filter'))
        self.wait()
        self.assertEqual(query.text(),'ext:mov')
        with patch.object(self.w,'confirm',return_value=True):
            self.button('Remove').click()
            self.wait()
        self.assertEqual(picker.findText('My filter'),-1)

    def test_asset_library_navigation_and_offline(self):
        import qt_assets
        folder = self.root/'Library'
        folder.mkdir()
        (folder/'one.jpg').write_bytes(b'photo')
        (folder/'two.jpg').write_bytes(b'photo')
        self.button('Asset library').click()
        self.wait()
        grid = self.w.content.findChild(qt_assets.QListWidget)
        with patch.object(qt_assets.QFileDialog,'getExistingDirectory',return_value=str(folder)), \
             patch.object(self.w,'confirm',side_effect=[True,False]):
            self.button('Index media…').click()
            self.wait()
        self.assertEqual(grid.count(),1)
        self.assertIn('2 locations',grid.item(0).text())
        self.assertTrue(self.button('Verify copies').isEnabled())
        with patch.object(q.volumes,'online',return_value={}):
            self.button('Search').click()
            self.wait()
            self.assertIn('Offline',grid.item(0).text())
            self.assertFalse(self.button('Show folder').isEnabled())
            self.assertFalse(self.button('Verify copies').isEnabled())
        self.button('Archives').click()
        self.button('Asset library').click()
        self.wait()
        self.assertEqual(self.w.title.text(),'Asset library')

    def test_media_identity_opt_in_preview(self):
        import test_camera_import
        import media_identity
        import qt_identity
        f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        dest = f.parents[0]/'Archive'
        dest.mkdir()
        (dest/'renamed.jpg').write_bytes(f.jpg)
        (f.folder/'extra.jpg').write_bytes(f.jpg+b'extra')
        media_identity.index(self.folder,dest,q.volumes.key(dest),str,None)
        self.w.devices.poll()
        desk = q.qt_ingest.Center(self.w)
        self.addCleanup(desk.reject)
        desk.show()
        desk.view.item(0,0).setCheckState(q.Qt.Checked)
        desk.name.setText('Second shoot')
        desk.recipe.setCurrentIndex(0)
        desk.set_target(0,f.parents[0])
        state = []
        def inspect():
            box = self.app.activeModalWidget()
            if not box or 'Media identity' not in box.windowTitle():
                if self.w.worker: q.QTimer.singleShot(10,inspect)
                return
            try:
                table = box.findChild(q.QTableWidget)
                i = next(i for i in range(table.rowCount()) if table.item(i,1).text()=='Verified')
                cell = table.item(i,3)
                state.append(cell.checkState())
                cell.setCheckState(q.Qt.Checked)
                self.button('Preview with 1 skips',box).click()
            except Exception as exc:
                self.errors.append(str(exc))
                box.reject()
        qt_identity.compare(desk)
        q.QTimer.singleShot(10,inspect)
        self.wait()
        self.assertEqual(state,[q.Qt.Unchecked])
        self.assertEqual([x.src.name for x in desk.plan.ingest.copies],['extra.jpg'])
        self.assertFalse(desk.plan.ingest.copies[0].dst.exists())

    def test_backup_repair_review_and_followup(self):
        import test_camera_import
        import camera_import
        from unittest.mock import Mock
        f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        plan = camera_import.prepare(self.folder,f.req,str)
        camera_import.execute(self.folder,plan,str)
        missing = plan.copies[1].dst
        missing.unlink()
        self.w.devices.poll()
        desk = q.qt_ingest.Center(self.w)
        self.addCleanup(desk.reject)
        desk.show()
        desk.view.item(0,0).setCheckState(q.Qt.Checked)
        seen = Mock(side_effect=[True,True,False])
        with patch('card_readiness.disks',return_value=dict(card=0,studio=1,archive=2)), \
             patch.object(self.w,'confirm',return_value=True),patch('qt_readiness.show',seen), \
             patch.object(self.w,'review_text',side_effect=[False,True]) as review:
            desk.check_cards()
            self.wait()
            self.assertFalse(missing.exists())
            desk.check_cards()
            self.wait()
        self.assertEqual(review.call_count,2)
        self.assertIn(str(missing),review.call_args.args[1])
        self.assertEqual(missing.read_bytes(),f.jpg)
        self.assertTrue(seen.call_args.args[1].covered)

    def test_readiness_decline_then_review(self):
        import test_camera_import
        from PySide6.QtWidgets import QComboBox,QTableWidget,QPlainTextEdit
        f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.w.devices.poll()
        desk = q.qt_ingest.Center(self.w)
        self.addCleanup(desk.reject)
        desk.show()
        desk.view.item(0,0).setCheckState(q.Qt.Checked)
        with patch.object(self.w,'confirm',return_value=False): desk.check_cards()
        self.assertIsNone(self.w.worker)
        state = []
        def inspect():
            box = self.app.activeModalWidget()
            if not box or 'Card readiness' not in box.windowTitle():
                if self.w.worker: q.QTimer.singleShot(10,inspect)
                return
            try:
                state.append(box.findChild(QTableWidget).item(0,1).text())
                state.append(box.findChild(QPlainTextEdit).toPlainText())
                box.findChild(QComboBox).setCurrentIndex(2)
                state.append(box.findChild(QTableWidget).rowCount())
            finally:
                box.reject()
        with patch.object(self.w,'confirm',return_value=True),patch('card_readiness.disks',return_value={}):
            desk.check_cards()
            q.QTimer.singleShot(10,inspect)
            self.wait()
        self.assertEqual(state[0],'No camera receipt')
        self.assertIn(f.photo.name,state[1])
        self.assertEqual(state[2],0)
        self.assertEqual(f.photo.read_bytes(),f.jpg)

    def test_calendar_cover(self):
        import qt_content_calendar,test_content_calendar,test_cover_frames
        from PySide6.QtWidgets import QComboBox,QListWidget
        from PySide6.QtGui import QImage
        receipt = test_content_calendar.fixture(self.root/'Cover batch',1)
        test_cover_frames.sample(receipt.parent/'01-Helmet-1-01.mp4')
        box = qt_content_calendar.show(self.w,self.w,receipt)
        self.button('Add this batch',box).click()
        self.button('Cover frames…',box).click()
        self.app.processEvents()
        picker = self.app.activeModalWidget()
        with patch('qt_audio_review.install',return_value=True):
            self.button('Find frames',picker).click()
        self.assertGreater(picker.findChild(QListWidget).count(),0)
        picker.findChildren(QComboBox)[1].setCurrentIndex(1)
        self.button('Save cover',picker).click()
        self.app.processEvents()
        image = QImage(str(next(receipt.parent.glob('Cover-*.jpg'))))
        self.assertEqual((image.width(),image.height()),(1080,1080))
        box.reject()

    def test_montage_preview(self):
        import qt_cut_playback,test_cut_projects,transcript_library,dialogue_edit,short_montage
        from dataclasses import replace
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        state = fixture.state
        part = transcript_library.assembly(state)[0]
        parts = [replace(part,end=part.start+4000)]
        edit = dialogue_edit.Edit(parts,[[0,4000,'Hello']],['Host'],[(0,4000,0)])
        viewer = qt_cut_playback.Preview(self.w,self.w,state.bundle,parts,0,edit=edit)
        viewer.open()
        original = viewer.seq
        from PySide6.QtWidgets import QComboBox
        self.button('Effects…',viewer).click()
        self.app.processEvents()
        panel = self.app.activeModalWidget()
        panel.findChild(QComboBox).setCurrentText('Shutter')
        self.button('At cut',panel).click()
        self.button('Color grading…',panel).click()
        self.app.processEvents()
        grading = self.app.activeModalWidget()
        self.button('Auto correct',grading).click()
        self.button('Use grade',grading).click()
        self.app.processEvents()
        self.button('Apply to short',panel).click()
        self.assertEqual(viewer.effects['transition'],'Shutter')
        self.assertIsNotNone(viewer.effects['grade'])
        self.assertFalse(viewer.effect_engine.events)
        track = dict(period=500,phase=0,length=8000,auto=True,offset=0,duck=False,
                     montage=short_montage.MODES[2])
        with patch('qt_music.show',side_effect=lambda *args:args[-1](track)):
            self.button('Music…',viewer).click()
        self.assertEqual(len(viewer.seq.rows),8)
        self.assertEqual(len(viewer.effect_engine.events),7)
        self.assertIs(viewer.audio_seq,original)
        self.assertEqual(viewer.seq.locate(0)[2],original.rows[0]['trim']+3500)
        with patch('qt_music.show',side_effect=lambda *args:args[-1](None)):
            self.button('Montage ✓',viewer).click()
        self.assertIs(viewer.seq,original)
        self.assertFalse(viewer.effect_engine.events)
        self.button('Effects ✓',viewer).click()
        self.app.processEvents()
        self.button('Clear effects',self.app.activeModalWidget()).click()
        self.assertIsNone(viewer.effects)
        self.assertIsNone(viewer.music)
        viewer.reject()

    def test_short_music(self):
        import qt_music
        from PySide6.QtWidgets import QCheckBox,QSpinBox
        track = dict(path='fixture.wav',period=500,phase=120,length=4000,auto=True,offset=0,level=-18,duck=True)
        chosen = []
        box = qt_music.show(self.w,self.w,track,[dict(start=0,end=2000)],chosen.append)
        self.app.processEvents()
        self.assertEqual(box.findChild(QSpinBox).value(),120)
        box.findChild(QCheckBox).click()
        box.findChild(QSpinBox).setValue(250)
        self.button('Apply to short',box).click()
        self.assertEqual(chosen[0]['offset'],250)
        self.assertFalse(chosen[0]['auto'])

    def test_brand_kit(self):
        import qt_content_calendar,brand_kit,qt_brand_kit,berserk_brand
        from PySide6.QtWidgets import QComboBox
        box = qt_content_calendar.show(self.w)
        self.button('Brand kit…',box).click()
        self.app.processEvents()
        editor = self.app.activeModalWidget()
        self.assertTrue(qt_brand_kit.read_logo(berserk_brand.LOGO))
        editor.findChild(QComboBox).setCurrentText('Workshop build')
        from PySide6.QtWidgets import QLineEdit
        editor.findChild(QLineEdit).setText('Workshop edit')
        self.button('Brand sequences…',editor).click()
        self.app.processEvents()
        animator = self.app.activeModalWidget()
        animator.findChild(QComboBox).setCurrentText('Auto')
        self.button('Play',animator).click()
        self.button('Apply to template',animator).click()
        self.app.processEvents()
        self.button('Save and activate',editor).click()
        self.assertEqual(brand_kit.active(self.w.directory).style,'Highlight')
        self.assertEqual(brand_kit.active(self.w.directory).intro,'Auto')
        box.reject()

    def test_content_calendar(self):
        import qt_content_calendar,test_content_calendar,content_calendar
        from PySide6.QtWidgets import QComboBox,QLineEdit,QTableWidget,QDateEdit
        receipt = test_content_calendar.fixture(self.root/'Calendar batch')
        box = qt_content_calendar.show(self.w,self.w,receipt)
        self.button('Add this batch',box).click()
        view = box.findChild(QTableWidget)
        self.assertEqual(view.rowCount(),3)
        box.findChild(QComboBox).setCurrentText('Ready')
        self.button('Save changes',box).click()
        self.assertTrue(self.button('Export ready week…',box).isEnabled())
        self.assertEqual(view.item(0,4).text(),'Ready')
        self.button('Add this batch',box).click()
        self.assertEqual(view.rowCount(),3)
        self.button('Generate copy…',box).click()
        self.app.processEvents()
        draft = self.app.activeModalWidget()
        versions = draft.findChild(QTableWidget)
        self.assertEqual(versions.rowCount(),3)
        versions.selectRow(1)
        self.button('Use draft',draft).click()
        self.assertEqual(box.findChild(QComboBox).currentText(),'Draft')
        self.assertEqual(view.item(0,4).text(),'Ready')
        self.button('Save changes',box).click()
        self.assertEqual(view.item(0,4).text(),'Draft')
        self.assertIn('Berserk Studios',view.item(0,0).text())
        box.reject()

    def test_hook_versions(self):
        import qt_dialogue_edit,qt_cut_playback,cut_projects as cuts,transcript_library as lib,test_cut_projects
        from PySide6.QtWidgets import QSpinBox,QTableWidget
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        state = f.state
        rev = cuts.save(self.w.directory,'Story',state)
        parts = lib.assembly(state)
        source = lib.key(lib.Sequence(state.bundle,parts).rows,None)
        cues = [[0,1600,'Why silicone?'],[1650,3700,'Because it bends.'],[4000,7600,'The finished helmet.']]
        lib.save(self.w.directory,rev,source,'en',0,cues,['Host']*3,None)
        p = qt_cut_playback.Preview(self.w,self.w,state.bundle,parts,0)
        p.transcript.bind(rev)
        p.open()
        editor = qt_dialogue_edit.editor(p.transcript)
        import dialogue_edit
        self.button('Create shorts…',editor).click()
        self.app.processEvents()
        box = self.app.activeModalWidget()
        from PySide6.QtCore import Qt
        box.findChild(QSpinBox).setValue(1)
        self.button('Compare openings…',box).click()
        self.app.processEvents()
        hooks = self.app.activeModalWidget()
        view = hooks.findChild(QTableWidget)
        self.assertEqual(view.rowCount(),2)
        for i in range(2): view.item(i,4).setCheckState(Qt.Checked)
        self.button('Batch export…',hooks).click()
        self.app.processEvents()
        batch = self.app.activeModalWidget()
        from PySide6.QtWidgets import QComboBox,QCheckBox
        grid = batch.findChild(QTableWidget)
        self.assertEqual(grid.rowCount(),2)
        batch.findChildren(QComboBox)[7].setCurrentText('Highlight')
        self.assertEqual(grid.rowCount(),4)
        for control in batch.findChildren(QCheckBox)[:3]: control.setChecked(False)
        self.assertFalse(self.button('Export batch…',batch).isEnabled())
        batch.reject()
        self.button('Save versions',hooks).click()
        self.assertEqual(len(dialogue_edit.history(self.w.directory,rev.project,source)),2)
        self.button('Preview version',hooks).click()
        self.app.processEvents()
        viewer = self.app.activeModalWidget()
        self.assertEqual([t for _,_,t in viewer.transcript.cues],[cues[i][2] for i in (2,0,1)])
        viewer.reject()
        self.button('Use opening',hooks).click()
        self.app.processEvents()
        sequence = editor.findChildren(QTableWidget)[1]
        self.assertEqual(sequence.rowCount(),3)
        self.button('Undo',editor).click()
        self.assertEqual(sequence.rowCount(),0)
        editor.reject()
        p.reject()

    def test_shorts_editor(self):
        import brand_kit
        brand_kit.activate(self.w.directory,brand_kit.Kit(name="Review",mark="Logo + name",intro="0.5 s"))
        import qt_dialogue_edit,qt_cut_playback,cut_projects as cuts,transcript_library as lib,test_cut_projects
        from PySide6.QtWidgets import QSpinBox,QTableWidget
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        state = f.state
        rev = cuts.save(self.w.directory,'Story',state)
        parts = lib.assembly(state)
        source = lib.key(lib.Sequence(state.bundle,parts).rows,None)
        cues = [[0,1600,'Why silicone?'],[1650,3700,'Because it bends.'],[4000,7600,'The finished helmet.']]
        lib.save(self.w.directory,rev,source,'en',0,cues,['Host']*3,None)
        p = qt_cut_playback.Preview(self.w,self.w,state.bundle,parts,0)
        p.transcript.bind(rev)
        p.open()
        editor = qt_dialogue_edit.editor(p.transcript)
        import dialogue_edit
        self.button('Create shorts…',editor).click()
        self.app.processEvents()
        box = self.app.activeModalWidget()
        self.button('Review pacing…',box).click()
        self.app.processEvents()
        review = self.app.activeModalWidget()
        self.button('Restore original',review).click()
        self.button('Preview revision',review).click()
        self.app.processEvents()
        proposed = self.app.activeModalWidget()
        duration = proposed.seq.duration
        proposed.reject()
        self.button('Apply to draft',review).click()
        self.app.processEvents()
        self.button('Preview short',box).click()
        self.app.processEvents()
        viewer = self.app.activeModalWidget()
        self.assertEqual(viewer.seq.duration,duration)
        self.assertEqual(viewer.framing.currentIndex(),1)
        from unittest.mock import patch
        from PySide6.QtGui import QPixmap
        import subject_track
        paths = [[[0,.25,.5,'Motion',True]] for _ in viewer.seq.rows]
        with patch('qt_shorts.worker',return_value=dict(paths=paths)),patch('qt_audio_review.install',return_value=True):
            viewer.image = QPixmap(640,360)
            viewer.frame_time = 0
            self.button('Track subject',viewer).click()
            self.assertEqual(viewer.framing.currentText(),subject_track.TRACK)
            self.assertEqual(viewer.tracking.text(),'Motion')
            self.assertIsNone(viewer.caption_spec)
            viewer.caption_style.setCurrentText('Highlight')
            self.assertIsNotNone(viewer.overlay.get(0))
            viewer.caption_position.setCurrentText('Upper')
            self.assertEqual(viewer.caption_spec['position'],'Upper')
            self.assertEqual(viewer.mark_spec['corner'],'Bottom left')
            self.assertEqual(viewer.sequence_spec["intro"],500)
            viewer.sequences.click()
            self.assertIsNone(viewer.sequence_spec)
            viewer.branding.click()
            self.assertIsNone(viewer.mark_spec)
            viewer.branding.click()
            viewer.caption_style.setCurrentText('Off')
            self.assertIsNone(viewer.overlay)
            self.assertEqual(viewer.mark_spec['corner'],'Top left')
            viewer.framing.setCurrentIndex(1)
            self.assertEqual(viewer.tracking.text(),'')
        viewer.reject()
        self.button('Save checked',box).click()
        self.assertEqual(len(dialogue_edit.history(self.w.directory,rev.project,source)),2)
        self.button('Use selected',box).click()
        sequence = editor.findChildren(QTableWidget)[1]
        self.assertGreater(sequence.rowCount(),0)
        self.button('Undo',editor).click()
        self.assertEqual(sequence.rowCount(),0)
        editor.reject()
        p.reject()

    def test_story_editor(self):
        import qt_dialogue_edit,qt_cut_playback,cut_projects as cuts,transcript_library as lib,test_cut_projects
        from PySide6.QtWidgets import QSpinBox,QTableWidget
        f = test_cut_projects.CutProjects()
        f.setUp()
        self.addCleanup(f.doCleanups)
        state = f.state
        rev = cuts.save(self.w.directory,'Story',state)
        parts = lib.assembly(state)
        source = lib.key(lib.Sequence(state.bundle,parts).rows,None)
        cues = [[0,600,'Take two.'],[800,2000,'Mix the resin.'],[2300,3500,'Welcome back.']]
        lib.save(self.w.directory,rev,source,'en',0,cues,['Host']*3,None)
        p = qt_cut_playback.Preview(self.w,self.w,state.bundle,parts,0)
        p.transcript.bind(rev)
        p.open()
        editor = qt_dialogue_edit.editor(p.transcript)
        self.button('Add line',editor).click()
        sequence = editor.findChildren(QTableWidget)[1]
        self.button('Assemble story…',editor).click()
        self.app.processEvents()
        box = self.app.activeModalWidget()
        box.findChild(QSpinBox).setValue(3)
        self.assertFalse(self.button('Use draft',box).isEnabled())
        self.button('Rebuild draft',box).click()
        self.button('Preview story',box).click()
        self.app.processEvents()
        preview = self.app.activeModalWidget()
        self.assertEqual(preview.seq.duration,2400,self.errors)
        self.assertEqual(preview.transcript.cues[0][-1],'Welcome back.')
        preview.reject()
        self.button('Use draft',box).click()
        self.assertEqual(sequence.rowCount(),2)
        self.button('Undo',editor).click()
        self.assertEqual(sequence.item(0,0).text(),'Take two.')
        editor.reject()
        p.reject()
        self.app.processEvents()

    def test_dialogue_broll(self):
        import qt_broll,qt_cut_playback,cut_projects as cuts,transcript_library as lib,test_cut_projects
        import test_cut_broll
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        state = fixture.state
        state.edits[0] = state.cache[0].window.clips[0]
        rev = cuts.save(self.w.directory,'Interview',state)
        parts = lib.assembly(state)
        source = lib.key(lib.Sequence(state.bundle,parts).rows,None)
        record = lib.save(self.w.directory,rev,source,'en',0,[[100,2500,'Helmet reveal.']],['Host'],None)
        path = fixture.root/'Shots'/'detail.mp4'
        path.parent.mkdir()
        path.write_bytes(b'example')
        test_cut_broll.index(self.w.directory,path,'helmet')
        p = qt_cut_playback.Preview(self.w,self.w,state.bundle,parts,0)
        p.transcript.bind(rev)
        p.open()
        import dialogue_edit
        edit = dialogue_edit.assemble(parts,record,[0])
        prefs = {}
        box = qt_broll.review(self.w,p,state,edit,prefs,p.status)
        self.assertIsNotNone(box,self.errors)
        self.button('Clear checks',box).click()
        self.assertFalse(self.button('Apply B-roll',box).isEnabled())
        self.button('Check all',box).click()
        self.button('Preview inserts',box).click()
        self.app.processEvents()
        viewer = self.app.activeModalWidget()
        self.assertEqual(viewer.seq.rows[0]['label'],'B-roll',self.errors)
        self.assertNotEqual(viewer.audio_seq.rows[0]['label'],'B-roll')
        viewer.reject()
        self.button('Apply B-roll',box).click()
        self.assertEqual(len(prefs['broll']['items']),1)
        p.reject()
        self.app.processEvents()

    def test_dialogue_transitions(self):
        import qt_dialogue_cleanup,qt_cut_playback,cut_projects as cuts,transcript_library as lib,test_cut_projects
        from test_dialogue_cleanup import example
        from PySide6.QtWidgets import QComboBox
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        state = fixture.state
        rev = cuts.save(self.w.directory,'Interview',state)
        parts = lib.assembly(state)
        source = lib.key(lib.Sequence(state.bundle,parts).rows,None)
        record,timing = example()
        lib.save(self.w.directory,rev,source,'en',0,record.cues,record.speakers,None,timing)
        p = qt_cut_playback.Preview(self.w,self.w,state.bundle,parts,0)
        p.transcript.bind(rev)
        p.open()
        box = qt_dialogue_cleanup.review(p.transcript)
        self.button('Check silence',box).click()
        self.button('Smooth cuts…',box).click()
        self.app.processEvents()
        review = self.app.activeModalWidget()
        review.findChild(QComboBox).setCurrentText('16 ms')
        self.button('Apply transitions',review).click()
        self.button('Preview cleanup',box).click()
        self.app.processEvents()
        viewer = self.app.activeModalWidget()
        self.assertEqual(viewer.fades,[(1260,8)],self.errors)
        self.assertEqual(viewer.seq.duration,viewer.audio_seq.duration)
        self.assertTrue(self.button('Export WAV…',viewer).isVisible())
        viewer.reject()
        box.reject()
        p.reject()
        self.app.processEvents()

    def test_dialogue_cleanup(self):
        import qt_dialogue_cleanup,qt_cut_playback,cut_projects as cuts,transcript_library as lib,test_cut_projects
        from test_dialogue_cleanup import example
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        state = fixture.state
        rev = cuts.save(self.w.directory,'Interview',state)
        parts = lib.assembly(state)
        source = lib.key(lib.Sequence(state.bundle,parts).rows,None)
        record,timing = example()
        t = lib.save(self.w.directory,rev,source,'en',0,record.cues,record.speakers,None,timing)
        p = qt_cut_playback.Preview(self.w,self.w,state.bundle,parts,0)
        p.transcript.bind(rev)
        p.open()
        box = qt_dialogue_cleanup.review(p.transcript)
        self.assertFalse(self.button('Save cleanup…',box).isEnabled())
        self.button('Check silence',box).click()
        with patch('qt_dialogue_cleanup.QInputDialog.getText',return_value=('Short',True)):
            self.button('Save cleanup…',box).click()
        self.button('Clear checks',box).click()
        with patch('qt_dialogue_cleanup.QInputDialog.getItem',side_effect=lambda *a:(a[3][0],True)):
            self.button('Saved cleanups…',box).click()
        self.button('Preview cleanup',box).click()
        self.app.processEvents()
        viewer = self.app.activeModalWidget()
        self.assertEqual(viewer.seq.duration,p.seq.duration-1080,self.errors)
        self.assertEqual(viewer.transcript.cues[1][0],1420)
        self.assertEqual(p.transcript.record,t)
        viewer.reject()
        box.reject()
        p.reject()
        self.app.processEvents()

    def test_dialogue_edit(self):
        import qt_dialogue_edit,qt_cut_playback,cut_projects as cuts,transcript_library as lib,test_cut_projects
        from PySide6.QtWidgets import QLineEdit
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        state = fixture.state
        rev = cuts.save(self.w.directory,'Interview',state)
        parts = lib.assembly(state)
        source = lib.key(lib.Sequence(state.bundle,parts).rows,None)
        t = lib.save(self.w.directory,rev,source,'en',0,[[0,600,'Slate'],[750,1500,'Camera two']],['','Guest'],None)
        p = qt_cut_playback.Preview(self.w,self.w,state.bundle,parts,0)
        p.transcript.bind(rev)
        p.open()
        box = qt_dialogue_edit.editor(p.transcript)
        box.findChild(QLineEdit).setText('camera')
        self.button('Add line',box).click()
        box.findChild(QLineEdit).clear()
        self.button('Add line',box).click()
        self.button('Remove line',box).click()
        self.button('Undo',box).click()
        with patch('qt_dialogue_edit.QInputDialog.getText',return_value=('Edit',True)):
            self.button('Save edit…',box).click()
        self.button('Preview edit',box).click()
        self.app.processEvents()
        viewer = self.app.activeModalWidget()
        self.assertEqual(viewer.transcript.cues,[[0,750,'Camera two'],[750,1350,'Slate']],self.errors)
        self.assertEqual(viewer.transcript.speakers,['Guest',''])
        self.assertEqual(p.transcript.record,t)
        viewer.reject()
        box.reject()
        p.reject()
        self.app.processEvents()

    def test_speaker_review(self):
        import qt_speakers
        from types import SimpleNamespace as Obj
        import qt_cut_playback,test_cut_playback
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        bundle,parts = test_cut_playback.example(Path(temp.name))
        preview = qt_cut_playback.Preview(self.w,self.w,bundle,parts,1)
        preview.open()
        panel = preview.transcript
        panel.replace([[0,250,'One'],[250,600,'Two'],[600,900,'Three']],0,['','Existing',''])
        panel.record = Obj(language='en',missing=0)
        result = dict(groups=[1,1,None],vectors=[[1,0],[1,0],None])
        with patch.object(panel,'persist') as save:
            box = qt_speakers.review(panel,result)
            self.button('Check group',box).click()
            self.button('Cancel',box).click()
            save.assert_not_called()
            box = qt_speakers.review(panel,result)
            with patch('qt_speakers.QInputDialog.getText',return_value=('Host',True)):
                self.button('Name group…',box).click()
            self.button('Check group',box).click()
            self.button('Apply checked labels',box).click()
            save.assert_called_once_with(panel.cues,['Host','Existing',''],'en',0)
        preview.reject()

    def test_dialogue_library(self):
        import qt_cut_projects,cut_projects as cuts,transcript_library as lib,test_cut_projects
        from PySide6.QtWidgets import QLineEdit
        fixture = test_cut_projects.CutProjects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        state = fixture.state
        rev = cuts.save(self.w.directory,'Shoot',state)
        source = lib.key(lib.Sequence(state.bundle,lib.assembly(state)).rows,None)
        lib.save(self.w.directory,rev,source,'en',0,[[0,600,'Slate'],[750,1500,'Camera two']],['','Guest'],None)
        box = qt_cut_projects.dialogue(self.w,self.w)
        box.findChildren(QLineEdit)[0].setText('camera')
        self.button('Search',box).click()
        self.button('Open at time',box).click()
        self.app.processEvents()
        preview = self.app.activeModalWidget()
        self.assertEqual(preview.objectName(),'cutPlayback',self.errors)
        self.assertEqual(preview.pos,750)
        panel = preview.transcript
        with patch('qt_transcript.QInputDialog.getText',side_effect=[('Camera three',True),('Logan',True)]):
            panel.correct.click()
        self.assertEqual(len(lib.search(self.w.directory,'three','Logan')),1,self.errors)
        with patch('qt_transcript.QInputDialog.getItem',side_effect=lambda *a:(a[3][0],True)):
            panel.undo.click()
        self.assertEqual(len(lib.search(self.w.directory,'two','Guest')),1,self.errors)
        preview.reject()
        self.app.processEvents()
        self.app.activeModalWidget().reject()
        self.app.processEvents()
        box.reject()

    def test_cut_playback_preview(self):
        import qt_cut_playback,test_cut_playback
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        bundle,parts = test_cut_playback.example(Path(temp.name))
        box = qt_cut_playback.Preview(self.w,self.w,bundle,parts,1)
        box.open()
        def wait_frame():
            deadline = time.monotonic()+15
            while box.sent is not None and time.monotonic()<deadline:
                self.app.processEvents()
                time.sleep(.01)
            self.assertIsNone(box.sent)
        try:
            self.assertEqual(box.pos,200)
            panel = box.transcript
            panel.replace([(0,300,"Opening"),(500,800,"Camera Two")],0)
            panel.search.setText("camera two")
            self.assertTrue(panel.list.item(0).isHidden())
            self.assertFalse(panel.list.item(1).isHidden())
            panel.list.itemClicked.emit(panel.list.item(1))
            self.assertEqual(box.pos,500)
            import cut_mix
            changes = []
            box.changed = changes.append
            parts[0].clip.path.with_name("mix.wav").write_bytes(b"test reference")
            box.configure(dict(item=cut_mix.source(parts[0].clip.path.with_name("mix.wav")),master=0,camera=-61,offset=0))
            self.assertFalse(panel.cues)
            box.camera.setValue(-18)
            box.offset.setValue(-230)
            self.assertEqual(changes[-1]["offset"],-230)
            self.assertEqual(changes[-1]["camera"],-18)
            box.configure(dict(box.mix,ppm=123.5))
            self.assertTrue(box.reset.isEnabled())
            box.reset.click()
            self.assertEqual(changes[-1]["ppm"],0)
            box.profile.setCurrentText("Dialogue")
            self.assertEqual(changes[-1]["profile"],"Dialogue")
            saved = len(changes)
            box.bypass.click()
            self.assertEqual(box.preview_settings()["profile"],"Off")
            self.assertEqual(box.mix["profile"],"Dialogue")
            self.assertEqual(len(changes),saved)
            box.bypass.click()
            self.assertEqual(box.preview_settings()["profile"],"Dialogue")
            box.configure(None)
            self.assertIsNone(changes[-1])
            box.seek(510)
            box.seek(10)
            box.seek(610)
            wait_frame()
            self.assertEqual(box.shot,2)
            self.assertFalse(box.image.isNull(),box.status.text())
            box.slider.setValue(420)
            self.assertEqual(box.canvas.text(),'Manual gap')
            box.next.click()
            self.assertEqual(box.pos,500)
            box.play.click()
            self.assertTrue(box.timer.isActive())
            box.play.click()
            self.assertFalse(box.timer.isActive())
            box.seek(999)
            self.assertIn('angle',box.canvas.text())
            box.seek(0)
            wait_frame()
            self.assertFalse(box.image.isNull())
            box.seek(390)
            box.toggle()
            deadline = time.monotonic()+4
            while box.timer.isActive() and time.monotonic()<deadline:
                self.app.processEvents()
                time.sleep(.01)
            self.assertEqual(box.pos,1000)
            self.assertFalse(box.timer.isActive())
            box.toggle()
            self.assertEqual(box.pos,0)
        finally:
            box.reject()
        self.assertIsNone(box.decoder)
        self.assertIsNone(box.player)

    def test_angle_choices(self):
        import qt_shoot_alignment,test_camera_angles
        from PySide6.QtWidgets import QTableWidget
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None)
        self.addCleanup(temp.cleanup)
        bundle,data = test_camera_angles.fixture(Path(temp.name))
        qt_shoot_alignment.show(self.w,self.w,bundle,lambda:None)
        self.app.processEvents()
        timeline = self.app.activeModalWidget()
        self.button('Compare angles…',timeline).click()
        self.app.processEvents()
        box = self.app.activeModalWidget()
        with patch('qt_audio_review.install',return_value=True):
            self.button('Analyze page',box).click()
        self.app.processEvents()
        view,scores = box.findChildren(QTableWidget)
        self.assertEqual(view.item(0,0).text(),'Canon')
        scores.selectRow(1)
        self.button('Use selected angle',box).click()
        self.assertIn('DJI',view.item(0,3).text())
        self.button('Reset choice',box).click()
        self.assertEqual(view.item(0,3).text(),'Suggested')
        self.button('Rough cut…',box).click()
        self.app.processEvents()
        rough = self.app.activeModalWidget()
        self.assertEqual(rough.objectName(),'roughCut')
        from PySide6.QtWidgets import QComboBox
        choice = rough.findChildren(QComboBox)[0]
        choice.setCurrentIndex(2)
        self.button('Apply choice',rough).click()
        self.assertFalse(self.button('Export rough cut…',rough).isEnabled())
        choice.setCurrentIndex(1)
        self.button('Apply choice',rough).click()
        self.assertEqual(rough.findChild(QTableWidget).item(0,0).text(),'DJI')
        self.button('Reset window',rough).click()
        self.assertEqual(rough.findChild(QTableWidget).item(0,0).text(),'Canon')
        out = Path(temp.name)/'test.xml'
        with patch('qt_audio_review.install',return_value=True),patch('qt_rough_cut.QFileDialog.getSaveFileName',return_value=(str(out),'')):
            self.button('Export rough cut…',rough).click()
        self.assertTrue(out.exists(),self.errors)
        from PySide6.QtWidgets import QMessageBox,QSpinBox
        import cut_projects as cuts
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Cancel):
            rough.reject()
            self.assertTrue(rough.isVisible())
        with patch('qt_rough_cut.QInputDialog.getText',return_value=('Intro',True)):
            self.button('Save revision',rough).click()
        self.assertEqual(len(cuts.history(self.w.directory)),1,self.errors)
        rough.findChild(QSpinBox).setValue(8)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Save):
            rough.reject()
        box.reject()
        timeline.reject()
        self.app.processEvents()
        self.button('Production studio').click()
        self.app.processEvents()
        browser = self.app.activeModalWidget()
        history = browser.findChildren(QTableWidget)[1]
        self.assertEqual(history.rowCount(),2,self.errors)
        history.selectRow(1)
        with patch.object(self.w,'confirm',return_value=True):
            self.button('Restore as new revision…',browser).click()
        self.app.processEvents()
        editor = self.app.activeModalWidget()
        self.assertEqual(editor.findChild(QSpinBox).value(),3)
        self.assertEqual([r.parent for r in cuts.history(self.w.directory)],[1,1,0])
        editor.reject()
        browser.reject()

    def test_shoot_drift_review(self):
        import camera_clock,qt_calibration,cross_camera
        import test_incoming_shoots as fixture
        from PySide6.QtWidgets import QTableWidget
        sample = fixture.Incoming()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        target = next(g for g in sample.groups if g.camera.startswith('DJI'))
        start = cross_camera.spans(cross_camera.times(target),True)[0][0]
        pairs = tuple((start+600*i,-60-i*.3) for i in range(5))
        model = camera_clock.fit_drift(pairs,True)
        result = camera_clock.Result(None,'High',(),model,pairs)
        with patch.object(self.w,'directory',sample.f.root):
            qt_calibration.show(self.w,sample.group,sample.groups,0,False,result=result)
            self.app.processEvents()
            box = self.app.activeModalWidget()
            self.assertFalse(self.button('Save correction…',box).isEnabled())
            self.button('Apply to this shoot',box).click()
            self.wait()
            self.app.processEvents()
            box = self.app.activeModalWidget()
            view = box.findChild(QTableWidget)
            self.assertIn(model.caption,view.item(0,4).text())
            align = self.button('Align timeline…',box)
            self.assertFalse(align.isEnabled())
            view.item(0,0).setCheckState(q.Qt.Checked)
            align.click()
            self.app.processEvents()
            review = self.app.activeModalWidget()
            self.assertEqual(review.objectName(),'shootAlignment')
            from PySide6.QtWidgets import QComboBox
            from qt_shoot_alignment import Tracks
            tracks = review.findChild(Tracks)
            tracks.pick(next(c for c in tracks.data.clips if c.track==1))
            self.assertEqual(tracks.selected.adjustment,-60000)
            self.button('Zoom to selection',review).click()
            self.assertLess(tracks.last-tracks.first,5000)
            self.button('Fit all',review).click()
            self.assertGreater(tracks.last-tracks.first,5000)
            review.findChild(QComboBox).setCurrentText('Gap')
            self.assertEqual(tracks.selected.kind,'Gap')
            self.button('Back to comparison',review).click()
            self.app.processEvents()
            self.assertTrue(align.isEnabled())
            align.click()
            self.app.processEvents()
            self.button('Plan combined shoot…',self.app.activeModalWidget()).click()
            self.app.processEvents()
            desk = self.app.activeModalWidget()
            self.assertFalse(desk.view.cellWidget(1,2).isEnabled())
            desk.set_target(0,sample.f.parents[0])
            desk.preview()
            self.wait()
            self.assertIn('drift -60.000 s',desk.plan.ingest.review())
            self.assertFalse(camera_clock.load(sample.f.root))
            desk.reject()

    def test_cross_camera_approval(self):
        import test_incoming_shoots as fixture
        from PySide6.QtWidgets import QTableWidget
        sample = fixture.Incoming()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        with patch.object(self.w,'directory',sample.f.root):
            self.button('Incoming shoots…').click()
            self.wait()
            self.app.processEvents()
            box = self.app.activeModalWidget()
            box.findChildren(QTableWidget)[0].selectRow(sample.groups.index(sample.group))
            self.button('Compare cameras…',box).click()
            self.wait()
            self.app.processEvents()
            box = self.app.activeModalWidget()
            self.assertEqual(box.objectName(),'crossCamera')
            import camera_clock
            self.button('Calibrate clocks…',box).click()
            self.app.processEvents()
            box = self.app.activeModalWidget()
            self.assertEqual(box.objectName(),'cameraCalibration')
            result = camera_clock.Result(-60,'Medium',())
            with patch.object(camera_clock,'calibrate',return_value=result),patch('qt_audio_review.install',return_value=True):
                self.button('Analyze audio',box).click()
                self.wait()
                self.app.processEvents()
            box = self.app.activeModalWidget()
            self.assertFalse(self.button('Save correction…',box).isEnabled())
            self.button('Use once',box).click()
            self.wait()
            self.app.processEvents()
            box = self.app.activeModalWidget()
            self.assertFalse(camera_clock.load(sample.f.root))
            run = self.button('Plan combined shoot…',box)
            self.assertFalse(run.isEnabled())
            table = box.findChild(QTableWidget)
            self.assertEqual(table.rowCount(),1)
            table.item(0,0).setCheckState(q.Qt.Checked)
            run.click()
            self.app.processEvents()
            desk = self.app.activeModalWidget()
            self.assertEqual(len(desk.sources),2)
            self.assertEqual(desk.sources[1].seconds,-60)
            desk.set_target(0,sample.f.parents[0])
            desk.preview()
            self.wait()
            self.assertEqual(len(desk.plan.ingest.copies),3)
            with patch.object(self.w,'review_text',return_value=False): desk.review()
            self.assertFalse(any(sample.f.parents[0].iterdir()))
            desk.reject()

    def test_incoming_shoot_preview_and_decline(self):
        import test_incoming_shoots as fixture
        from PySide6.QtWidgets import QTableWidget
        sample = fixture.Incoming()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        with patch.object(self.w,'directory',sample.f.root):
            self.button('Incoming shoots…').click()
            self.wait()
            self.app.processEvents()
            box = self.app.activeModalWidget()
            self.assertEqual(box.objectName(),'incomingShoots')
            view = box.findChildren(QTableWidget)[0]
            self.assertEqual(view.rowCount(),4)
            view.selectRow(sample.groups.index(sample.group))
            self.button('Plan selected shoot…',box).click()
            self.app.processEvents()
            desk = self.app.activeModalWidget()
            self.assertEqual(desk.name.text(),sample.group.title)
            self.assertEqual(desk.recipe.currentData().layout,'Convention')
            self.assertEqual(len(desk.sources),1)
            desk.set_target(0,sample.f.parents[0])
            desk.preview()
            self.wait()
            self.assertEqual(len(desk.plan.ingest.copies),2)
            with patch.object(self.w,'review_text',return_value=False): desk.review()
            self.assertFalse(any(sample.f.parents[0].iterdir()))
            desk.reject()

    def test_ingest_approval_and_verified_progress(self):
        import test_camera_import
        f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.w.devices.poll()
        desk = q.qt_ingest.Center(self.w)
        self.addCleanup(desk.reject)
        desk.show()
        desk.name.setText('LA COMIC CON')
        desk.view.item(0,0).setCheckState(q.Qt.Checked)
        self.assertEqual(desk.recipe.currentText(),'Photography')
        for i,parent in enumerate(f.parents): desk.set_target(i,parent)
        desk.preview()
        self.wait()
        self.assertTrue(desk.review_button.isEnabled())
        desk.name.setText('Shoot')
        self.assertFalse(desk.review_button.isEnabled())
        desk.preview()
        self.wait()
        with patch.object(self.w,'review_text',return_value=False): desk.review()
        self.assertFalse(any(f.parents[0].iterdir()))
        with patch.object(self.w,'review_text',return_value=True): desk.review()
        self.wait()
        self.assertEqual(desk.meter.done,(2,2*len(f.jpg)))
        self.assertIn('Workflow complete',desk.summary.text())
        self.assertTrue(all(any(p.iterdir()) for p in f.parents))
        self.assertEqual(f.photo.read_bytes(),f.jpg)

    def test_device_review_prefills_without_import(self):
        import test_camera_import
        from PySide6.QtWidgets import QSpinBox
        f = test_camera_import.Camera()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.w.devices.poll()
        self.w.live_update()
        results = []
        def setup():
            box = self.app.activeModalWidget()
            try:
                box.findChild(q.QLineEdit).setText('R50')
                box.findChild(QSpinBox).setValue(12)
                self.button('Remember card',box).click()
                q.QTimer.singleShot(0,preview)
                self.button('Review import…',box).click()
            except Exception as exc:
                self.errors.append(str(exc))
                box.reject()
        def preview():
            box = self.app.activeModalWidget()
            try:
                table = box.findChild(q.QTableWidget)
                results.append((table.item(0,0).checkState(),table.cellWidget(0,1).text(),
                                table.cellWidget(0,2).value(),self.button('Workflow · Photography',box).text()))
            finally:
                box.reject()
        q.QTimer.singleShot(0,setup)
        self.w.devices_button.click()
        self.assertFalse(self.errors)
        self.assertEqual(results,[(q.Qt.Checked,'R50',12,'Workflow · Photography')])
        self.assertIsNone(self.w.worker)
        self.assertEqual(f.photo.read_bytes(),f.jpg)

    def test_camera_import_requires_confirmation(self):
        import qt_camera
        import camera_import
        src = self.root/'Camera'
        src.mkdir()
        (src/'shot.jpg').write_bytes(b'photo')
        dest = self.root/'Edits'
        dest.mkdir()
        def preview():
            dialog = self.app.activeModalWidget()
            self.button('Add camera folder…',dialog).click()
            title = next(e for e in dialog.findChildren(qt_camera.QLineEdit) if e.placeholderText().startswith('Shoot name'))
            title.setText('Demo')
            self.button('Primary folder…',dialog).click()
            self.button('Preview import',dialog).click()
            if dialog.isVisible(): dialog.reject()
        with patch.object(qt_camera.QFileDialog,'getExistingDirectory',side_effect=[str(src),str(dest)]),patch.object(self.w,'review_text',return_value=False) as review:
            q.QTimer.singleShot(0,preview)
            qt_camera.configure(self.w,[])
            self.wait()
            self.assertIn('Camera_Undated_shot.jpg',review.call_args.args[1])
            self.assertFalse((dest/'Demo').exists())
            self.assertTrue((src/'shot.jpg').exists())

    def test_template_controls(self):
        import qt_tools
        import production_templates as layouts
        box,body = self.w.dialog('Templates')
        name = qt_tools.field(body,'Name','Demo')
        picker = self.w.template_picker(body,name)
        picker.setCurrentText('VFX')
        self.assertFalse(self.button('Remove',box).isEnabled())
        def save():
            editor = self.app.activeModalWidget()
            self.button('Save template',editor).click()
            if editor.isVisible(): editor.reject()
        qt_tools.QTimer.singleShot(0,save)
        self.button('Save as…',box).click()
        self.assertEqual(picker.currentText(),'VFX copy')
        self.assertTrue(self.button('Edit',box).isEnabled())
        self.assertEqual(layouts.load(self.folder)[-1],picker.currentData())
        with patch.object(self.w,'confirm',return_value=True):
            self.button('Remove',box).click()
        self.assertEqual(picker.currentData(),layouts.DEFAULT)
        self.assertEqual(tuple(layouts.load(self.folder)),layouts.PRESETS)
        box.close()

    def test_shoot_preview_requires_approval(self):
        import media_ratings
        import qt_tools
        path = self.root/'frame.jpg'
        path.write_bytes(b'photo')
        parent = self.root/'Projects'
        parent.mkdir()
        source = self.root/'Card'
        source.mkdir()
        path = path.rename(source/'frame.jpg')
        r = q.fs.Row(path,self.root,q.fs.stamp(path),'Photos','test',volume=q.volumes.key(path)[0])
        media_ratings.save(self.folder,r,flag='Pick')
        def choose():
            dialog = self.app.activeModalWidget()
            self.button('Choose folder…',dialog).click()
            self.button('Preview shoot',dialog).click()
            if dialog.isVisible(): dialog.reject()
        with patch.object(qt_tools.QFileDialog,'getExistingDirectory',return_value=str(parent)),patch.object(self.w,'review_text',return_value=False) as review:
            qt_tools.QTimer.singleShot(0,choose)
            self.w.organize_shoot([r],'Studio')
            self.wait()
            self.assertIn('frame.jpg',review.call_args.args[1])
            self.assertFalse((parent/'Studio').exists())
            self.assertFalse(r.checked)
            self.assertTrue(path.exists())

    def test_reject_review_requires_confirmation(self):
        import qt_media
        from PySide6.QtWidgets import QTableWidget
        from types import SimpleNamespace
        path = self.root/'test.jpg'
        path.write_bytes(b'test')
        r = q.fs.Row(path,self.root,q.fs.stamp(path),'Photos','test',checked=True,volume=q.volumes.key(path)[0])
        with patch.object(qt_media.Browser,'pump',lambda self:None):
            box = qt_media.Browser(self.w,[r])
        box.mark(flag='Reject')
        seen = []
        def select():
            dialog = self.app.activeModalWidget()
            try:
                view = dialog.findChild(QTableWidget)
                move = self.button('Review quarantine…',dialog)
                seen.append((view.rowCount(),move.isEnabled()))
                view.selectRow(0)
                move.click()
            finally: dialog.close()
        qt_media.QTimer.singleShot(0,select)
        box.review()
        self.assertEqual(seen,[(1,False)])
        self.assertEqual(box.quarantine_rows,(r,))
        with patch.object(self.w,'review_text',return_value=False) as confirm,patch.object(self.w,'job') as job:
            qt_media.confirm_move(self.w,(r,),[SimpleNamespace(path=path)])
            self.assertIn(str(path),confirm.call_args.args[1])
            job.assert_not_called()
        self.assertTrue(r.checked and path.exists())
        box.stop()
        box.close()

    def test_media_browser_filter_order_and_consent(self):
        from test_import_sessions import sample
        import qt_media
        rows=[sample('z.jpg','2026-12-28 12:00:00'),sample('a.jpg','2026-12-28 14:00:00'),
              sample('undated.jpg','',status='Missing'),sample('other.pdf','')]
        self.assertEqual(qt_media.prepare(rows[::-1],False,str,None),rows[:3])
        self.w.staged=rows,(),'test'
        self.w.preview()
        self.w.content.findChild(q.QLineEdit).setText('z.jpg')
        with patch.object(qt_media,'browse') as browse:
            self.button('Media browser').click()
            self.assertEqual(browse.call_args.args[1],[rows[0]])
        with patch.object(qt_media,'installed',return_value=False),patch.object(self.w,'confirm',return_value=False),patch.object(self.w,'job') as job:
            self.button('Media browser').click()
            job.assert_not_called()
        self.assertTrue(all(r.checked for r in rows))

    def test_media_cache_selection(self):
        import qt_cache,media_cache
        from PySide6.QtWidgets import QDialog,QTableWidget,QPushButton
        def inspect(box):
            view = box.findChild(QTableWidget)
            buttons = {btn.text():btn for btn in box.findChildren(QPushButton)}
            view.selectRow(0)
            self.assertTrue(buttons['Hold…'].isEnabled())
            self.assertFalse(buttons['Purge…'].isEnabled())
            view.selectRow(1)
            self.assertFalse(buttons['Hold…'].isEnabled())
            self.assertFalse(buttons['Purge…'].isEnabled())
            view.selectRow(2)
            self.assertTrue(buttons['Restore…'].isEnabled())
            self.assertTrue(buttons['Purge…'].isEnabled())
        with patch.object(QDialog,'exec',inspect):
            qt_cache.review(self.w,[media_cache.Entry(self.root/'A.mov','one','Unlinked',400),
                media_cache.Entry(self.root/'B.mov','two','Protected',500),
                media_cache.Entry(self.root/'C.mov','two','Held',500,receipt='r',digest='d',held=True)])

    def test_production_dashboard(self):
        from PySide6.QtWidgets import QDialog,QTableWidget,QLineEdit,QComboBox,QTabBar,QPlainTextEdit,QPushButton
        from test_production_projects import Projects
        import production_projects as projects
        fixture = Projects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        projects.save(self.folder,'Session one',fixture.data)
        projects.save(self.folder,'Session two',fixture.data)
        seen = []
        def inspect(dialog):
            table = dialog.findChild(QTableWidget)
            self.assertEqual(table.rowCount(),2)
            search = dialog.findChild(QLineEdit)
            search.setText('one')
            self.assertEqual(table.rowCount(),1)
            self.assertEqual(table.item(0,0).text(),'Session one')
            dialog.findChild(QTabBar).setCurrentIndex(2)
            self.assertIn('No tracked archive',dialog.findChild(QPlainTextEdit).toPlainText())
            dialog.findChild(QComboBox).setCurrentText('Media issues')
            self.assertEqual(table.rowCount(),0)
            self.assertFalse(next(b for b in dialog.findChildren(QPushButton) if b.text()=='Open revision').isEnabled())
            seen.append(True)
        with patch.object(QDialog,'exec',inspect):
            self.w.production_button.click()
            self.wait()
        self.assertTrue(seen)

    def test_offline_projects(self):
        import qt_projects,production_projects as projects
        from PySide6.QtWidgets import QDialog,QPlainTextEdit,QPushButton,QLineEdit
        from test_production_projects import Projects
        fixture = Projects()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        projects.save(self.folder,'Shoot',fixture.data)
        def inspect(dialog):
            button = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Open revision')
            self.assertFalse(button.isEnabled())
            buttons = {b.text():b for b in dialog.findChildren(QPushButton)}
            self.assertFalse(buttons["Archive revision…"].isEnabled())
            self.assertTrue(buttons["Check and recover…"].isEnabled())
            self.assertTrue(buttons["Backups…"].isEnabled())
            self.assertTrue(buttons["Restore archive…"].isEnabled())
            self.assertTrue(buttons["Verify archive…"].isEnabled())
            self.assertIn('Reconnect',dialog.findChild(QPlainTextEdit).toPlainText())
            search = dialog.findChild(QLineEdit)
            search.setText('other')
            self.assertIn('No matching',dialog.findChild(QPlainTextEdit).toPlainText())
            search.clear()
            self.assertFalse(button.isEnabled())
        with patch('volumes.online',return_value={}),patch.object(QDialog,'exec',inspect):
            qt_projects.show(self.w)

    def test_production_timeline(self):
        import qt_multicam,qt_footage,qt_media,volumes,json,wave
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import numpy as np
        from test_audio_review import make_clip
        rng = np.random.default_rng(432)
        signal = rng.integers(-12000,12000,144000,dtype=np.int16)
        items = []
        for name in ('A.mov','B.mov','Mic.wav','Quiet.wav'):
            path = self.root/name
            if name.endswith('.mov'):
                make_clip(path,signal=signal if not items else np.roll(signal,24000))
            else:
                with wave.open(str(path),'wb') as f:
                    f.setparams((1,2,48000,0,'NONE','NONE'))
                    f.writeframes(signal[12000:].tobytes() if name=='Mic.wav' else bytes(288000))
            uid,rel = volumes.key(path)
            items.append(dict(uid=uid,rel=rel,signature=json.dumps(q.fs.stamp(path))))
        import footage,production_projects as projects
        footage.ranges(self.folder,items[1],3000,add=(100,650))
        browser = qt_footage.Browser(self.w,[dict(item=i) for i in items[:2]])
        box = qt_multicam.Production(browser,items)
        def wait():
            deadline = time.monotonic()+40
            while not box.rows or box.busy or box.matcher:
                self.app.processEvents()
                self.assertIsNotNone(box.decoder,box.status.text())
                self.assertLess(time.monotonic(),deadline,box.status.text())
                time.sleep(.01)
        try:
            box.show()
            wait()
            box.match()
            wait()
            self.assertEqual(box.groups,[[[0,0],[1,-500],[2,250]],[[3,0]]],box.status.text())
            self.assertEqual((box.origin,box.end),(-500,3000))
            box.seek(0)
            wait()
            self.assertIn('Outside',box.panes[0].text())
            self.assertFalse(box.panes[1].pixmap().isNull())
            box.seek(1000)
            wait()
            self.assertIn('00:00.250',box.panes[2].text())
            box.copy()
            self.assertIn('\t-500\t0\t3000',self.app.clipboard().text())
            box.track.setCurrentIndex(1)
            box.shift.setValue(-300)
            wait()
            self.assertEqual(box.origin,-300)
            import qt_proxies
            batch = qt_proxies.Batch(box,items[:1])
            batch.show()
            batch.profile.setCurrentIndex(1)
            with patch('qt_proxies.QFileDialog.getExistingDirectory',return_value=str(self.root)):
                batch.run()
            deadline = time.monotonic()+45
            while batch.proc:
                self.app.processEvents()
                self.assertLess(time.monotonic(),deadline)
                time.sleep(.01)
            batch.close()
            self.assertIn(0,batch.links,batch.list.item(0).text())
            with patch('qt_proxies.show',return_value=batch.links):
                box.proxy_btn.click()
            wait()
            self.assertIn('Proxy',box.badges[0].text())
            with patch('qt_multicam.QInputDialog.getText',return_value=('Pocket 3',True)):
                box.rename_btn.click()
            box.seek(1250)
            wait()
            with patch('qt_multicam.QInputDialog.getText',return_value=('Workshop',True)):
                box.save_btn.click()
            revision,name,_ = projects.history(self.folder)[0]
            box.close()
            footage.ranges(self.folder,items[1],3000,remove=(100,650))
            data = projects.load(self.folder,revision)
            box = qt_multicam.Production(self.w,data['items'],snapshot=data,name=name)
            box.show()
            wait()
            self.assertEqual(box.labels[1],'Pocket 3')
            self.assertEqual(box.pos,1250)
            box.use_proxy.click()
            wait()
            self.assertNotIn('Proxy',box.badges[0].text())
            box.use_proxy.click()
            wait()
            self.assertIn("Proxy",box.badges[0].text())
            self.assertEqual(box.track.currentIndex(),1)
            self.assertEqual(box.shift.value(),-300)
            self.assertEqual(len(box.groups),2)
            self.assertTrue(box.waves[0])
            self.assertFalse(box.clock.isActive())
            self.assertEqual(box.listen.currentIndex(),0)
            self.assertEqual(box.marks.count(),2)
            from xml.etree import ElementTree as ET
            from PySide6.QtWidgets import QDialog,QComboBox
            for choice,ext in enumerate(('.xml','.fcpxml')):
                output = self.root/('Workshop'+ext)
                def accept(dialog):
                    dialog.findChildren(QComboBox)[0].setCurrentIndex(choice)
                    return QDialog.Accepted
                with patch.object(QDialog,'exec',accept),patch('qt_nle_export.QFileDialog.getSaveFileName',
                        return_value=(str(output),'')):
                    box.export_btn.click()
                self.assertFalse(self.errors)
                xml = ET.parse(output).getroot()
                self.assertEqual(len(xml.findall('.//marker')),1)
                self.assertIn('Pocket 3',output.read_text(encoding='utf8'))
                self.assertNotIn('Quiet.wav',output.read_text(encoding='utf8'))
            box.jump(1)
            wait()
            self.assertEqual(box.pos,100)
            box.seek(3200)
            wait()
            self.assertIn('Outside',box.panes[1].text())
            box.toggle()
            deadline = time.monotonic()+5
            while box.clock.isActive():
                self.app.processEvents()
                self.assertLess(time.monotonic(),deadline)
            self.assertEqual(box.pos,3300)
            box.group.setCurrentIndex(1)
            wait()
            self.assertEqual(box.rows,[[3,0]])
            box.match()
            box.match()
            self.assertIsNone(box.matcher)
            self.assertEqual(box.rows,[[3,0]])
            box.restore()
            wait()
            self.assertEqual(len(box.rows),4)
            with patch.object(self.w,'confirm',return_value=False):
                box.close()
                self.assertTrue(box.isVisible())
        finally:
            with patch.object(self.w,'confirm',return_value=True):
                box.close()
            browser.stop()
            browser.close()
        self.assertIsNone(box.decoder)

    def test_camera_and_mic_sync(self):
        import qt_catalog,qt_footage as ft,qt_media,wave
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import numpy as np
        from test_audio_review import make_clip
        folder = self.root/'Cameras'
        folder.mkdir()
        rng = np.random.default_rng(431)
        samples = rng.integers(-12000,12000,144000,dtype=np.int16)
        make_clip(folder/'A.mov',signal=samples)
        make_clip(folder/'B.mov',signal=np.roll(samples,24000))
        mic = folder/'Recorder.wav'
        with wave.open(str(mic),'wb') as f:
            f.setparams((1,2,48000,0,'NONE','NONE'))
            f.writeframes(samples[12000:].tobytes())
        qt_catalog.build(self.folder,folder,False,False,str,None)
        items = qt_catalog.catalog.search(self.folder,kind='Video')[2]
        box = ft.Browser(self.w,[dict(item=i) for i in sorted(items,key=lambda i:i['rel'])])
        audio = box.audio
        def wait():
            end = time.monotonic()+30
            while box.busy or audio.scan:
                self.app.processEvents()
                time.sleep(.01)
                self.assertLess(time.monotonic(),end)
        try:
            box.show()
            box.b.setCurrentIndex(2)
            wait()
            audio.sync_btn.click()
            wait()
            self.assertEqual(audio.offset,500,audio.summary.text())
            self.assertIn('00:00.500',box.status.text())
            audio.button.click()
            wait()
            self.assertEqual(audio.results[1]['duration'],2500)
            with patch('qt_audio_review.QFileDialog.getOpenFileName',return_value=(str(mic),'')):
                audio.add_wave()
            wait()
            self.assertEqual(audio.offset,0)
            audio.sync_btn.click()
            wait()
            self.assertEqual(audio.offset,-250,audio.summary.text())
            self.assertIn('Outside B',box.status.text())
            audio.copy_btn.click()
            self.assertIn('Place B relative to A (ms)\t+250',self.app.clipboard().text())
            box.seek(1000)
            wait()
            self.assertIn('00:00.750',box.status.text())
            audio.shift.setValue(-100)
            wait()
            self.assertEqual(audio.offset,-100)
            audio.sync_btn.click()
            box.b.setCurrentIndex(0)
            wait()
            self.assertIsNone(audio.scan)
            self.assertEqual(audio.offset,0)
        finally:
            box.close()

    def test_audio_waveform_browser(self):
        import qt_media,qt_catalog,qt_footage as ft
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        from test_audio_review import make_clip
        folder = self.root/'Clips'
        folder.mkdir()
        for i in range(2):
            make_clip(folder/f'Take{i}.mov',32767 if i==0 else 12000)
        qt_catalog.build(self.folder,folder,False,False,str,None)
        items = qt_catalog.catalog.search(self.folder,kind='Video')[2]
        box = ft.Browser(self.w,[dict(item=item) for item in sorted(items,key=lambda i:i['rel'])])
        def wait():
            end = time.monotonic()+30
            while box.busy or box.clock.isActive() or box.audio.scan:
                self.app.processEvents()
                time.sleep(.01)
                self.assertLess(time.monotonic(),end)
        try:
            box.show()
            box.b.setCurrentIndex(2)
            wait()
            self.assertEqual(box.audio.source.currentIndex(),0)
            box.audio.button.click()
            wait()
            a,b = box.audio.results.values()
            self.assertEqual(a['quiet'],[[0,1000]])
            self.assertEqual(a['hot'],[[2000,3000]])
            self.assertEqual(b['hot_count'],0)
            self.assertGreater(a['rms'],b['rms'])
            box.audio.jump(1)
            wait()
            self.assertEqual(box.pos,2000)
            box.audio.button.click()
            box.b.setCurrentIndex(0)
            wait()
            self.assertFalse(box.audio.results)
            self.assertIsNone(box.audio.scan)
        finally:
            box.close()

    def test_cinematic_footage_browser(self):
        import qt_media,qt_catalog,qt_footage as ft,qt_video
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import av
        from PIL import Image
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt,QPoint
        folder = self.root/'Footage'
        folder.mkdir()
        for name,count in [('A',40),('B',20)]:
            with av.open(str(folder/(name+'.mp4')),'w') as out:
                stream = out.add_stream('mpeg4',rate=10)
                stream.width,stream.height = 160,120
                stream.pix_fmt = 'yuv420p'
                for i in range(count):
                    pic = Image.new('RGB',(160,120),'red' if i<10 else 'blue')
                    for packet in stream.encode(av.VideoFrame.from_image(pic)): out.mux(packet)
                for packet in stream.encode(): out.mux(packet)
        before = {p:p.read_bytes() for p in folder.iterdir()}
        qt_catalog.build(self.folder,folder,False,False,str,None)
        items = qt_catalog.catalog.search(self.folder,kind='Video')[2]
        clips = [dict(item=r) for r in items]
        def wait():
            deadline = time.monotonic()+35
            while box.busy or box.clock.isActive():
                self.app.processEvents()
                time.sleep(.01)
                self.assertLess(time.monotonic(),deadline)
            self.assertTrue(box.duration,box.status.text())
        box = ft.Browser(self.w,clips)
        try:
            box.show()
            wait()
            self.assertEqual(box.strip.count(),8)
            self.assertFalse(box.strip.item(7).icon().isNull())
            box.b.setCurrentIndex(2)
            wait()
            box.seek(3100)
            wait()
            self.assertIn('00:01.900',box.status.text())
            box.seek(200)
            wait()
            self.assertEqual(box.status.text().count('00:00.200'),2)
            QTest.keyClick(box,Qt.Key_I)
            box.seek(600)
            QTest.keyClick(box,Qt.Key_O)
            box.save.click()
            box.save.click()
            self.assertEqual(box.saved,[(200,600)])
            box.preview.click()
            wait()
            self.assertEqual(box.pos,600)
            from PySide6.QtGui import QMouseEvent
            from PySide6.QtCore import QPointF,QEvent
            pt = QPointF((box.timeline.width()-1)/2,16)
            self.app.sendEvent(box.timeline,QMouseEvent(QEvent.MouseMove,pt,pt,Qt.NoButton,Qt.NoButton,Qt.NoModifier))
            wait()
            self.assertIn('00:02.000',box.status.text())
            self.assertEqual(box.pos,600)
            self.app.sendEvent(box.timeline,QEvent(QEvent.Leave))
            wait()
            self.assertEqual(box.status.text().count('00:00.600'),2)
            QTest.mouseClick(box.timeline,Qt.LeftButton,pos=QPoint(box.timeline.width()//2,16))
            wait()
            self.assertAlmostEqual(box.pos,2000,delta=10)
        finally:
            box.close()
        self.assertIsNone(box.proc)
        result = qt_video.clip(items[0],str,None)
        box = ft.Browser(self.w,[dict(result,item=items[0])],at=1)
        try:
            box.show()
            wait()
            self.assertEqual(box.strip.count(),2)
            self.assertEqual(box.pos,1000)
            self.assertEqual(box.saved,[(200,600)])
            box.favorites.setCurrentIndex(1)
            box.recall(1)
            self.assertEqual(box.pos,200)
            box.remove.click()
            self.assertFalse(box.saved)
        finally:
            box.close()
        self.assertEqual(before,{p:p.read_bytes() for p in folder.iterdir()})
        self.assertFalse(self.errors)

    def test_favorite_range_guards(self):
        import footage,json
        path = self.root/'clip.mov'
        path.write_bytes(b'original')
        uid,rel = q.volumes.key(path)
        item = dict(uid=uid,rel=rel,signature=json.dumps(q.fs.stamp(path)))
        for pair in [(-1,500),(500,500),(501,500),(0,1001)]:
            with self.assertRaises(ValueError): footage.ranges(self.folder,item,1000,add=pair)
        self.assertEqual(footage.ranges(self.folder,item,1000,add=(10,990)),[(10,990)])
        with patch.object(q.volumes,'online',return_value={}):
            with self.assertRaises(ValueError): footage.ranges(self.folder,item,1000,remove=(10,990))
        path.write_bytes(b'replaced file')
        with self.assertRaises(ValueError): footage.ranges(self.folder,item,1000)
        updated = dict(item,signature=json.dumps(q.fs.stamp(path)))
        self.assertEqual(footage.ranges(self.folder,updated,1000),[])

    def test_watch_dashboard_and_idle_pass(self):
        import media_batch as batch,qt_batch,qt_video,visual_tags,test_scene_tags
        folder = self.root/'Imports'
        folder.mkdir()
        saved = batch.run(self.folder,batch.choose(folder),None,str,None,None,None)
        self.w.index_button.click()
        box = self.w.index_view
        try:
            button = self.button('Watch folder…',box)
            deadline = time.monotonic()+5
            while not button.isEnabled() and time.monotonic()<deadline:
                self.app.processEvents()
                time.sleep(.02)
            with patch.object(self.w,'confirm',return_value=True): button.click()
            self.assertTrue(batch.read(self.folder)['watch'])
        finally:
            box.reject()
        path = folder/'arrived.mp4'
        path.write_bytes(b'original')
        os.utime(path,(1600000000,1600000000))
        with patch.object(q.schedule,'idle_enough',return_value=False) as idle, \
             patch('workload_schedule.idle_enough',return_value=True),patch('workload_schedule.Sensors') as sensors, \
             patch.object(visual_tags,'PACKAGES',{}),patch.object(qt_batch.qt_media,'PACKAGES',{}), \
             patch.object(visual_tags,'prepare') as prepare,patch.object(qt_video,'clip',side_effect=test_scene_tags.decode), \
             patch.object(visual_tags,'Classifier',return_value=lambda _:['helmet']):
            sensors.return_value.read.return_value = {'CPU':12}
            self.w.check_schedule()
            self.assertIsNone(self.w.worker)
            idle.return_value = True
            with patch.object(q.volumes,'online',return_value={}):
                self.assertFalse(qt_batch.watch_if_ready(self.w))
            self.w.check_schedule()
            self.assertIsInstance(self.w.worker.stop.gate,batch.WatchGate)
            self.wait()
            result = batch.read(self.folder)
            self.assertEqual((result['new'],result['state']),(1,'complete'),result)
            self.assertFalse(prepare.call_args.kwargs['download'])
            self.assertFalse(qt_batch.watch_if_ready(self.w))
            self.assertEqual(path.read_bytes(),b'original')

    def test_watched_folders_dialog(self):
        import media_batch as batch,qt_watches
        from PySide6.QtWidgets import QComboBox,QTableWidget
        folder = self.root/'Incoming'
        folder.mkdir()
        self.w.index_button.click()
        self.button('Watched folders…',self.w.index_view).click()
        self.app.processEvents()
        box = self.app.activeModalWidget()
        self.assertEqual(box.objectName(),'watchFolders')
        with patch.object(self.w,'confirm',return_value=True),patch.object(qt_watches.QFileDialog,'getExistingDirectory',return_value=str(folder)):
            self.button('Add folder…',box).click()
            self.assertEqual(box.findChild(QTableWidget).rowCount(),1)
            level,period = box.findChildren(QComboBox)
            level.setCurrentText('High')
            period.setCurrentIndex(0)
            self.button('Save schedule',box).click()
            job, = batch.watches(self.folder)
            self.assertEqual((job['priority'],job['minutes']),('High',5))
            self.button('Pause watch',box).click()
            self.assertTrue(batch.watches(self.folder)[0]['paused'])
            self.button('Resume watch',box).click()
            self.assertFalse(batch.watches(self.folder)[0]['paused'])
            self.button('Remove…',box).click()
            self.assertEqual(batch.watches(self.folder),[])
            self.assertTrue(folder.exists())
            box.reject()

    def test_index_dashboard_live(self):
        from PySide6.QtWidgets import QLabel,QTableWidget
        import threading
        import media_batch,visual_tags,qt_video,test_semantic_video,test_scene_tags
        folder = self.root/'Takes'
        folder.mkdir()
        for i in range(5): (folder/f'clip{i}.mp4').write_bytes(b'test')
        job = media_batch.choose(folder)
        hold = threading.Event()
        entered = threading.Event()
        def decode(item,progress,cancel,**kwargs):
            if item['rel'].endswith('clip3.mp4'):
                entered.set()
                hold.wait(8)
            return test_scene_tags.decode(item,progress,cancel,**kwargs)
        def until(condition):
            end = time.monotonic()+7
            while not condition():
                self.app.processEvents()
                time.sleep(.02)
                self.assertLess(time.monotonic(),end)
        class Timed(media_batch.Pace):
            def finish(self,control):
                self.samples.append(10.0)
        with patch.object(media_batch,'Pace',Timed), \
             patch.object(self.w,'confirm',return_value=True),patch.object(visual_tags,'PACKAGES',{}), \
             patch.object(visual_tags,'prepare'),patch.object(qt_video,'clip',side_effect=decode), \
             patch.object(visual_tags,'Classifier',return_value=test_semantic_video.Model()):
            q.qt_batch.launch(self.w,job,None)
            try:
                until(entered.is_set)
                self.w.index_button.click()
                box = self.w.index_view
                table = box.findChild(QTableWidget)
                until(lambda:table.rowCount()==1)
                self.assertEqual(table.item(0,2).text(),'3 / 5')
                self.assertNotEqual(box.findChild(QLabel,'batchETA').text(),'—')
                self.button('Pause',box).click()
                until(lambda:box.findChild(QLabel,'batchState').text()=='Paused')
                self.assertEqual(box.findChild(QLabel,'batchETA').text(),'—')
                self.button('Resume',box).click()
            finally:
                hold.set()
                if self.w.worker and not self.w.worker.stop.go.is_set(): self.w.toggle_pause()
                self.wait()
            until(lambda:box.findChild(QLabel,'searchable').text()=='5')
            self.assertEqual(table.item(0,2).text(),'5 / 5')
            self.assertEqual(box.findChild(QLabel,'batchState').text(),'Finished')
            self.button('Close',box).click()
            self.assertIsNone(self.w.index_view)

    def test_batch_index_and_automatic_resume(self):
        import media_batch as batch,qt_batch,qt_video,visual_tags,scan_jobs
        import test_scene_tags
        folder = self.root/'Shoot'
        folder.mkdir()
        (folder/'take.mp4').write_bytes(b'original')
        self.button('Asset library').click()
        self.wait()
        self.button('Batch index…').click()
        self.app.processEvents()
        box = self.app.activeModalWidget()
        with patch.object(qt_batch.QFileDialog,'getExistingDirectory',return_value=str(folder)), \
             patch.object(self.w,'confirm',return_value=True),patch.object(visual_tags,'PACKAGES',{}), \
             patch.object(visual_tags,'prepare') as prepare,patch.object(qt_video,'clip',side_effect=test_scene_tags.decode), \
             patch.object(visual_tags,'Classifier',return_value=lambda _:['helmet']):
            self.button('Choose folder…',box).click()
            self.assertTrue(self.w.background)
            self.wait()
            saved = batch.read(self.folder)
            self.assertEqual((saved['new'],saved['state']),(1,'complete'),saved)
            self.assertFalse(self.w.check_batch())
            for state,auto in [('stopped',True),('waiting',False),('attention',True)]:
                scan_jobs.write(self.folder,dict(saved,state=state,auto=auto),batch.MARK)
                self.assertFalse(self.w.check_batch())
            (folder/'new.mp4').write_bytes(b'another')
            scan_jobs.write(self.folder,dict(saved,state='waiting'),batch.MARK)
            with patch.object(q.volumes,'online',return_value={}):
                self.assertFalse(self.w.check_batch())
            self.assertTrue(self.w.check_batch())
            self.wait()
            self.assertFalse(prepare.call_args.kwargs['download'])
            result = batch.read(self.folder)
            self.assertEqual((result['new'],result['reused']),(1,1))
        self.assertEqual((folder/'take.mp4').read_bytes(),b'original')

    def test_find_footage(self):
        import media_catalog,scene_tags,asset_library,visual_tags
        import test_semantic_video,test_scene_tags
        from PySide6.QtWidgets import QTableWidget
        folder = self.root/'Shoot'
        folder.mkdir()
        (folder/'Neutral.mp4').write_bytes(b'video')
        media_catalog.cache_folder(self.folder,folder,None,str)
        item = asset_library.search(self.folder,kind='Video')[-1][0]['locations'][0]
        model = test_semantic_video.Model()
        scene_tags.scan(self.folder,item,test_scene_tags.decode,model,str,None)
        self.button('Asset library').click()
        self.wait()
        self.button('Find footage…').click()
        self.app.processEvents()
        box = self.app.activeModalWidget()
        box.findChild(q.QLineEdit).setText('a tall tower')
        with patch.object(visual_tags,'prepare'),patch.object(visual_tags,'Encoder',return_value=model):
            self.button('Find shots',box).click()
            self.wait()
        self.app.processEvents()
        self.assertEqual(box.findChild(QTableWidget).item(0,2).text(),'00:00.500')
        self.button('View scene',box).click()
        self.app.processEvents()
        review = self.app.activeModalWidget()
        self.assertEqual(review.findChild(QTableWidget).currentRow(),1)
        review.reject()
        self.wait()

    def test_scene_recognition(self):
        import qt_media,qt_catalog,visual_tags,asset_library
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import av
        from PIL import Image
        from io import BytesIO
        from PySide6.QtWidgets import QDialog,QTableWidget,QCheckBox
        folder = self.root/'Scene'
        folder.mkdir()
        path = folder/'take.mp4'
        with av.open(str(path),'w') as out:
            stream = out.add_stream('mpeg4',rate=12)
            stream.width,stream.height = 160,120
            stream.pix_fmt = 'yuv420p'
            for i in range(12):
                pic = Image.new('RGB',(160,120),'black' if i<6 else 'white')
                for packet in stream.encode(av.VideoFrame.from_image(pic)): out.mux(packet)
            for packet in stream.encode(): out.mux(packet)
        def model(frame):
            with Image.open(BytesIO(frame)) as im:
                return ['helmet' if im.getpixel((10,10))[0]<128 else 'workshop']
        original = path.read_bytes()
        qt_catalog.build(self.folder,folder,False,False,str,None)
        self.button('Asset library').click()
        self.wait()
        with patch.object(self.w,'confirm',return_value=True),patch.object(visual_tags,'PACKAGES',{}), \
             patch.object(visual_tags,'prepare'),patch.object(visual_tags,'Classifier',return_value=model):
            self.button('Scan scenes…').click()
            self.wait()
        box = self.app.activeModalWidget()
        self.assertIsInstance(box,QDialog)
        view = box.findChild(QTableWidget)
        self.assertEqual(view.rowCount(),4)
        self.assertEqual(view.item(2,1).text(),'00:00.500')
        self.assertEqual(view.item(2,2).text(),'workshop')
        self.button('Close',box).click()
        self.wait()
        with patch.object(q.volumes,'online',return_value={}):
            self.w.content.findChild(q.QLineEdit).setText('scene:workshop')
            self.button('Search').click()
            self.wait()
            self.button('View scenes…').click()
            self.app.processEvents()
            box = self.app.activeModalWidget()
            view = box.findChild(QTableWidget)
            self.assertEqual(view.currentRow(),2)
            for i in (2,3):
                view.selectRow(i)
                box.findChild(QCheckBox).click()
            self.button('Save changes',box).click()
            self.wait()
            self.assertEqual(asset_library.search(self.folder,'scene:workshop')[0],0)
            self.assertEqual(asset_library.search(self.folder,'scene:helmet')[0],1)
        self.assertEqual(path.read_bytes(),original)

    def test_video_analysis_scene_review(self):
        import qt_media,qt_catalog,qt_video,video_analysis
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import av
        from PIL import Image,ImageDraw
        folder = self.root/'Shoot'
        folder.mkdir()
        path = folder/'take.mp4'
        with av.open(str(path),'w') as out:
            stream = out.add_stream('mpeg4',rate=12)
            stream.width,stream.height = 160,120
            stream.pix_fmt = 'yuv420p'
            for i in range(72):
                pic = Image.new('RGB',(160,120),'#101010' if i<24 else '#dddddd' if i<48 else '#204080')
                if i==9: pic.paste('white',(0,0,160,120))
                if i>=48:
                    x = (i-48)*5
                    ImageDraw.Draw(pic).rectangle((x,10,x+35,100),fill='orange')
                for packet in stream.encode(av.VideoFrame.from_image(pic)): out.mux(packet)
            for packet in stream.encode(): out.mux(packet)
        before = path.read_bytes()
        qt_catalog.build(self.folder,folder,False,False,str,None)
        item = qt_catalog.catalog.search(self.folder,kind='Video')[2][0]
        result = qt_video.clip(item,str,None)
        self.assertEqual(result.get('count'),3,result.get('error'))
        import threading,duplicates
        stop = threading.Event()
        with self.assertRaises(duplicates.Cancelled):
            qt_video.clip(item,lambda _:stop.set(),stop)
        scenes = result['scenes']
        self.assertEqual([s['start'] for s in scenes],[0,2,4])
        self.assertEqual(result['samples'],23)
        self.assertLess(scenes[0]['level'],45)
        self.assertGreater(scenes[1]['level'],210)
        self.assertGreater(scenes[2]['motion'],scenes[0]['motion'])
        self.assertTrue(all(s['jpeg'] and s['start']<=s['at']<s['end'] for s in scenes))
        seen = []
        def inspect(box):
            from PySide6.QtWidgets import QTableWidget
            box.show()
            self.app.processEvents()
            view = box.findChild(QTableWidget)
            seen.append(view.rowCount())
            view.selectRow(2)
            self.assertIn('High',view.item(2,2).text())
            tree = box.findChild(qt_video.QTreeWidget)
            tree.setCurrentItem(tree.topLevelItem(1))
            self.assertFalse(self.button('Editor handoff',box).isEnabled())
            box.accept()
        with patch.object(q.QDialog,'exec',inspect):
            qt_video.run(self.w,[item,dict(item,mount=None)])
            self.wait()
        self.assertEqual(seen,[3])
        self.assertEqual(before,path.read_bytes())
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError): qt_video.clip(item,str,None)

    def test_video_grouping_and_bounds(self):
        import qt_media,video_analysis as va
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        from PIL import Image
        def record(name,minute,level=40,device='R50'):
            item = dict(rel=name,uid='drive',capture=f'2026-11-01 10:{minute:02}:00',
                        evidence='Capture',camera=device)
            return dict(item=item,aspect=1.5,grid=[level]*192,contrast=22)
        a,b,c = record('a.mov',0),record('b.mov',8),record('c.mov',16)
        self.assertEqual([len(g) for g in va.groups([c,b,a])],[2,1])
        self.assertFalse(va.relation(a,record('b.mov',2,device='DJI')))
        self.assertFalse(va.relation(a,record('other/b.mov',1)))
        self.assertIn('Similar',va.relation(a,record('d.mov',1,device='')))
        self.assertFalse(va.relation(a,record('d.mov',1,level=100,device='')))
        def frames():
            for i,color in enumerate(['red','red','blue','blue','green','green']):
                yield va.Sample(Image.new('RGB',(100,80),color),i*.25)
        with patch.object(va,'MAX_SCENES',2),patch.object(va,'PREVIEW_BYTES',0):
            result = va.summarize(frames(),1.5)
        self.assertEqual(result['count'],3)
        self.assertEqual(len(result['scenes']),2)
        self.assertNotIn('jpeg',result['scenes'][0])
        with self.assertRaises(ValueError): va.summarize(iter([]),0)
        # A large pan can shift the whole picture without changing its color distribution.
        pan = Image.new('RGB',(160,90),'black')
        pan.paste('white',(0,0,80,90))
        samples = (va.Sample(pan.rotate(angle),i*.25) for i,angle in enumerate((0,0,180,180)))
        scene = va.summarize(samples,1)
        self.assertEqual(scene['count'],1)
        self.assertGreater(scene['scenes'][0]['motion'],14)

    def test_image_and_video_filmstrip(self):
        import qt_media
        if not qt_media.installed(): self.skipTest('Optional media tools unavailable')
        import av
        import media_decoder
        from PIL import Image
        rows=[]
        for ext in ('jpg','heic','mp4'):
            path=self.root/('camera clip.'+ext)
            if ext=='mp4':
                with av.open(str(path),'w') as out:
                    stream=out.add_stream('mpeg4',rate=10)
                    stream.width,stream.height=160,120
                    stream.pix_fmt='yuv420p'
                    for i in range(30):
                        frame=av.VideoFrame.from_image(Image.new('RGB',(160,120),'red' if i<15 else 'blue'))
                        for packet in stream.encode(frame): out.mux(packet)
                    for packet in stream.encode(): out.mux(packet)
            else: Image.new('RGB',(160,120),'orange').save(path)
            rows.append(q.fs.Row(path,self.root,q.fs.stamp(path),'Photos','test',checked=True,
                                 volume=q.volumes.key(path)[0]))
        originals=[r.src.read_bytes() for r in rows]
        box=qt_media.Browser(self.w,rows)
        def wait_frames():
            deadline=time.monotonic()+25
            while box.busy or box.pending or box.large or box.debounce.isActive():
                self.app.processEvents()
                time.sleep(.01)
                self.assertLess(time.monotonic(),deadline)
        try:
            box.show()
            wait_frames()
            self.assertIsNotNone(box.pix,box.canvas.text())
            self.assertTrue(all(not t.icon().isNull() for t in box.tiles[:3]))
            box.stars[3].click()
            self.button('Pick  P',box).click()
            box.compare()
            wait_frames()
            self.assertEqual(box.index,1)
            self.assertTrue(box.left.isVisible())
            self.button('Reject  X',box).click()
            self.assertEqual(qt_media.ratings.load(self.w.directory,rows),{0:(4,'Pick'),1:(0,'Reject')})
            box.compare()
            self.assertFalse(box.left.isVisible())
            box.select(2)
            wait_frames()
            self.assertTrue(box.slider.isVisible(),box.canvas.text())
            self.assertGreater(box.pix.toImage().pixelColor(1,1).red(),200)
            box.slider.setValue(800)
            wait_frames()
            self.assertGreater(box.pix.toImage().pixelColor(1,1).blue(),200)
            self.assertEqual(originals,[r.src.read_bytes() for r in rows])
            self.assertTrue(all(r.checked for r in rows))
            rows[0].src.write_bytes(b'changed')
            box.select(0)
            wait_frames()
            self.assertIsNone(box.pix)
            self.assertIn('changed',box.canvas.text())
        finally:
            box.stop()
            box.close()
        self.assertEqual(box.proc.state(),qt_media.QProcess.NotRunning)

    def test_pages_and_orbit(self):
        for n in range(10):
            self.w.page(n)
            self.app.processEvents()
            self.assertFalse(self.w.grab().isNull())
            self.assertEqual(self.w.title.text(),self.w.pages[n])
        orbit = q.qt_space.explorer()
        orbit.populate([('Downloads',1),('Footage',5)])
        orbit.grab()
        self.assertEqual(len(orbit.hit),3)
        self.assertEqual(len(q.qt_space.mesh()),20*32*6*12)
        before = orbit.scene()
        orbit.angle += .5
        self.assertNotEqual(before,orbit.scene())

    def test_week_preview_and_decline(self):
        source = self.root/'Downloads'
        source.mkdir()
        pdf = source/'Resume.pdf'
        pdf.write_bytes(b'disposable')
        os.utime(pdf,(1600000000,1600000000))
        self.w.sources = [q.volumes.key(source)]
        self.w.save()
        with patch.object(q.fs,'scan',wraps=q.fs.scan) as scan:
            self.w.week()
            self.wait()
            self.assertTrue(scan.called)
        self.assertEqual(self.w.title.text(),'Weekly preview')
        self.assertTrue(self.w.staged[0])
        with patch.object(self.w,'review_text',return_value=False),patch.object(q.fs,'execute_batch') as run:
            self.w.approve()
            run.assert_not_called()
        self.assertTrue(pdf.is_file())
        self.assertFalse(q.receipts.history(self.folder))

    def test_safe_execution_and_undo(self):
        source = self.root/'Downloads'
        source.mkdir()
        pdf = source/'Resume.pdf'
        pdf.write_bytes(b'disposable')
        os.utime(pdf,(1600000000,1600000000))
        self.w.sources = [q.volumes.key(source)]
        self.w.save()
        real_scan = q.fs.scan
        def bounded(pairs,*args,**kwargs):
            return real_scan([(source,self.root/'Library')],*args,**kwargs)
        with patch.object(q.fs,'scan',bounded):
            rows,settings,_ = q.fs.build_preview(self.w.sources,lambda _:None)
        batch = [r for r in rows if r.checked]
        self.assertTrue(batch)
        self.assertTrue(all(r.dst.is_relative_to(self.root) for r in batch))
        q.commit_week(batch,settings,lambda _:None)
        self.assertEqual(batch[0].dst.read_bytes(),pdf.read_bytes())
        receipt, = q.receipts.history(self.folder)
        self.assertEqual(q.receipts.undo(self.folder,receipt['batch'],q.fs.restore_entry)[1],0)
        self.assertTrue(pdf.exists())
        self.assertFalse(batch[0].dst.exists())

    def test_purge_requires_explicit_confirmation(self):
        from types import SimpleNamespace
        self.w.page(8)
        self.wait()
        report = SimpleNamespace(batch='test',items=[SimpleNamespace(key=1,source='file',keeper='keep',reason='test',eligible=True, size=1)])
        self.w.bin_report = report
        view = self.w.content.findChild(q.QTableWidget)
        q.fill(view,[('item','In bin','3 B','')])
        view.selectRow(0)
        candidate = q.quarantine.Candidate(1,self.root/'original',self.root/'bin',self.root/'keep',(0,1,3,0),(),'test')
        plan = q.quarantine.Preview('test',(candidate,),())
        btn = next(b for b in self.w.content.findChildren(q.QPushButton) if b.text().startswith('Preview purge'))
        with patch.object(q.quarantine,'preview',return_value=plan), patch.object(q.quarantine,'execute') as execute, patch.object(q.QDialog,'exec',return_value=q.QDialog.Rejected) as dialog:
            btn.click()
            self.wait()
            dialog.assert_called_once()
            execute.assert_not_called()

    def button(self,text,root=None):
        return next(b for b in (root or self.w.content).findChildren(q.QPushButton) if b.text()==text)

    def test_manual_pair_guards_and_decline(self):
        r = q.fs.Row(self.root/'a.jpg',self.root,(1,2,3,4),'photos','test',checked=True,partner=self.root/'a.mov')
        self.w.staged = [r],None,'Preview'
        self.w.preview()
        with patch.object(q.fs,'execute_batch') as run, patch.object(self.w,'review_text',return_value=False) as review:
            for move in (True,False):
                with self.assertRaises(ValueError): self.w.manual(move)
            review.assert_not_called()
            r.partner = None
            self.w.manual(True)
            review.assert_called_once()
            run.assert_not_called()

    def test_exclusions_persist(self):
        import selection
        from qt_tools import QTreeWidget
        source = self.root/'Ingest'
        (source/'Skip').mkdir(parents=True)
        uid,rel = q.volumes.key(source)
        self.w.sources = [(uid,rel)]
        self.w.save()
        self.w.source_table.selectRow(0)
        def select(box):
            child = box.findChild(QTreeWidget).topLevelItem(0).child(0)
            child.setCheckState(0,q.Qt.Unchecked)
            return q.QDialog.Accepted
        with patch.object(q.QDialog,'exec',select): self.w.scope()
        self.assertFalse(selection.Scope.load(self.folder).included(uid,Path(rel)/'Skip'))
        self.assertFalse(self.errors)

    def test_advanced_rule_and_simulation(self):
        self.w.page(7)
        with patch.object(q.QInputDialog,'getText',return_value=('Camera',True)):
            self.button('New preset').click()
        def edit(box):
            values = ['Raw','IMG*','cr3','Camera','1','200','2020-01-01','2030-01-01']
            for widget,value in zip(box.findChildren(q.QLineEdit),values): widget.setText(value)
            self.button('Apply rule',box).click()
        with patch.object(q.QDialog,'exec',edit): self.button('Add rule').click()
        self.button('Save and activate').click()
        rules = q.filing_rules.load(self.folder).rules
        self.assertEqual((rules[0].extensions,rules[0].minimum),('cr3','1'))
        with patch.object(self.w,'report') as report:
            self.button('Simulate').click()
            self.wait()
            report.assert_called_once()

    def test_native_reviews(self):
        import dependency_map
        snap = q.storage.collect(self.folder,[],q.fs,lambda _:None)
        with patch.object(q.QDialog,'exec',return_value=q.QDialog.Rejected) as dialog:
            self.w.snapshot(snap)
            self.w.source_map(snap,next(iter(snap.mounts)))
            self.w.dependencies([dependency_map.Node(self.root,())],'Test',True)
            self.w.apps(([q.app_cleanup.App('mock','Trial software')],[]))
            self.w.deep(q.deep_storage.Analysis({}))
            self.w.duplicate_plan(q.duplicate_cleanup.Plan((),(),0,0))
            self.w.source_matches(([],'No candidates'))
            self.assertEqual(dialog.call_count,7)
        self.assertFalse(self.errors)

    def test_multi_purge_displays_all_and_blocks_unconfirmed(self):
        from types import SimpleNamespace
        self.w.page(8)
        self.wait()
        items = [SimpleNamespace(key=i,source='file',keeper='keep',reason='test',eligible=True,size=1) for i in (1,2)]
        self.w.bin_report = SimpleNamespace(batch='batch',items=items)
        view = self.w.content.findChild(q.QTableWidget)
        q.fill(view,[(name,'Held','1 B','') for name in ('a','b')])
        view.selectAll()
        ready = tuple(q.quarantine.Candidate(i,self.root/str(i),self.root/f'bin{i}',self.root/f'keep{i}',(1,i,1,1),(),'sha') for i in (1,2))
        plan = q.quarantine.Preview('batch',ready,(('other','blocked reason'),))
        messages = []
        def review(box):
            messages.append(box.findChild(q.QPlainTextEdit).toPlainText())
            return q.QDialog.Accepted
        with patch.object(q.quarantine,'preview',return_value=plan) as preview, patch.object(q.quarantine,'execute') as execute, patch.object(q.QDialog,'exec',review):
            self.button('Preview purge…').click()
            self.wait()
            self.assertEqual(preview.call_args.args[2],items)
            for part in ('keep1','keep2','blocked reason'): self.assertIn(part,messages[0])
            execute.assert_not_called()

    def test_archive_filters(self):
        self.w.page(4)
        for edit in self.w.content.findChildren(q.QLineEdit):
            if edit.placeholderText()=='Extensions': edit.setText('mov')
        with patch.object(q.archive_index,'search',wraps=q.archive_index.search) as search:
            self.button('Search').click()
            self.wait()
            self.assertEqual(search.call_args.kwargs['extensions'],'mov')

    def test_isolated_launcher_import(self):
        import sys
        subprocess.run([sys.executable,'-I','-B','-c','import runpy,sys; runpy.run_path(sys.argv[1])',
                        str(q.ROOT/'qt_desktop.py')],cwd=self.root,check=True,timeout=30)

    def test_pause_and_cancel_wake_transfer(self):
        worker = q.Worker(lambda p,c:p('copy'),transfer=True)
        worker.transfer.pause()
        worker.start()
        try:
            self.assertTrue(worker.transfer.waiting.wait(5))
        finally:
            worker.transfer.cancel()
            self.assertTrue(worker.wait(5000))
        self.assertIsInstance(worker.error,q.transfer_recovery.Stopped)

    def test_camera_timeline_proposes_names_without_writes(self):
        from test_pipelines import photo
        source = self.root/'LA COMIC CON'
        source.mkdir()
        file = source/'A.JPG'
        file.write_bytes(photo('2026:10:02 23:59:59'))
        os.utime(file,(1600000000,1600000000))
        self.w.sources = [q.volumes.key(source)]
        self.w.save()
        q.pipelines.save(self.folder,self.w.sources,q.pipelines.EVENT)
        original = q.fs.scan
        def scan(pairs,*args,**kwargs):
            return original([(source,self.root/'Library')],*args,**kwargs)
        with patch.object(q.fs,'scan',scan):
            self.w.week()
            self.wait()
        with patch.object(q.QInputDialog,'getItem',return_value=(str(source),True)), patch.object(q.QDialog,'exec',return_value=q.QDialog.Accepted), patch.object(self.w,'review_text',return_value=True):
            self.w.timeline(self.w.staged[0])
            self.wait()
        self.assertEqual(self.w.staged[0][0].dst.name,'LA COMIC CON_0001_Cam1.JPG')
        self.assertTrue(file.exists())
        self.assertFalse((self.root/'Library').exists())

    def test_real_duplicate_review_bin_and_restore(self):
        import test_duplicate_cleanup
        fixture = test_duplicate_cleanup.DuplicateCleanup()
        self.addCleanup(fixture.doCleanups)
        # Windows TEMP is normally under protected AppData. Match the audit fixture root.
        with patch.object(tempfile,"tempdir",str(self.root)):
            fixture.setUp()
        self.w.directory = fixture.logs
        plan = fixture.scan()
        self.w.page(3)
        self.assertEqual(len(plan.groups),1)
        def select(box):
            box.findChild(q.QTableWidget).selectRow(0)
            return q.QDialog.Accepted
        with patch.object(q.QDialog,'exec',select),patch.object(self.w,'review_text',return_value=True) as review:
            self.w.duplicate_plan(plan)
            self.wait()
        self.assertIn('KEEP   '+str(fixture.keep),review.call_args.args[1])
        self.assertIn('BIN   '+str(fixture.other),review.call_args.args[1])
        self.assertTrue(fixture.keep.exists())
        self.assertFalse(fixture.other.exists())
        self.assertEqual(len(self.w.bin_report.held),1)
        with patch.object(self.w,'confirm',return_value=True):
            self.button('Restore batch').click()
            self.wait()
        self.assertEqual(fixture.other.read_bytes(),fixture.keep.read_bytes())

    def test_archive_match_opens_copy_only(self):
        uid,_ = q.volumes.key(self.root)
        folder = q.duplicate_cleanup.Folder(1,((uid,self.root),),5,'Backup')
        def click(box):
            if box.windowTitle()=='Folder matches':
                box.findChild(q.QTableWidget).selectRow(0)
                self.button('Plan archive copy',box).click()
            else: self.button('Folder matches',box).click()
            return q.QDialog.Rejected
        with patch.object(q.QDialog,'exec',click):
            self.w.duplicate_plan(q.duplicate_cleanup.Plan((),(folder,),0,0))
        self.assertFalse(self.errors)
        self.assertEqual(self.w.title.text(),'Transfers')
        action = self.w.content.findChild(q.QComboBox)
        self.assertEqual((action.currentText(),action.count()),('Copy',1))

    def test_empty_and_selected_source_actions(self):
        self.w.page(1)
        self.assertFalse(self.button('Remove source').isEnabled())
        self.assertFalse(self.button('Manual preview').isEnabled())
        self.w.sources = [q.volumes.key(self.root)]
        self.w.save()
        self.w.source_table.selectRow(0)
        self.assertTrue(self.button('Set pipeline').isEnabled())
        with patch.object(self.w,'confirm',return_value=False):
            self.button('Remove source').click()
        self.assertEqual(len(self.w.sources),1)

    def test_preview_retains_filter_and_reviews_hidden_moves(self):
        rows = [q.fs.Row(self.root/name,self.root/'Library',(1,i,10,2),'Docs','Test',
                         checked=True,operation=action,origin=self.root)
                for i,(name,action) in enumerate([('visible.pdf','Copy'),('hidden.pdf','Move')])]
        self.w.staged = rows,(),'Original summary'
        self.w.preview()
        search = self.w.content.findChild(q.QLineEdit)
        search.setText('visible')
        self.button('Clear visible').click()
        self.assertEqual(search.text(),'visible')
        self.assertEqual([r.checked for r in rows],[False,True])
        self.assertTrue(any('hidden by filters' in x.text() for x in self.w.content.findChildren(q.QLabel)))
        with patch.object(self.w,'review_text',return_value=False) as review, patch.object(q.fs,'execute_batch') as run:
            self.w.approve()
            text = review.call_args.args[1]
            self.assertIn('MOVE   '+str(rows[1].src),text)
            self.assertIn(str(rows[1].dst),text)
            self.assertNotIn('visible.pdf',text)
            run.assert_not_called()
        search.clear()
        state = self.w.content.findChild(q.QComboBox)
        state.setCurrentText('Checked')
        self.button('Clear visible').click()
        self.assertFalse(self.button('Review checked files  →').isEnabled())
        self.assertTrue(self.w.content.findChild(q.QTableWidget).filtered)

    def test_rescan_decline_preserves_preview(self):
        self.w.sources = [q.volumes.key(self.root)]
        self.w.staged = [],None,'Saved'
        self.w.page(0)
        with patch.object(self.w,'confirm',return_value=False),patch.object(self.w,'job') as start:
            self.w.week()
            start.assert_not_called()
        self.button('Continue preview  →').click()
        self.assertEqual(self.w.title.text(),'Manual preview')

    def test_cleanup_selection_resets_on_filter(self):
        from types import SimpleNamespace
        self.w.page(8)
        self.wait()
        item = SimpleNamespace(key=1,source='test.pdf',keeper='keeper.pdf',reason='Test',eligible=True,
                               present=True,size=5,status='In bin',detail='',caution='')
        self.w.bin_report = SimpleNamespace(items=[item],review=[],batch='test')
        view = self.w.content.findChild(q.QTableWidget)
        q.fill(view,[('test.pdf','In bin','5 B','')])
        view.selectRow(0)
        self.assertTrue(self.button('Preview purge…').isEnabled())
        self.w.content.findChild(q.QLineEdit).setText('another')
        self.assertFalse(self.button('Preview purge…').isEnabled())
        self.assertFalse(self.button('Restore selected').isEnabled())
        self.assertTrue(view.isRowHidden(0))

    def test_paged_selection_maps_to_correct_original(self):
        rows=[q.fs.Row(self.root/f'{i}.pdf',self.root/'Library',(1,i,10,2),'Docs','Test',
                       checked=True,operation='Copy',origin=self.root) for i in range(405)]
        self.w.staged=rows,(),'Original'
        self.w.preview()
        view=self.w.content.findChild(q.QTableWidget)
        self.assertEqual(view.rowCount(),200)
        self.button('›').click()
        self.assertEqual(view.item(0,0).text(),'200.pdf')
        self.button('Clear visible').click()
        self.assertEqual(sum(r.checked for r in rows),205)
        self.assertTrue(rows[199].checked and rows[400].checked)
        self.assertFalse(rows[200].checked or rows[399].checked)
        self.button('›').click()
        self.assertEqual(view.rowCount(),5)
        view.item(2,0).setCheckState(q.Qt.Unchecked)
        self.assertFalse(rows[402].checked)
        with patch.object(self.w,'review_text',return_value=False) as review:
            self.w.approve()
            self.assertIn(str(rows[199].src),review.call_args.args[1])
            self.assertNotIn(str(rows[402].src),review.call_args.args[1])

    def test_large_preview_search_replaces_stale_query(self):
        rows=[q.fs.Row(self.root/f'file-{i}.pdf',self.root/'Library',(1,i,10,2),'Docs','Test') for i in range(2501)]
        self.w.staged=rows,None,'Preview'
        self.w.preview()
        query=self.w.content.findChild(q.QLineEdit)
        view=self.w.content.findChild(q.QTableWidget)
        query.setText('file-12')
        query.setText('file-2500')
        self.assertFalse(view.isEnabled())
        deadline=time.monotonic()+5
        while not view.isEnabled():
            self.app.processEvents()
            time.sleep(.005)
            self.assertLess(time.monotonic(),deadline)
        self.assertEqual(view.rowCount(),1)
        self.button('Check visible').click()
        self.assertEqual([i for i,r in enumerate(rows) if r.checked],[2500])
        query.setText('file-24')
        query.clear()
        self.assertTrue(view.isEnabled())
        self.assertEqual(view.rowCount(),200)
        self.assertFalse(self.errors)

    def test_updates_need_consent(self):
        with patch.object(self.w,'confirm',return_value=False): self.w.toggle_updates()
        self.assertFalse(launcher.marker().exists())
        with patch.object(self.w,'confirm',return_value=True): self.w.toggle_updates()
        self.assertTrue(launcher.marker().exists())
        self.w.toggle_updates()
        self.assertFalse(launcher.marker().exists())

    def test_clean_fast_forward(self):
        origin = self.root/'repo'
        clone = self.root/'clone'
        def git(*args):
            subprocess.run(['git',*args],check=True,capture_output=True)
        git('init','-b','main',origin)
        def commit(value):
            (origin/'file').write_text(value)
            git('-C',origin,'add','file')
            git('-C',origin,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-m',value)
        commit('one')
        git('clone',origin,clone)
        commit('two')
        self.assertIn('Skipped',launcher.update(clone))
        url = subprocess.check_output(['git','-C',clone,'remote','get-url','origin'],text=True).strip()
        with patch.object(launcher,'ORIGIN',url):
            self.assertIn('Updated',launcher.update(clone))
            self.assertEqual((clone/'file').read_text(),'two')
            (clone/'file').write_text('custom')
            commit('three')
            self.assertIn('Skipped',launcher.update(clone))
            self.assertEqual((clone/'file').read_text(),'custom')
