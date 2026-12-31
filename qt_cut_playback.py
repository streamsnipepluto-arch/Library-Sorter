"""Preview the exact source choices currently visible in the rough cut editor."""
import base64
from pathlib import Path
import cut_mix
import dialogue
from PySide6.QtWidgets import QComboBox,QLineEdit
from PySide6.QtWidgets import QFileDialog,QSpinBox,QWidget
import json
from time import monotonic

from PySide6.QtCore import Qt,QProcess,QTimer,QEvent
from PySide6.QtGui import QPixmap,QShortcut
from PySide6.QtWidgets import QDialog,QCheckBox,QLabel,QSlider,QVBoxLayout,QSizePolicy

import audio_review
import berserk_brand as brand
from cut_playback import Sequence
import qt_audio_review
import qt_media
from qt_tools import label,row


def clock(ms):
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'


class Preview(QDialog):
    def __init__(self,w,parent,bundle,parts,index,mix=None,changed=None,edit=None):
        super().__init__(parent)
        self.w = w
        self.seq = Sequence(bundle,parts)
        self.audio_seq = Sequence(bundle,edit.audio_parts) if edit and edit.audio_parts else self.seq
        self.fades = edit.fades if edit else ()
        self.setObjectName('cutPlayback')
        self.setWindowTitle('Berserk Studios   /   Rough cut playback')
        self.resize(min(w.width()-40,1060),min(w.height()-40,760))
        self.decoder = self.player = self.pending = self.sent = None
        self.generation = 0
        self.shot = -1
        self.silent = set()
        self.bad = None
        self.image = QPixmap()
        self.music = None
        self.effects = self.effect_engine = None
        self.mark_spec = self.mark = None
        self.caption_spec = self.overlay = None
        self.paths = None
        self.framing = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        body = QVBoxLayout(self)
        body.setContentsMargins(18,14,18,14)
        body.setSpacing(10)
        header = row(body)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(brand.LOGO)).scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        header.addWidget(logo)
        label(header,'BERSERK\nS T U D I O S','brand').setWordWrap(False)
        header.addSpacing(16)
        self.heading = label(header,'Dialogue preview' if edit else 'Rough cut playback','title')
        header.addStretch()
        self.angle = label(header,'','brand')
        self.canvas = QLabel()
        self.canvas.installEventFilter(self)
        self.canvas.setAlignment(Qt.AlignCenter)
        self.canvas.setStyleSheet('background:black;color:#dddddf;font-size:18px;')
        self.canvas.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.canvas.setMinimumHeight(140)
        from qt_transcript import Panel
        stage = row(body)
        body.setStretchFactor(stage,1)
        stage.addWidget(self.canvas,1)
        self.transcript = Panel(self)
        stage.addWidget(self.transcript)
        self.transcript.hide()
        self.transcript.search.installEventFilter(self)
        captions = w.button(header,"Transcript",lambda:self.transcript.setVisible(self.transcript.isHidden()))
        captions.setCheckable(True)
        self.captions = captions
        from qt_rough_cut import Strip
        import rough_cut
        self.strip = Strip(tuple(g.camera for g in bundle.groups))
        self.strip.parts = self.strip.cuts = rough_cut.shots(parts)
        self.strip.starts = [p.start for p in self.strip.parts]
        self.strip.pick = lambda i:self.seek(self.seq.starts[i])
        body.addWidget(self.strip)
        line = row(body)
        self.time = label(line,'','brand')
        self.time.setWordWrap(False)
        line.addStretch()
        self.source = label(line,'')
        self.source.setWordWrap(False)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName('Rough cut playhead')
        self.slider.setRange(0,self.seq.duration)
        self.slider.valueChanged.connect(self.seek)
        body.addWidget(self.slider)
        self.changed = changed
        self.mix = None
        self.mix_tools = QWidget()
        body.addWidget(self.mix_tools)
        mix_body = QVBoxLayout(self.mix_tools)
        mix_body.setContentsMargins(0,0,0,0)
        mixer = row(mix_body)
        if not edit: w.button(mixer,'Choose WAV…',self.choose)
        elif not mix: w.button(mixer,'Export WAV…',self.export_mix)
        self.track = label(mixer,'Continuous master audio')
        mixer.addStretch()
        self.panel = QWidget()
        mixer.addWidget(self.panel)
        from PySide6.QtWidgets import QHBoxLayout
        controls = QHBoxLayout(self.panel)
        controls.setContentsMargins(0,0,0,0)
        def knob(title,limit,unit):
            label(controls,title).setWordWrap(False)
            spin = QSpinBox()
            spin.setRange(-61 if limit==12 else -limit,limit)
            if limit==12: spin.setSpecialValueText('Mute')
            spin.setSuffix(unit)
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(self.adjust)
            controls.addWidget(spin)
            return spin
        self.master = knob('Master',12,' dB')
        self.camera = knob('Camera',12,' dB')
        self.offset = knob('Offset',86400000,' ms')
        self.offset.setToolTip('Positive delays the master. Negative skips the beginning of the WAV.')
        w.button(controls,'Export WAV…',self.export_mix)
        if not edit: w.button(controls,'Remove',lambda:self.configure(None))
        self.sync_panel = QWidget()
        mix_body.addWidget(self.sync_panel)
        sync = QHBoxLayout(self.sync_panel)
        sync.setContentsMargins(0,0,0,0)
        w.button(sync,'Auto sync…',self.synchronize,'primary')
        self.correction = label(sync,'')
        self.correction.setWordWrap(False)
        sync.addStretch()
        self.reset = w.button(sync,'Clear drift',lambda:self.configure(dict(self.mix,ppm=0)))
        self.voice = QWidget()
        mix_body.addWidget(self.voice)
        voice = QHBoxLayout(self.voice)
        voice.setContentsMargins(0,0,0,0)
        label(voice,'Master dialogue').setWordWrap(False)
        self.profile = QComboBox()
        self.profile.addItems(['Off',*dialogue.PROFILES])
        self.profile.currentTextChanged.connect(self.set_profile)
        voice.addWidget(self.profile)
        self.details = label(voice,'')
        self.details.setWordWrap(False)
        voice.addStretch()
        self.bypass = QCheckBox('Bypass in preview')
        self.bypass.toggled.connect(self.compare)
        voice.addWidget(self.bypass)
        if edit and self.seq.duration<=90000:
            import brand_kit
            self.kit = brand_kit.active(w.directory)
            import qt_music,short_montage
            from copy import copy
            from dataclasses import replace
            original = self.seq
            original_parts = self.strip.parts
            original_tracking = None
            def change_music(track):
                import short_music
                nonlocal original_tracking
                bed = short_music.plan(track,original.rows,edit.cues)
                pictures = short_montage.assemble(original.rows,bed)
                montage = pictures is not original.rows
                if montage or self.seq is not original:
                    if self.seq is original:
                        original_tracking = (self.paths,self.framing.currentIndex())
                    self.pause()
                    self.stop('decoder')
                    self.sent = self.pending = None
                    self.shot = -1
                    self.slate('Loading…')
                    self.seq = copy(original) if montage else original
                    if montage:
                        self.seq.rows = pictures
                        self.seq.starts = [r['start'] for r in pictures]
                        visual = [replace(original_parts[r['source_index']],start=original.origin+r['start'],
                                          end=original.origin+r['end']) for r in pictures]
                        self.paths = None
                        if self.framing.currentIndex()==3: self.framing.setCurrentIndex(1)
                        if self.framing.count()>3: self.framing.removeItem(3)
                    else:
                        visual = original_parts
                        self.paths,index = original_tracking
                        if self.paths and self.framing.count()==3:
                            import subject_track
                            self.framing.addItem(subject_track.TRACK)
                        if not self.paths and self.framing.count()>3: self.framing.removeItem(3)
                        self.framing.setCurrentIndex(index)
                    self.strip.parts = self.strip.cuts = visual
                    self.strip.starts = [p.start for p in visual]
                    if self.effects: self.effect_engine = short_effects.Effects(self.seq.rows,self.effects)
                    self.seek(0)
                self.music = bed
                music.setText('Montage ✓' if montage else 'Music ✓' if track else 'Music…')
                self.sound.setText('Listen to mix' if track or self.mix else 'Camera audio')
                self.status.setText('Enable Listen to mix to hear music. Export MP4 includes it.' if track else 'Music removed.')
                if montage: self.status.setText('Montage active. Check lip sync and rerun tracking if needed. Choose Original picture to undo.')
            def choose_music():
                self.pause()
                qt_music.show(w,self,self.music,original.rows,change_music)
            music = w.button(header,'Music…',choose_music)
            import qt_effects,short_effects
            def apply_effects(spec):
                self.effects = spec
                self.effect_engine = short_effects.Effects(self.seq.rows,spec) if spec else None
                effects.setText('Effects ✓' if spec else 'Effects…')
                if spec and not self.framing.currentIndex(): self.framing.setCurrentIndex(1)
                if not self.image.isNull(): self.paint_frame()
            def choose_effects():
                self.pause()
                qt_effects.show(w,self,self.effects,apply_effects,self.seq.rows)
            effects = w.button(line,'Effects…',choose_effects)
        if edit and self.seq.duration<=90000 and edit.cues:
            self.caption_controls(body,edit)
        actions = row(body)
        w.button(actions,'Back to cut',self.reject)
        actions.addStretch()
        if edit:
            import qt_shorts,short_render
            self.framing = QComboBox()
            self.framing.addItems(['Original',short_render.FIT,short_render.CROP])
            self.framing.setCurrentText(edit.framing)
            self.framing.setSizeAdjustPolicy(QComboBox.AdjustToContents)
            actions.addWidget(self.framing)
            if self.seq.duration<=90000 and self.kit.mark!='Off':
                self.branding = QCheckBox('Watermark')
                self.branding.setChecked(True)
                self.branding.toggled.connect(lambda *_:self.w.safe(self.update_mark))
                actions.addWidget(self.branding)
                self.update_mark()
            self.sequences = QCheckBox('Intro / outro')
            if self.seq.duration<=90000 and (self.kit.intro,self.kit.outro)!=('Off','Off'):
                self.sequences.setChecked(True)
                self.sequences.setToolTip('Export only. Preview the animation in Brand kit.')
                actions.addWidget(self.sequences)
            track = w.button(header,'Track subject',lambda:qt_shorts.track(self))
            track.setEnabled(self.seq.duration<=90000)
            track.setToolTip('Analyze this preview locally for automatic 9:16 framing · up to 90 seconds')
            self.tracking = label(header,'')
            self.tracking.setWordWrap(False)
            export = w.button(actions,'Export MP4…',lambda:qt_shorts.export(self))
            def framing_changed(*_):
                self.tracking.clear()
                enabled = self.framing.currentIndex()>0 and self.seq.duration<=90000
                self.sequence_spec = None
                if self.sequences.isChecked():
                    try:
                        self.sequence_spec = brand_kit.sequence(self.kit,self.seq.duration)
                        spec = self.sequence_spec or {}
                        self.sequences.setText(f"Intro {spec.get('intro',0)/1000:g}s / Outro {spec.get('outro',0)/1000:g}s")
                    except ValueError:
                        self.sequences.setText('Over 90s · clear to export')
                        enabled = False
                else: self.sequences.setText('Intro / outro')
                export.setEnabled(enabled)
                if not self.image.isNull(): self.paint_frame()
            self.sequences.toggled.connect(framing_changed)
            self.framing.currentIndexChanged.connect(framing_changed)
            framing_changed()
        self.prev = w.button(actions,'Previous shot',lambda:self.jump(-1))
        self.play = w.button(actions,'Play',self.toggle,'primary')
        self.next = w.button(actions,'Next shot',lambda:self.jump(1))
        actions.addStretch()
        self.sound = QCheckBox('Camera audio')
        self.sound.toggled.connect(self.monitor)
        actions.addWidget(self.sound)
        self.status = label(body,'Space to play or pause. Drag to scrub. Left and right step one second.','guide')
        for key,fn in [('Space',self.toggle),('Left',lambda:self.seek(self.pos-1000)),
                       ('Right',lambda:self.seek(self.pos+1000)),('Home',lambda:self.seek(0))]:
            shortcut = QShortcut(key,self)
            shortcut.activated.connect(fn)
        self.finished.connect(self.shutdown)
        self.finished.connect(self.deleteLater)
        self.configure(mix,False)
        if edit:
            if not mix: self.track.setText('Camera audio')
            if self.fades: self.track.setText(f'{len(self.fades)} crossfades')
            self.sync_panel.hide()
            self.voice.hide()
            for knob in (self.master,self.camera,self.offset): knob.setEnabled(False)
            self.transcript.replace(edit.cues,0,edit.speakers)
            self.transcript.start.hide()
            self.transcript.correct.hide()
            self.transcript.assemble.hide()
            self.transcript.cleanup.hide()
            self.transcript.note.setText('Dialogue edit · Export captions for this sequence.')
            self.captions.click()
            self.status.setText('Enable sound to review transitions. Check picture gaps before export.')
        self.display(parts[index].start-self.seq.origin)
        if hasattr(self,'caption_style'):
            self.caption_position.setCurrentText(self.kit.position)
            self.caption_style.setCurrentText(self.kit.style)

    def update_mark(self):
        import brand_kit
        from video_mark import Mark
        self.mark_spec = self.mark = None
        if hasattr(self,'branding') and self.branding.isChecked():
            spec = self.caption_spec or {}
            self.mark_spec = brand_kit.watermark(self.kit,spec.get('style','Off'),spec.get('position'))
            self.mark = Mark(**self.mark_spec)
        if not self.image.isNull(): self.paint_frame()

    def caption_controls(self,body,edit):
        import dynamic_captions as captions
        line = row(body)
        label(line,'Burn into MP4','brand')
        self.caption_style = QComboBox()
        self.caption_style.addItems(captions.STYLES)
        line.addWidget(self.caption_style)
        self.caption_position = QComboBox()
        self.caption_position.addItems(captions.POSITIONS)
        self.caption_position.setEnabled(False)
        line.addWidget(self.caption_position)
        hint = label(line,'Choose a style for vertical preview and export.')
        line.addStretch()
        def update(*_):
            import dialogue_cleanup
            style = self.caption_style.currentText()
            self.caption_position.setEnabled(style!='Off')
            self.caption_spec = self.overlay = None
            if style=='Off':
                hint.setText('Choose a style for vertical preview and export.')
            else:
                if not self.framing.currentIndex(): self.framing.setCurrentIndex(1)
                if not hasattr(self,'caption_plan'):
                    evidence = dialogue_cleanup.evidence(self.w.directory,edit.transcript_id) if edit.transcript_id else None
                    self.caption_plan = captions.plan(edit,evidence)
                words,estimated = self.caption_plan
                self.caption_spec = dict(words=words,style=style,position=self.caption_position.currentText(),font=self.kit.font)
                self.overlay = captions.Overlay(**self.caption_spec)
                hint.setText(f'Estimated word timing on {estimated} of {len(edit.cues)} lines.' if estimated else 'Using saved word timing.')
            self.update_mark()
        self.caption_style.currentIndexChanged.connect(lambda *_:self.w.safe(update))
        self.caption_position.currentIndexChanged.connect(lambda *_:self.w.safe(update))

    def choose(self):
        self.pause()
        path,_ = QFileDialog.getOpenFileName(self,'Choose continuous audio','','WAV audio (*.wav *.WAV)')
        if path:
            self.configure(dict(item=cut_mix.source(Path(path)),master=0,camera=-61,offset=0))

    def configure(self,mix,notify=True):
        self.pause()
        changed_mix = self.mix!=mix
        self.mix = cut_mix.validate(mix)
        if changed_mix:
            self.transcript.reload()
            if hasattr(self,'timeline'): self.timeline.invalidate()
        self.panel.setVisible(bool(mix))
        self.sync_panel.setVisible(bool(mix))
        self.voice.setVisible(bool(mix))
        name = (mix or {}).get('profile','Off')
        self.profile.blockSignals(True)
        self.profile.setCurrentText(name)
        self.profile.blockSignals(False)
        self.bypass.setEnabled(name!='Off')
        if name=='Off':
            self.bypass.setChecked(False)
            self.details.setText('Original mix')
        else:
            hz,_,boost = dialogue.PROFILES[name]
            self.details.setText(f'{hz} Hz low cut   ·   Auto gain up to +{boost} dB   ·   −1 dBFS limiter')
        if mix:
            ppm = mix.get('ppm',0)
            self.reset.setEnabled(bool(ppm))
            self.correction.setText(f'Clock correction   {ppm:+.3f} ppm   ·   {ppm*self.seq.duration/1e6:+.1f} ms at cut end'
                                    if ppm else 'Fixed offset   ·   Match the master WAV against camera sound')
        self.sound.setText('Listen to mix' if mix else 'Camera audio')
        self.track.setToolTip(mix['item']['rel'] if mix else '')
        self.track.setText(self.track.fontMetrics().elidedText(Path(mix['item']['rel']).name,Qt.ElideMiddle,155)
                           if mix else 'Continuous master audio')
        if mix:
            for key in ('master','camera','offset'):
                spin = getattr(self,key)
                spin.blockSignals(True)
                spin.setValue(mix[key])
                spin.blockSignals(False)
            self.status.setText('Positive offset delays the WAV. Enable Listen to mix for playback. Save a revision to keep settings.')
        else:
            self.sound.setChecked(False)
            self.status.setText('Space to play or pause. Drag to scrub. Left and right step one second.')
        if notify and self.changed: self.changed(mix)

    def adjust(self):
        values = dict(self.mix,master=self.master.value(),camera=self.camera.value(),offset=self.offset.value())
        if values['master']==values['camera']==-61:
            self.configure(self.mix,False)
            self.status.setText('Keep one track audible. Uncheck Listen to mix to mute playback.')
        else: self.configure(values)

    def set_profile(self,name):
        self.pause()
        if name!='Off' and not self.audio_tools():
            self.configure(self.mix,False)
            return
        self.bypass.setChecked(False)
        self.configure(dict(self.mix,profile=name))
        self.status.setText('WAV export uses the selected profile. Save a revision to keep this setting.')

    def compare(self,original):
        playing = self.timer.isActive()
        self.pause()
        self.status.setText('Preview bypassed · Export still uses the selected profile.'
                            if original else 'Preview follows the export settings.')
        if playing: self.toggle()

    def audio_tools(self):
        return qt_audio_review.install(self.w,self,self.status,'numpy','master audio processing')

    def preview_settings(self):
        if self.mix and self.bypass.isChecked(): return dict(self.mix,profile='Off')
        return self.mix

    def needs_numpy(self):
        return self.mix and (self.mix.get('ppm') or self.mix.get('profile','Off')!='Off')

    def sync_tools(self):
        return qt_audio_review.install(self.w,self,self.status,'numpy','master audio sync')

    def synchronize(self):
        from qt_camera_angles import background
        import master_sync
        self.pause()
        if not self.sync_tools(): return
        try:
            hit = background(self,lambda p,c:master_sync.analyze(self.seq.rows,self.mix,p,c))
        except (OSError,ValueError) as error:
            self.status.setText('Sync unchanged · '+str(error))
            return
        if not hit: return self.status.setText('Sync cancelled · Settings unchanged')
        ppm = hit['ppm']
        info = (f"{hit['matches']} of {hit['tested']} windows matched over {hit['span']/1000:.1f} s. "
                f"Median correlation {hit['score']:.2f}.")
        drift = (f"Drift {ppm:+.3f} ppm ({ppm*self.seq.duration/1e6:+.1f} ms by cut end)"
                 if ppm else 'Fixed offset only. This clears any previous drift correction.')
        if self.w.confirm('Apply master sync?',info+f"\nOffset {hit['offset']:+d} ms\n"+drift+
                          '\n\nReplace current timing? Check the beginning and end before saving.'):
            self.configure(dict(self.mix,offset=hit['offset'],ppm=ppm))
            self.status.setText(info+' Check both ends and save a revision.')
        else: self.status.setText('Sync declined · Settings unchanged')

    def export_mix(self):
        from qt_camera_angles import background
        self.pause()
        if self.needs_numpy() and not self.audio_tools(): return
        path,_ = QFileDialog.getSaveFileName(self,'Export stereo mix','Rough-cut-mix.wav','WAV (*.wav)',
                                            options=QFileDialog.DontConfirmOverwrite)
        if not path: return
        if not path.lower().endswith('.wav'): path += '.wav'
        warnings = background(self,lambda p,c:cut_mix.export(Path(path),self.audio_seq.rows,self.mix,p,c,self.fades))
        if warnings is None: return self.status.setText('Mix cancelled.')
        note = ' Peaks clipped.' if 'peak' in warnings else ''
        if warnings-{'peak'}: note += ' Some camera audio unavailable.'
        self.status.setText('Exported '+Path(path).name+'.'+note+' Place at cut start and mute XML camera audio.')

    def eventFilter(self,obj,event):
        if event.type()==QEvent.ShortcutOverride and isinstance(obj,QLineEdit):
            if event.key() in (Qt.Key_Space,Qt.Key_Home,Qt.Key_Left,Qt.Key_Right):
                event.accept()
                return True
        if obj is self.canvas and event.type()==QEvent.Resize and not self.image.isNull():
            self.paint_frame()
        return super().eventFilter(obj,event)

    def paint_frame(self):
        if self.framing and self.framing.currentIndex():
            from PySide6.QtGui import QPainter
            unit = max(1,min(self.canvas.width()//9,self.canvas.height()//16))
            portrait = QPixmap(9*unit,16*unit)
            portrait.fill(Qt.black)
            aspect = Qt.KeepAspectRatio if self.framing.currentIndex()==1 else Qt.KeepAspectRatioByExpanding
            if self.paths and self.framing.currentIndex()==3:
                from PySide6.QtCore import QRectF
                import subject_track
                point = subject_track.at(self.paths[self.shot],self.frame_time)
                self.tracking.setText(point[2])
                x,y,u,v = subject_track.box(self.image.width(),self.image.height(),point)
                brush = QPainter(portrait)
                brush.setRenderHint(QPainter.SmoothPixmapTransform)
                brush.drawPixmap(QRectF(portrait.rect()),self.image,QRectF(x,y,u-x,v-y))
                brush.end()
                self.show_portrait(portrait)
                return
            scaled = self.image.scaled(portrait.size(),aspect,Qt.SmoothTransformation)
            brush = QPainter(portrait)
            brush.drawPixmap((portrait.width()-scaled.width())//2,(portrait.height()-scaled.height())//2,scaled)
            brush.end()
            self.show_portrait(portrait)
        else:
            self.canvas.setPixmap(self.image.scaled(self.canvas.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def show_portrait(self,portrait):
        from PySide6.QtGui import QPainter
        from PySide6.QtCore import QRectF
        if self.effect_engine and self.effect_engine.needed(self.frame_time):
            portrait = QPixmap.fromImage(self.effect_engine.paint(portrait.toImage(),self.frame_time))
        if self.mark: self.mark.paint(portrait)
        result = self.overlay.get(self.frame_time) if self.overlay else None
        if result:
            tile,y = result
            scale = portrait.width()/1080
            brush = QPainter(portrait)
            brush.setRenderHint(QPainter.SmoothPixmapTransform)
            brush.drawImage(QRectF(0,y*scale,portrait.width(),tile.height()*scale),tile)
            brush.end()
        self.canvas.setPixmap(portrait)

    def slate(self,text):
        self.image = QPixmap()
        self.canvas.setText(text)

    def launch(self,key):
        p = QProcess(self)
        setattr(self,key,p)
        p.guard = QTimer(p)
        p.guard.setSingleShot(True)
        p.guard.timeout.connect(lambda:self.fail(key,p,'Media worker timed out.'))
        p.guard.start(30000)
        p.setStandardErrorFile(QProcess.nullDevice())
        p.readyReadStandardOutput.connect(lambda:self.receive(key,p))
        p.finished.connect(lambda *_:self.fail(key,p,'Media worker stopped.'))
        p.errorOccurred.connect(lambda *_:self.fail(key,p,'Cannot run media worker.'))
        p.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'cut_playback.py')])
        return p

    def stop(self,key):
        p = getattr(self,key)
        if p:
            setattr(self,key,None)
            p.guard.stop()
            p.kill()
            p.waitForFinished(500)
            p.deleteLater()

    def fail(self,key,p,text):
        if getattr(self,key) is not p: return
        self.pause()
        if key=='decoder':
            self.stop(key)
            self.sent = self.pending = None
            self.slate('Video unavailable')
        else: self.sound.setChecked(False)
        self.status.setText(text)

    def receive(self,key,p):
        while getattr(self,key) is p and p.canReadLine():
            msg = json.loads(bytes(p.readLine()))
            if 'error' in msg: return self.fail(key,p,msg['error'])
            if key=='player':
                p.guard.start(30000)
                if 'peak' in msg: self.status.setText('Mix clipping · Reduce the levels before exporting.')
                elif 'silent' in msg: self.silent.add(msg['silent'])
                elif 'done' in msg: self.seek(self.seq.duration)
                else: self.display(msg['position'])
                continue
            p.guard.stop()
            generation,shot,when = self.sent
            self.sent = None
            if generation==self.generation and shot==self.shot:
                if 'unavailable' in msg:
                    self.bad = shot
                    self.pending = None
                    self.slate('Footage unavailable · Check original and drive')
                else:
                    self.frame_time = when
                    self.image.loadFromData(base64.b64decode(msg['jpeg']))
                    self.paint_frame()
            self.pump()

    def pump(self):
        if self.sent is not None or self.pending is None: return
        p = self.decoder or self.launch('decoder')
        part = self.seq.rows[self.shot]
        self.sent = self.generation,self.shot,part['start']+self.pending['ms']-part['trim']
        p.guard.start(30000)
        p.write(json.dumps(self.pending).encode()+b'\n')
        self.pending = None

    def monitor(self,enabled):
        self.pause()
        if enabled and ((self.needs_numpy() and not self.audio_tools()) or
                        not qt_audio_review.install(self.w,self,self.status,'miniaudio','audio playback',audio_review.VERSION)):
            self.sound.setChecked(False)

    def pause(self):
        self.timer.stop()
        self.stop('player')
        self.play.setText('Play')

    def shutdown(self):
        self.pause()
        self.stop('decoder')

    def toggle(self):
        if self.timer.isActive(): return self.pause()
        if self.pos>=self.seq.duration: self.seek(0)
        self.play.setText('Pause')
        self.epoch = monotonic()-self.pos/1000
        self.timer.start(33)
        if self.sound.isChecked():
            self.silent.clear()
            p = self.launch('player')
            settings = self.preview_settings()
            earliest = max(0,self.pos-16) if self.fades else self.pos
            if settings and settings.get('profile','Off')!='Off':
                earliest = max(0,(earliest//500-1)*500)
            first = self.audio_seq.locate(earliest)[0]
            request = dict(rows=self.audio_seq.rows[first:],start=self.pos,mix=settings,fades=self.fades,music=self.music)
            p.write(json.dumps(request).encode()+b'\n')

    def tick(self):
        if self.player: return
        ms = round((monotonic()-self.epoch)*1000)
        if ms>=self.seq.duration: self.seek(self.seq.duration)
        else: self.display(ms)

    def jump(self,step):
        i = max(0,min(len(self.seq.rows)-1,self.shot+step))
        self.seek(self.seq.starts[i])

    def seek(self,ms):
        self.pause()
        self.generation += 1
        self.bad = None
        self.display(min(self.seq.duration,max(0,ms)))

    def display(self,ms):
        self.pos = ms
        if hasattr(self,"timeline"): self.timeline.follow(ms)
        self.slider.blockSignals(True)
        self.slider.setValue(ms)
        self.slider.blockSignals(False)
        index,part,source = self.seq.locate(ms)
        self.time.setText(clock(ms)+'    /    '+clock(self.seq.duration))
        if index!=self.shot:
            self.bad = None
            self.shot = index
            self.strip.active = index
            self.strip.update()
            self.slate('Loading…')
            self.prev.setEnabled(index>0)
            self.next.setEnabled(index+1<len(self.seq.rows))
            self.angle.setText(f'{index+1} / {len(self.seq.rows)}    ·    '+part['label'])
        if not part['item']:
            self.pending = None
            self.source.setText('Picture gap' if self.mix else 'Silence')
            self.slate('Choose an angle in the editor' if part['label']=='Review' else part['label'])
            return
        muted = '    ·    No camera audio' if part['start'] in self.silent else ''
        self.source.setText(part['name']+'    /    '+clock(source)+muted)
        if self.bad!=index:
            self.pending = dict(item=part['item'],ms=source)
            self.pump()
