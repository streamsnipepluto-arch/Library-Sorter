"""Search and export the current cut with local transcript history."""
import json
import transcript_library as library
from PySide6.QtWidgets import QInputDialog
from pathlib import Path

from PySide6.QtCore import Qt,QProcess
from PySide6.QtWidgets import (QComboBox,QDialog,QFileDialog,QLineEdit,QListWidget,
                                QListWidgetItem,QVBoxLayout,QWidget)
import cut_speech as speech
import qt_audio_review
import qt_media
from qt_tools import label,row


def worker(parent,request):
    downloading = request.get('download')
    voices = request.get('voices')
    model = 'WeSpeaker' if voices else 'Whisper Base'
    box = QDialog(parent)
    box.setWindowTitle('Berserk Studios   /   Speech recognition')
    box.setMinimumWidth(390)
    body = QVBoxLayout(box)
    status = label(body,f'Downloading {model}…' if downloading else f'Loading {model}…')
    parent.w.button(body,'Cancel',box.reject)
    result = {}
    process = QProcess(box)
    process.setStandardErrorFile(QProcess.nullDevice())
    def read():
        while process.canReadLine():
            try: message = json.loads(bytes(process.readLine()))
            except ValueError: continue
            if 'at' in message:
                if voices: status.setText(f"Comparing voices · {message['at']} / {message['total']}")
                else: status.setText('Transcribing   '+speech.stamp(message['at'])+' / '+speech.stamp(message['total']))
            else: result.update(message)
    process.readyReadStandardOutput.connect(read)
    process.finished.connect(lambda *_:box.accept())
    process.errorOccurred.connect(lambda *_:box.accept())
    process.start(str(qt_media.PYTHON),['-I','-B',str(qt_media.ROOT/'cut_speech.py')])
    process.write(json.dumps(request).encode()+b'\n')
    process.closeWriteChannel()
    ok = box.exec()
    if process.state()!=QProcess.NotRunning:
        process.kill()
        process.waitForFinished(3000)
    read()
    box.deleteLater()
    if not ok: return None
    if ('ready' if downloading else 'groups' if voices else 'cues') not in result:
        reason = result.get('error','Worker stopped')
        raise ValueError(('Model download failed. Check connection and free space.' if downloading else
                          f'{model} failed. Check media and the local model.')+' ('+reason+')')
    return result


class Panel(QWidget):
    def __init__(self,preview):
        super().__init__(preview)
        self.preview = preview
        self.revision = self.ensure_revision = self.record = self.previous = None
        self.cues = []
        self.setMinimumWidth(310)
        self.setMaximumWidth(410)
        body = QVBoxLayout(self)
        body.setContentsMargins(6,0,0,0)
        head = row(body)
        self.language = QComboBox()
        for name,code in [('Auto detect',None),('English','en'),('Spanish','es'),('French','fr'),
                          ('German','de'),('Italian','it'),('Japanese','ja'),('Portuguese','pt')]:
            self.language.addItem(name,code)
        head.addWidget(self.language)
        self.start = preview.w.button(head,'Transcribe',self.transcribe,'primary')
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search transcript')
        self.search.textChanged.connect(self.filter)
        body.addWidget(self.search)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setStyleSheet('QListWidget::item {padding: 7px; border-bottom: 1px solid #343436;}')
        self.list.itemClicked.connect(self.jump)
        self.list.itemActivated.connect(self.jump)
        body.addWidget(self.list,1)
        self.note = label(body,'Local recognition · Review before export.')
        line = row(body)
        self.count = label(line,'')
        line.addStretch()
        self.exports = [preview.w.button(line,'Export '+ext.upper(),lambda e=ext:self.save(e))
                        for ext in ('srt','vtt')]
        edit = row(body)
        self.correct = preview.w.button(edit,'Edit line…',self.edit)
        self.undo = preview.w.button(edit,'History…',self.restore)
        from qt_speakers import analyze,manage
        tools = row(body)
        self.voices = preview.w.button(tools,'Group speakers…',lambda:analyze(self))
        preview.w.button(tools,'Voice profiles…',lambda:manage(preview))
        from qt_dialogue_edit import editor
        self.assemble = preview.w.button(edit,'Edit by text…',lambda:editor(self))
        from qt_dialogue_cleanup import review
        self.cleanup = preview.w.button(body,'Clean up dialogue…',lambda:review(self))
        self.list.currentRowChanged.connect(lambda i:self.correct.setEnabled(i>=0))
        self.replace([],0)

    def bind(self,revision,ensure=None):
        self.revision,self.ensure_revision = revision,ensure
        self.reload()

    def source(self):
        return library.key(self.preview.seq.rows,self.preview.mix)

    def reload(self):
        self.replace([],0)
        if self.revision:
            record = library.latest(self.preview.w.directory,self.revision.project,self.source())
            if record: self.show_record(record)

    def show_record(self,record):
        self.replace(record.cues,record.missing,record.speakers)
        self.record = record
        self.voices.setEnabled(True)
        self.assemble.setEnabled(True)
        self.cleanup.setEnabled(True)
        self.previous = library.latest(self.preview.w.directory,self.revision.project,self.source(),record.id)
        self.undo.setEnabled(bool(self.previous))
        self.language.setCurrentIndex(max(0,self.language.findData(record.language)))
        self.start.setText('Transcribe again')
        if not record.missing: self.note.setText('Saved locally · Select a line to seek or edit.')

    def persist(self,cues,speakers,language,missing,timing=None):
        if timing is None and self.record: timing = self.record.id
        record = library.save(self.preview.w.directory,self.revision,self.source(),language,missing,
                              cues,speakers,self.record.id if self.record else None,timing)
        self.show_record(record)

    def restore(self):
        if not self.previous: return
        versions = library.versions(self.preview.w.directory,self.revision.project,self.source())
        choices = [f'Version {n}   ·   Cut #{rev}   ·   {date}' for n,rev,date in versions[1:]]
        selected,ok = QInputDialog.getItem(self,'Transcript history',
                    'Restore as a new version. All earlier text will stay available.',choices,0,False)
        if not ok: return
        number = versions[1+choices.index(selected)][0]
        r = library.latest(self.preview.w.directory,self.revision.project,self.source(),number+1)
        if r and r.id==number: self.persist(r.cues,r.speakers,r.language,r.missing,r.id)

    def edit(self):
        i = self.list.currentRow()
        if i<0: return
        self.preview.pause()
        a,b,text = self.cues[i]
        text,ok = QInputDialog.getText(self,'Correct caption','Dialogue',text=text)
        if not ok or not text.strip(): return
        name,ok = QInputDialog.getText(self,'Speaker label','Speaker (optional)',text=self.speakers[i])
        if not ok: return
        cues,names = list(self.cues),list(self.speakers)
        cues[i] = [a,b,text.strip()]
        names[i] = name.strip()
        if self.record: self.persist(cues,names,self.record.language,self.record.missing)
        else: self.replace(cues,self.missing,names)
        self.list.setCurrentRow(i)

    def labelled(self):
        return [(a,b,(name+' — ' if name else '')+text)
                for (a,b,text),name in zip(self.cues,self.speakers)]

    def replace(self,cues,missing,speakers=None):
        self.record = self.previous = None
        self.undo.setEnabled(False)
        self.voices.setEnabled(False)
        self.assemble.setEnabled(False)
        self.cleanup.setEnabled(False)
        self.correct.setEnabled(False)
        self.start.setText('Transcribe')
        self.speakers = speakers or ['']*len(cues)
        self.missing = missing
        self.cues = cues
        self.list.clear()
        self.search.clear()
        for i,(a,b,text) in enumerate(self.labelled()):
            item = QListWidgetItem(speech.stamp(a)+'  –  '+speech.stamp(b)+'\n'+text)
            item.setData(Qt.UserRole,i)
            self.list.addItem(item)
        for btn in self.exports: btn.setEnabled(bool(cues))
        self.filter()
        self.note.setText(f'{missing} shots missing audio · Review gaps.' if missing else
                          'Check names and timing before export.' if cues else 'Local recognition · Full cut')

    def filter(self):
        query = self.search.text().casefold().strip()
        found = 0
        for i,(_,_,text) in enumerate(self.labelled()):
            match = query in text.casefold()
            self.list.item(i).setHidden(not match)
            found += int(match)
        self.count.setText(f'{found} / {len(self.cues)}' if self.cues else '')

    def jump(self,item):
        self.preview.seek(self.cues[item.data(Qt.UserRole)][0])

    def transcribe(self):
        p = self.preview
        p.pause()
        folder = Path(p.w.directory)/'speech-models'/'whisper-base'
        needed = not speech.ready(folder)
        if needed and not p.w.confirm('Set up local speech recognition?',
                'Download Whisper Base (about 150 MB) from Hugging Face? The engine installs separately. '
                'Audio stays on this computer. Transcripts are stored with saved rough cuts.'):
            return
        if not qt_audio_review.install(p.w,p,self.note,'pillow-heif','media decoding',qt_media.PACKAGES['pillow-heif']): return
        if not qt_audio_review.install(p.w,p,self.note,'faster-whisper','local transcription',speech.VERSION): return
        if needed and not worker(p,dict(folder=str(folder),download=True)): return
        if self.record and not p.w.confirm('Transcribe again?',
                'This cut has a transcript. Save new recognition as another version?'): return
        if self.ensure_revision:
            rev = self.ensure_revision()
            if not rev: return
            self.revision = rev
        result = worker(p,dict(folder=str(folder),rows=p.seq.rows,mix=p.mix,language=self.language.currentData()))
        if result is None: return
        if not result['cues']:
            self.note.setText(('Audio unavailable in one or more shots.' if result['missing'] else 'No speech detected. Check the mix and language.')+
                              (' Previous transcript kept.' if self.cues else ''))
            return
        cues = result['cues']
        if self.revision:
            try: self.persist(cues,['']*len(cues),self.language.currentData(),result['missing'],result.get('timing',{}))
            except Exception:
                self.replace(cues,result['missing'])
                self.note.setText('Save failed · Export before closing.')
                raise
        else: self.replace(cues,result['missing'])

    def save(self,ext):
        path,_ = QFileDialog.getSaveFileName(self,'Save all captions','Rough-cut.'+ext,
                    f'Subtitles (*.{ext})',options=QFileDialog.DontConfirmOverwrite)
        if not path: return
        if not path.lower().endswith('.'+ext): path += '.'+ext
        try: speech.export(Path(path),self.labelled())
        except FileExistsError:
            self.note.setText('File exists. Choose another name.')
            return
        self.note.setText(f'Exported all {len(self.cues)} captions.')
