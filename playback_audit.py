"""Bounded video-only audit. Qt paint completion is not display scanout."""
from collections import Counter
from math import ceil
import platform
from time import monotonic
import json


class Audit:
    def __init__(self, start, stop, width, now=None):
        if not 0 < stop-start <= 300:
            raise ValueError('Choose a range of up to 300 frames.')
        self.start, self.stop = start, stop
        self.width = width
        self.requested = monotonic() if now is None else now
        self.paints = {}
        self.devices = set()
        self.backends = set()
        self.peak = 0
        self.transports = set()

    def painted(self, index, layers, backend, now=None):
        if self.start <= index < self.stop and index not in self.paints:
            self.paints[index] = (monotonic() if now is None else now, layers)
            self.backends.add(backend)

    def result(self, epoch, now):
        import berserk_brand
        target = self.stop-self.start
        duration = max(now-epoch,target/30)
        samples = list(self.paints.values())
        times = [epoch]+[t for t,_ in samples]+[now]
        gaps = sorted(1000*(b-a) for a,b in zip(times,times[1:]))
        missed = target-len(samples)
        p95 = gaps[ceil(.95*len(gaps))-1]
        fps = len(samples)/duration
        if not any(n for _,n in samples):
            status = 'No visible video measured'
        elif len(samples)<30:
            status = 'Too few frames for a rating'
        elif any(n==0 for _,n in samples):
            status = 'Includes gaps · retry on continuous footage'
        elif missed/target>.02 or fps<29 or p95>50 or gaps[-1]>100:
            status = 'Uneven playback · try a lower resolution'
        else:
            status = 'Smooth playback'
        return dict(version=berserk_brand.VERSION, system=platform.system(), architecture=platform.machine(),
                    measurement='Qt paint completion, video only', assessment=status,
                    start_frame=self.start, target_frames=target, painted_frames=len(samples),
                    missed_frames=missed, fps=round(fps,2), seconds=round(duration,3),
                    first_paint_ms=round(1000*(samples[0][0]-self.requested),1) if samples else None,
                    p95_gap_ms=round(p95,1), longest_gap_ms=round(gaps[-1],1),
                    resolution=self.width*9//16, cache_peak_bytes=self.peak,
                    layers_by_count=dict(sorted(Counter(n for _,n in samples).items())),
                    decoders=sorted(self.devices), compositors=sorted(self.backends),
                    transport=sorted(self.transports))


def show_report(parent, result):
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QPushButton,QFileDialog,QMessageBox
    from PySide6.QtGui import QPixmap
    import berserk_brand
    box = QDialog(parent)
    box.setWindowTitle('Berserk Studios  /  Playback audit')
    body = QVBoxLayout(box)
    logo = QLabel()
    logo.setPixmap(QPixmap(str(berserk_brand.LOGO)).scaledToHeight(46))
    body.addWidget(logo)
    title = QLabel(result['assessment'])
    title.setObjectName('brand')
    body.addWidget(title)
    r = result
    info = [
        f"{r['fps']} fps   /   {r['painted_frames']} of {r['target_frames']} painted   /   {r['missed_frames']} missed",
        f"First paint   {r['first_paint_ms']} ms" if r['painted_frames'] else 'No paint events',
        f"95th percentile gap   {r['p95_gap_ms']} ms   /   Longest   {r['longest_gap_ms']} ms",
        f"{r['resolution']}p   /   {', '.join(r['compositors'])}   /   {', '.join(r['decoders'])}",
        f"Peak frame cache   {r['cache_peak_bytes']/1048576:.1f} MiB   /   {', '.join(r['transport'])}",
        'Video only · Qt paint timing · 30 fps target',
    ]
    for line in info: body.addWidget(QLabel(line))
    def save():
        path,_ = QFileDialog.getSaveFileName(box,'Save new report','Playback-audit.json','JSON (*.json)')
        if not path: return
        try:
            with open(path,'x',encoding='utf8') as out: json.dump(result,out,indent=2)
        except FileExistsError:
            QMessageBox.warning(box,'File exists','Choose a new name to keep the previous report.')
        except OSError as exc:
            QMessageBox.warning(box,'Save failed',str(exc))
        else:
            button.setText('Saved · Save another copy…')
    button = QPushButton('Save report…')
    button.clicked.connect(save)
    body.addWidget(button)
    close = QPushButton('Close')
    close.clicked.connect(box.accept)
    body.addWidget(close)
    box.finished.connect(box.deleteLater)
    box.open()
