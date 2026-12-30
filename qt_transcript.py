"""Search and export the current cut without persisting speech in project history."""
import json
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
    box = QDialog(parent)
    box.setWindowTitle('Berserk Studios   /   Speech recognition')
    box.setMinimumWidth(390)
    body = QVBoxLayout(box)
    status = label(body,'Downloading Whisper Base…' if downloading else 'Loading local speech model…')
    parent.w.button(body,'Cancel',box.reject)
    result = {}
    process = QProcess(box)
    process.setStandardErrorFile(QProcess.nullDevice())
    def read():
        while process.canReadLine():
            try: message = json.loads(bytes(process.readLine()))
            except ValueError: continue
            if 'at' in message:
                status.setText('Transcribing   '+speech.stamp(message['at'])+' / '+speech.stamp(message['total']))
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
    if ('ready' if downloading else 'cues') not in result:
        reason = result.get('error','Worker stopped')
        raise ValueError(('Model download failed. Check connection and free space.' if downloading else
                          'Transcription failed. Check media and the local model.')+' ('+reason+')')
    return result


class Panel(QWidget):
    def __init__(self,preview):
        super().__init__(preview)
        self.preview = preview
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
        self.replace([],0)

    def replace(self,cues,missing):
        self.cues = cues
        self.list.clear()
        self.search.clear()
        for i,(a,b,text) in enumerate(cues):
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
        for i,(_,_,text) in enumerate(self.cues):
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
                'Audio stays on this computer. Export subtitles before closing preview or changing the mix.'):
            return
        if not qt_audio_review.install(p.w,p,self.note,'pillow-heif','media decoding',qt_media.PACKAGES['pillow-heif']): return
        if not qt_audio_review.install(p.w,p,self.note,'faster-whisper','local transcription',speech.VERSION): return
        if needed and not worker(p,dict(folder=str(folder),download=True)): return
        result = worker(p,dict(folder=str(folder),rows=p.seq.rows,mix=p.mix,language=self.language.currentData()))
        if result is None: return
        if not result['cues']:
            self.note.setText(('Audio unavailable in one or more shots.' if result['missing'] else 'No speech detected. Check the mix and language.')+
                              (' Previous transcript kept.' if self.cues else ''))
            return
        self.replace(result['cues'],result['missing'])

    def save(self,ext):
        path,_ = QFileDialog.getSaveFileName(self,'Save all captions','Rough-cut.'+ext,
                    f'Subtitles (*.{ext})',options=QFileDialog.DontConfirmOverwrite)
        if not path: return
        if not path.lower().endswith('.'+ext): path += '.'+ext
        try: speech.export(Path(path),self.cues)
        except FileExistsError:
            self.note.setText('File exists. Choose another name.')
            return
        self.note.setText(f'Exported all {len(self.cues)} captions.')
