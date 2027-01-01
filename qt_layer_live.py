"""Embedded 30 fps player, with an audio clock and a bounded read-ahead queue."""
from collections import OrderedDict
import json
import playback_audit
import os
from weakref import WeakSet
from uuid import uuid4
from time import monotonic

from PySide6.QtCore import QProcessEnvironment,Signal,QObject,Qt,QProcess,QTimer,QRectF,QSharedMemory
from PySide6.QtGui import QImage,QOpenGLContext,QPainter,QShortcut,QTransform
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QApplication,QWidget,QCheckBox,QComboBox,QLabel


def draw(painter,rect,layers,width):
    painter.fillRect(rect,Qt.black)
    scale = min(rect.width()/width,rect.height()/(width*9/16))
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    for image,x,y,opacity in layers:
        w,h = image.width()*scale,image.height()*scale
        left = (rect.width()-width*scale)/2+(width*scale-w)*x/100
        top = (rect.height()-width*scale*9/16)/2+(width*scale*9/16-h)*y/100
        painter.setOpacity(opacity/100)
        painter.drawImage(QRectF(left,top,w,h),image)
    painter.setOpacity(1)


class Raster(QWidget):
    backend = 'CPU'
    layers = ()
    resolution = 960
    audit = None
    feedback = None

    def paintEvent(self,event):
        with QPainter(self) as painter: draw(painter,self.rect(),self.layers,self.resolution)
        if self.feedback is not None:
            self.feedback.paint(self.audit_index,monotonic())
        if self.audit:
            self.audit.painted(self.audit_index,len(self.layers),self.backend)


class GL(QOpenGLWidget):
    backend = 'OpenGL'
    layers = ()
    resolution = 960
    audit = None
    feedback = None

    texture_error = Signal(str)
    renderer = None

    def release_textures(self):
        renderer,self.renderer = self.renderer,None
        if renderer:
            self.makeCurrent()
            try: renderer.close()
            finally: self.doneCurrent()

    def paintGL(self):
        native = self.layers and not isinstance(self.layers[0][0],QImage)
        if native:
            try:
                if self.renderer is None:
                    from texture_preview import Renderer
                    self.renderer = Renderer()
                    self.context().aboutToBeDestroyed.connect(self.release_textures)
                self.renderer.paint(self.rect(),self.layers,self.resolution)
            except Exception as exc:
                self.layers = ()
                self.texture_error.emit(str(exc))
                return
            if self.audit: self.audit.transports.add('CUDA → GL texture')
        else:
            with QPainter(self) as painter: draw(painter,self.rect(),self.layers,self.resolution)
        if self.feedback is not None:
            self.feedback.paint(self.audit_index,monotonic())
        if self.audit:
            self.audit.painted(self.audit_index,len(self.layers),self.backend)


def monitor(software=False):
    if not software and QApplication.platformName() not in ('offscreen','minimal') and not os.getenv('LIBRARY_SORTER_SOFTWARE'):
        probe = QOpenGLContext()
        if probe.create(): return GL()
    return Raster()


class Cadence:
    """Measure distinct Qt paints, even when the event loop coalesces updates."""
    def __init__(self):
        self.index = self.time = None
        self.clean = self.missed = self.longest = 0

    def paint(self,index,now):
        if self.index is not None:
            if index<=self.index: return
            self.missed += index-self.index-1
            self.longest = max(self.longest,now-self.time)
        self.index,self.time = index,now

    def overloaded(self,now,layers=1,latency=None):
        gap = max(self.longest,now-self.time if self.time is not None else 0)
        # At 30 fps, a 30 ms decode leaves very little time for composition.
        pressure = layers>=2 and latency is not None and latency>=.030
        return self.missed>=2 or gap>=.100 or (pressure and (self.missed>0 or gap>=.075))

    def choose(self,level,fps,now,*,layers=1,latency=None):
        gap = max(self.longest,now-self.time if self.time is not None else 0)
        if fps<27 or self.overloaded(now,layers,latency):
            level = min(2,level+1)
            self.clean = 0
        elif (fps>=29 and self.index is not None and not self.missed and gap<.060
              and (layers<2 or latency is None or latency<.020)):
            self.clean += 1
            if self.clean>=4:
                level = max(0,level-1)
                self.clean = 0
        else:
            self.clean = 0
        self.longest = self.missed = 0
        return level


class Cache:
    def __init__(self,budget=48*1024**2):
        self.budget = budget
        self.frames = OrderedDict()
        self.used = 0

        self.largest = {}
        self.latency = None

    def observe(self,seconds):
        # Ignore process startup. Retain a short history of decode plus transfer cost.
        self.latency = seconds if self.latency is None else .8*self.latency+.2*seconds

    def horizon(self,width,playing):
        if not playing: return 2
        target = 6 if self.latency is None else 4+min(8,int(self.latency*300))
        # Reserve two slots for timing jitter and a step back across a cut.
        capacity = self.budget//max(1,self.largest.get(width,1))
        return max(1,min(target,capacity-3))

    def ready(self,index,width,end):
        """Prime layered playback only. Respect the end of the timeline and the cache budget."""
        current = self.frames.get((index,width))
        if current is None: return False
        layers = len(current[0])
        if layers<2: return True
        ahead = min(layers,self.horizon(width,True),end-index)
        return all((i,width) in self.frames for i in range(index+1,index+ahead+1))

    def add(self,key,layers,focus=None,device='',adaptive=False,direction=1):
        size = sum(img.sizeInBytes() for img,*_ in layers)
        if key in self.frames: self.used -= self.frames.pop(key)[1]
        self.frames[key] = layers,size,device
        if focus is not None:
            self.largest[key[1]] = max(size,self.largest.get(key[1],0))
        self.used += size
        while self.used>self.budget or len(self.frames)>32:
            if focus is None:
                victim = next(iter(self.frames))
            else:
                # Prefer the current resolution, then upcoming frames over history.
                def priority(k):
                    distance = (k[0]-focus[0])*direction
                    return (not adaptive and k[1]!=focus[1],distance<0,abs(distance))
                victim = max(self.frames,key=priority)
            self.used -= self.frames.pop(victim)[1]


class Lease:
    def __init__(self,memory,start,end):
        self.memory,self.start,self.end = memory,start,end


class Surfaces:
    """One writer. Each QImage pins its own region until cache and view release it."""
    def __init__(self):
        self.memory = QSharedMemory('LibrarySorter'+uuid4().hex)
        if os.getenv('LIBRARY_SORTER_TRANSFER','').lower()!='pipe':
            self.memory.create(60*1024**2)
        self.live = WeakSet()

    def available(self):
        if not self.memory.isAttached(): return 0,0
        start = 0
        gaps = []
        for a,b in sorted((x.start,x.end) for x in self.live):
            gaps.append((start,a))
            start = (b+63)&~63
        gaps.append((start,self.memory.size()))
        return max(gaps,key=lambda pair:pair[1]-pair[0])

    def receive(self,span,start,size):
        if start!=span[0] or not 0<=start<=start+size<=span[1]<=self.memory.size():
            raise ValueError('Invalid shared frame range.')
        hold = Lease(self.memory,start,start+size)
        self.live.add(hold)
        return self.memory.data()[start:start+size],hold


def packet_size(header,pending):
    if (header['index'],header['width'])!=pending or len(header['rows'])>4:
        raise ValueError('Unexpected video frame.')
    size = 0
    for w,h,stride,*_ in header['rows']:
        if not (all(type(n) is int for n in (w,h,stride)) and
                0<w<=960 and 0<h<=960 and w*3<=stride<=4096):
            raise ValueError('Invalid video layout.')
        size += stride*h
    if size>8*1024**2: raise ValueError('Video frame exceeds preview budget.')
    return size


def decode(header,raw,hold=None):
    layers = []
    at = 0
    for w,h,stride,angle,x,y,opacity,backend in header['rows']:
        end = at+h*stride
        if end>len(raw): raise ValueError('Truncated video layer.')
        image = QImage(memoryview(raw)[at:end],w,h,stride,QImage.Format_RGB888)
        image._storage = hold if hold is not None else raw
        if image.isNull(): raise ValueError('Invalid video surface.')
        if angle: image = image.transformed(QTransform().rotate(-angle))
        layers.append((image,x,y,opacity))
        at = end
    return layers


class AudioClock:
    """Track absolute media time within one playback session."""
    def __init__(self,start,end):
        self.start = self.ms = start
        self.end = end
        self.peak = 0

    def read(self,worker):
        previous = self.ms
        clipped = False
        while worker.canReadLine():
            event = json.loads(bytes(worker.readLine()))
            if 'error' in event: raise ValueError(event['error'])
            ms = event['ms']
            if type(ms) is not int or not self.start<=ms<=self.end:
                raise ValueError('Invalid audio clock position.')
            clipped |= bool(event['clipped'])
            self.ms = max(self.ms,ms)
        return self.ms if self.ms>previous else None,clipped

    def observe(self,painted):
        if painted is not None:
            self.peak = max(self.peak,self.ms*30//1000-painted)


def frame_ms(index,duration):
    """First whole millisecond on the 30 fps grid, clamped for a partial tail."""
    return min(duration-1,(index*1000+29)//30)


def shuttle_frame(origin,rate,seconds,last):
    return min(last,max(0,origin+int(seconds*30*abs(rate))*(1 if rate>0 else -1)))


class Player(QObject):
    sizes = (960,640,480)

    def __init__(self,p,line,on_result=None,*,source=False):
        self.peer = None
        self.on_result = on_result
        super().__init__(p)
        self.p = p
        self.profile = getattr(p,'gpu_profile',{})
        self.transfer = self.profile.get('mode',os.getenv('LIBRARY_SORTER_TRANSFER','').lower())
        self.native = (isinstance(p.monitor,GL) and
                       self.transfer=='texture' and
                       os.getenv('LIBRARY_SORTER_DECODE','auto').lower() in ('auto','cuda'))
        self.decoder = self.future = None
        self.poll = QTimer(self)
        self.poll.setInterval(2)
        self.poll.timeout.connect(self.receive_texture)
        if self.native:
            p.monitor.texture_error.connect(self.fallback,Qt.QueuedConnection)
        self.pool = Surfaces()
        self.shared = self.pool.memory
        self.cache = Cache()
        self.snapshot = None
        self.video = self.audio = self.header = self.pending = None
        self.playing = self.waiting = False
        self.level = self.skipped = self.shown = 0
        self.cadence = Cadence()
        self.stats_at = 0
        self.fps = 0
        self.device = ''
        self.last = (p.duration*30-1)//1000
        self.current = 0
        self.direction = 1
        self.rate = 0
        self.dragging = False
        self.shuttle_timer = QTimer(self)
        self.shuttle_timer.setTimerType(Qt.PreciseTimer)
        self.shuttle_timer.setInterval(8)
        self.shuttle_timer.timeout.connect(self.shuttle_tick)
        self.displayed = None
        self.clock = None
        self.audio_watch = QTimer(self)
        self.audio_watch.setSingleShot(True)
        self.audio_watch.timeout.connect(self.audio_timeout)
        self.tick = QTimer(self)
        self.tick.setTimerType(Qt.PreciseTimer)
        self.tick.timeout.connect(self.advance)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.timed_out)
        self.play = p.w.button(line,'Play',self.toggle,'primary')
        p.w.button(line,'−1f',lambda:self.step(-1))
        p.w.button(line,'+1f',lambda:self.step(1))
        self.sound = QCheckBox('Audio')
        self.sound.setToolTip('Follow the audio output clock. Peak video lag compares reported audio time with the last Qt paint.')
        self.sound.toggled.connect(self.pause)
        line.addWidget(self.sound)
        self.quality = QComboBox()
        self.quality.addItems(['Auto','540p','360p','270p'])
        self.quality.setToolTip('Auto adapts to stalls and layer load. Benchmark uses a fixed quality. Export stays at 1080p.')
        self.quality.currentIndexChanged.connect(self.quality_changed)
        self.audit = None
        if source:
            self.quality.setParent(p)
            self.quality.hide()
            self.stats = QLabel(p)
            self.stats.hide()
            self.play.setAccessibleName('Source playback')
            return
        line.addWidget(self.quality)
        self.bench = p.w.button(line,'Benchmark',self.benchmark)
        self.bench.setToolTip('Time up to 10 seconds of video from here. Auto uses 540p. Audio is excluded.')
        self.stats = QLabel()
        self.stats.setObjectName('sub')
        layout = getattr(p,'transport_body',p.layout())
        layout.insertWidget(layout.count()-1,self.stats)
        for key,action in [('Space',self.toggle),('Left',lambda:self.step(-1)),('Right',lambda:self.step(1))]:
            QShortcut(key,p).activated.connect(lambda fn=action:p.w.safe(fn))
        for key,action in [('J',lambda:self.shuttle(-1)),('K',self.stop_navigation),
                           ('L',lambda:self.shuttle(1)),('Home',lambda:self.jump(0)),
                           ('End',lambda:self.jump(self.last))]:
            shortcut = QShortcut(key,p)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda fn=action:p.w.safe(fn))

    def quality_changed(self,index):
        self.level = max(0,index-1)
        self.seek()

    def close_worker(self,key):
        worker = getattr(self,key)
        if worker:
            setattr(self,key,None)
            worker.kill()
            worker.waitForFinished(500)
            worker.deleteLater()

    def benchmark(self):
        if self.peer is not None: self.peer.pause()
        if self.audit: return self.pause()
        start = self.p.slider.value()*30//1000
        stop = min(self.last+1,start+300)
        if stop-start<30:
            self.p.note.setText('Move earlier in the timeline for at least one second of video.')
            return
        self.shutdown()
        self.snapshot = self.p.data
        self.current = start
        self.level = max(0,self.quality.currentIndex()-1)
        self.fps = self.skipped = self.shown = 0
        self.cadence = Cadence()
        self.stats_at = 0
        self.direction = 1
        self.audit = playback_audit.Audit(start,stop,self.sizes[self.level])
        self.bench.setText('Cancel')
        self.play.setText('Pause')
        self.p.note.setText('Benchmark running · Video only · Keep the viewer visible.')
        self.waiting = True
        self.pump()

    def finish_audit(self):
        result = self.audit.result(self.epoch,monotonic())
        if self.profile: result['automatic_profile'] = self.profile
        self.pause()
        self.p.note.setText(result['assessment'])
        if self.on_result: self.on_result(result)
        else: playback_audit.show_report(self.p,result)

    def pause(self,*_):
        self.shuttle_timer.stop()
        self.rate = 0
        if self.dragging:
            self.dragging = False
            self.p.thumbnail.hide()
        if self.audit:
            self.audit = self.p.monitor.audit = None
            self.bench.setText('Benchmark')
            self.p.note.setText('Benchmark canceled.')
        self.p.monitor.feedback = None
        self.tick.stop()
        self.playing = self.waiting = False
        self.play.setText('Play')
        self.audio_watch.stop()
        self.clock = None
        self.close_worker('audio')

    def audio_timeout(self):
        if self.audio is not None and self.clock is not None:
            self.fail('Audio clock stalled. Check your device and source, then press Play to retry.')

    def timed_out(self):
        if self.decoder is not None: self.fallback('Native decoder timed out.')
        else: self.fail('Video decoder timed out.')

    def stop_native(self):
        self.poll.stop()
        self.future = None
        if self.decoder is not None:
            self.decoder.close()
            self.decoder = None
        if isinstance(self.p.monitor,GL):
            try: self.p.monitor.release_textures()
            except Exception: pass

    def fallback(self,reason):
        if not self.native: return
        self.native = False
        self.stop_native()
        self.timeout.stop()
        self.cache = Cache()
        self.pending = self.displayed = None
        self.p.monitor.layers = ()
        self.p.monitor.update()
        self.p.note.setText('Using standard preview · '+reason[:110])
        if self.audit: self.audit.transports.add('Texture fallback')
        self.pump()

    def receive_texture(self):
        if self.future is None or not self.future.done(): return
        self.poll.stop()
        future,self.future = self.future,None
        frame,width = self.pending
        self.pending = None
        self.timeout.stop()
        try:
            layers = future.result()
        except Exception as exc:
            return self.fallback(str(exc))
        if not self.wanted(frame,width):
            return self.pump()
        if self.audit and layers: self.audit.devices.add('CUDA')
        self.accept_frame(frame,width,layers,'CUDA · GL texture' if layers else '')

    def shutdown(self):
        self.pause()
        self.timeout.stop()
        self.stop_native()
        self.close_worker('video')
        self.pending = self.header = None
        self.cache = Cache()
        self.displayed = None

    def fail(self,message):
        if self.on_result: self.on_result(None)
        self.shutdown()
        self.p.monitor.layers = ()
        self.p.monitor.update()
        self.p.note.setText(message)

    def start(self,key,request):
        import qt_media
        worker = QProcess(self)
        if key=='video' and self.profile:
            environment = QProcessEnvironment.systemEnvironment()
            environment.insert('LIBRARY_SORTER_DECODE',self.profile['decode'])
            worker.setProcessEnvironment(environment)
        setattr(self,key,worker)
        worker.setStandardErrorFile(QProcess.nullDevice())
        def failed(*_):
            if getattr(self,key) is worker: self.fail(key.title()+' worker stopped. Check source files and devices.')
        worker.errorOccurred.connect(failed)
        worker.finished.connect(failed)
        worker.readyReadStandardOutput.connect(lambda:self.read(worker,key))
        worker.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'layer_live.py')])
        worker.write(json.dumps(request).encode()+b'\n')
        return worker

    def read(self,worker,key):
        if getattr(self,key) is not worker: return
        try:
            if key=='audio':
                clock = self.clock
                first = clock.ms==clock.start
                ms,clipped = clock.read(worker)
                if clipped: self.p.note.setText('Audio clipping · Reduce track gain.')
                if ms is None: return
                self.audio_watch.start(6000)
                if first:
                    # Opening the device can take hundreds of ms. Exclude that
                    # wait from the first adaptive playback sample.
                    self.sample = monotonic()
                    self.cadence.time = self.sample
                if ms<clock.end: clock.observe(self.cadence.index)
                self.advance(ms)
                return
            if self.header is None:
                if not worker.canReadLine(): return
                self.header = json.loads(bytes(worker.readLine()))
                if 'error' in self.header: return self.fail(self.header['error'])
            h = self.header
            size = packet_size(h,self.pending)
            hold = None
            transport = 'Pipe'
            if h.get('shared'):
                raw,hold = self.pool.receive(self.span,h['offset'],size)
                transport = 'CUDA mapped' if h.get('mapped') else 'Shared view'
            else:
                if worker.bytesAvailable()<size: return
                raw = bytes(worker.read(size))
            device = ' + '.join(sorted({r[-1] for r in h['rows']}))
            self.header = self.pending = None
            self.timeout.stop()
            frame = h['index']
            width = h['width']
            if not self.wanted(frame,width):
                return self.pump()
            layers = decode(h,raw,hold)
            if device: device += ' · '+transport
            if self.audit:
                self.audit.devices.update(r[-1] for r in h['rows'])
                if size: self.audit.transports.add(transport)
            self.accept_frame(frame,width,layers,device)
        except Exception as ex:
            self.fail(str(ex))

    def adaptive(self):
        return self.playing and not self.audit and self.quality.currentIndex()==0

    def preview_width(self):
        if (self.rate or self.dragging) and self.quality.currentIndex()==0:
            return self.sizes[-1]
        return self.sizes[self.level]

    def wanted(self,frame,width):
        if getattr(self,'rate',0) or getattr(self,'dragging',False):
            return width==self.preview_width()
        if width!=self.sizes[self.level] and not self.adaptive(): return False
        if self.waiting: return self.current<=frame<=self.current+12
        return self.playing or abs(frame-self.current)<=2

    def cached_width(self,index,width):
        if (index,width) in self.cache.frames: return width
        if self.adaptive():
            # Consume read-ahead at its original size instead of seeking backward.
            return next((w for w in self.sizes if (index,w) in self.cache.frames),None)
        return None

    def accept_frame(self,frame,width,layers,device):
        if self.sent is not None:
            self.cache.observe(monotonic()-self.sent)
        self.cache.add((frame,width),layers,(self.current,width),device,self.adaptive(),self.direction)
        if self.dragging and frame!=self.current:
            self.p.thumbnail.preview(frame,width,layers)
        if self.rate and self.displayed and (frame,width) in self.cache.frames:
            # A slow decoder can trail the shuttle. Present only in travel order.
            if self.direction*(frame-self.displayed[0])>0 and self.direction*(self.current-frame)>=0:
                self.present(frame,width)
        if self.audit: self.audit.peak = max(self.audit.peak,self.cache.used)
        advancing = self.displayed is None or self.displayed[0]<frame
        if (frame,width) in self.cache.frames and (
                (not self.playing and frame==self.current) or
                (self.playing and advancing and frame<=self.current)):
            self.present(frame,width)
        self.pump()

    def present(self,index,width):
        k = index,width
        if self.displayed==k: return
        if self.waiting and not self.native and not self.cache.ready(index,width,self.last):
            return
        view = self.p.monitor
        if isinstance(view,GL) and view.isVisible() and not view.isValid():
            if self.native: return self.fallback('OpenGL context unavailable.')
            replacement = Raster()
            view.parentWidget().layout().replaceWidget(view,replacement)
            view.hide()
            view.deleteLater()
            self.p.monitor = view = replacement
        if self.playing and self.displayed:
            self.skipped += max(0,index-self.displayed[0]-1)
        self.displayed = k
        view.layers,_,self.device = self.cache.frames[k]
        view.feedback = self.cadence if (self.waiting or self.playing) and not self.audit else None
        view.resolution = width
        view.audit = self.audit
        view.audit_index = index
        view.update()
        if self.dragging:
            self.p.thumbnail.preview(index,width,view.layers)
        if self.rate and not self.shuttle_timer.isActive():
            self.shuttle_epoch = monotonic()
            self.shuttle_timer.start()
        if self.waiting:
            self.waiting = False
            self.playing = True
            self.epoch = self.sample = monotonic()
            self.offset = self.audit.start*1000/30 if self.audit else self.p.slider.value()
            if not self.audit and self.sound.isChecked():
                self.clock = AudioClock(self.offset,self.p.duration)
                self.audio_watch.start(30000)
                self.start('audio',dict(data=self.snapshot,audio=self.offset))
            else: self.tick.start(8)
        if self.playing:
            self.shown += 1
            elapsed = monotonic()-self.sample
            # Respond to a real stall early, but allow time to settle after each change.
            urgent = (elapsed>=.35 and self.adaptive() and
                      self.cadence.overloaded(monotonic(),len(view.layers),self.cache.latency))
            if elapsed>=1 or urgent:
                self.fps = self.shown/elapsed
                self.shown = 0
                self.sample = monotonic()
                if not self.audit and self.quality.currentIndex()==0:
                    self.level = self.cadence.choose(
                        self.level,self.fps,monotonic(),layers=len(view.layers),latency=self.cache.latency)
        # Changing a QLabel on every frame can trigger layout of the whole dialog.
        now = monotonic()
        if self.playing and now-self.stats_at<.20: return
        self.stats_at = now
        if self.rate: return
        sync = f'   /   Audio clock · peak video lag {self.clock.peak}f' if self.clock else ''
        self.stats.setText(f'{view.backend} composition   /   {self.device or "Gap"}   /   {width*9//16}p   /   '
                           f'{self.fps:.1f} fps   /   {self.skipped} skipped   /   {self.cache.used/1048576:.1f} MiB cache   /   Frame {index+1}{sync}')

    def requests(self,width):
        if self.dragging:
            return (self.current,)
        if self.direction<0:
            # Fetch the target first, then decode the preceding pair in source order.
            return (self.current,*range(max(0,self.current-2),self.current))
        ahead = self.cache.horizon(width,self.playing or self.waiting)
        first = self.current
        if self.playing and self.displayed and self.displayed[0]==first:
            first += 1
        limit = self.audit.stop-1 if self.audit else self.last
        return range(first,min(self.current+ahead,limit)+1)

    def pump(self):
        width = self.preview_width()
        available = self.cached_width(self.current,width)
        if available is not None and not (
                self.playing and self.displayed and self.displayed[0]==self.current):
            self.present(self.current,available)
        if self.pending is not None: return
        width = self.preview_width()
        for index in self.requests(width):
            if self.cached_width(index,width) is not None: continue
            if self.native:
                try:
                    self.sent = monotonic() if self.decoder is not None else None
                    if self.decoder is None:
                        import texture_preview
                        texture_preview.packages()
                        self.decoder = texture_preview.Decoder(self.snapshot)
                    self.pending = index,width
                    self.future = self.decoder.submit(index,width)
                    self.timeout.start(30000)
                    self.poll.start()
                except Exception as exc:
                    self.fallback(str(exc))
                return
            self.sent = monotonic() if self.video is not None else None
            if self.video is None:
                cuda = (self.transfer in ('cuda','mapped') and (not self.profile or self.transfer=='mapped') and
                        os.getenv('LIBRARY_SORTER_DECODE','auto').lower() in ('auto','cuda'))
                self.start('video',dict(data=self.snapshot,cuda=cuda,
                                         shared=self.shared.key() if self.shared.isAttached() else None))
            self.pending = index,width
            self.timeout.start(30000)
            self.span = self.pool.available()
            self.video.write(json.dumps(self.pending+self.span).encode()+b'\n')
            break

    def seek(self):
        self.pause()
        if self.snapshot is not self.p.data:
            self.shutdown()
            self.snapshot = self.p.data
            self.p.monitor.layers = ()
            self.p.monitor.update()
        index = min(self.last,self.p.slider.value()*30//1000)
        self.direction = -1 if index<self.current else 1
        self.current = index
        self.p.position()
        self.pump()

    def locate(self,index):
        self.current = index
        slider = self.p.slider
        muted = slider.blockSignals(True)
        slider.setValue(frame_ms(index,self.p.duration))
        slider.blockSignals(muted)
        self.p.position()
        self.pump()

    def jump(self,index):
        self.pause()
        self.direction = -1 if index<self.current else 1
        self.locate(index)

    def step(self,direction):
        self.jump(max(0,min(self.last,self.current+direction)))

    def scrub(self,ms,finish=False):
        if not self.dragging:
            self.pause()
            self.dragging = True
        index = max(0,min(self.last,ms*30//1000))
        if ms>=self.p.duration-1: index = self.last
        if index!=self.current: self.direction = -1 if index<self.current else 1
        if finish:
            self.dragging = False
            self.p.thumbnail.hide()
        else:
            self.p.thumbnail.target(index)
            if self.displayed==(index,self.preview_width()):
                self.p.thumbnail.preview(index,self.displayed[1],self.p.monitor.layers)
        self.locate(index)

    def stop_navigation(self):
        if self.playing or self.waiting: return self.toggle()
        if self.rate or self.dragging:
            self.pause()
            self.displayed = None
            self.pump()

    def shuttle(self,direction):
        if self.peer is not None: self.peer.pause()
        speed = min(4,abs(self.rate)*2) if self.rate*direction>0 else 1
        self.pause()
        self.direction = direction
        self.rate = speed*direction
        self.origin_frame = self.current
        self.displayed = None
        self.play.setText('Pause')
        self.stats.setText(f'Shuttle   /   {self.rate:+d}×   ·   Audio muted   ·   K to stop')
        self.pump()

    def shuttle_tick(self):
        if not self.rate: return
        index = shuttle_frame(self.origin_frame,self.rate,monotonic()-self.shuttle_epoch,self.last)
        if index!=self.current: self.locate(index)
        if index==(self.last if self.rate>0 else 0): self.stop_navigation()

    def toggle(self):
        if self.peer is not None: self.peer.pause()
        if self.rate or self.dragging: return self.stop_navigation()
        if self.playing or self.waiting:
            # Preserve the sub-frame resume position only on an explicit pause.
            # A scrub has already set a new slider position and must win.
            if self.clock is not None:
                self.p.slider.blockSignals(True)
                self.p.slider.setValue(self.clock.ms)
                self.p.slider.blockSignals(False)
                self.p.position()
            return self.pause()
        if self.sound.isChecked():
            import audio_review,qt_audio_review
            if not qt_audio_review.install(self.p.w,self.p,self.p.note,'miniaudio','audio playback',audio_review.VERSION): return
        if self.p.slider.value()>=self.p.duration-1: self.p.slider.setValue(0)
        self.direction = 1
        self.play.setText('Pause')
        self.waiting = True
        self.displayed = None
        self.fps = self.skipped = self.shown = 0
        self.cadence = Cadence()
        self.stats_at = 0
        self.pump()

    def advance(self,ms=None):
        if not self.playing: return
        if self.clock is not None and ms is None: return
        if self.audit:
            elapsed = int((monotonic()-self.epoch)*30)
            index = self.audit.start+elapsed
            if index>=self.audit.stop: return self.finish_audit()
            ms = (index*1000+29)//30
        if ms is None: ms = self.offset+int((monotonic()-self.epoch)*1000)
        end = ms>=self.p.duration
        index = self.last if end else ms*30//1000
        if index!=self.current or end:
            self.current = index
            self.p.slider.blockSignals(True)
            self.p.slider.setValue(min(self.p.duration-1,ms))
            self.p.slider.blockSignals(False)
            self.p.position()
            if end: self.pause()
            self.pump()
