"""Isolated, fixed-workload comparison for Tracks automatic mode."""
import json
from math import isfinite
from pathlib import Path
from statistics import median
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

RUNS = 3


def candidates(results):
    passed = {k for k,v in results.items() if v['status']=='Passed'}
    if 'cpu' not in passed: return []
    drawing = 'gl' if 'gl' in passed else 'software'
    keys = ['cpu:software']
    if drawing=='gl': keys.append('cpu:gl')
    keys.extend(k+':'+drawing for k in ('cuda','d3d11va','mapped') if k in passed)
    if drawing=='gl' and 'texture' in passed: keys.append('texture:gl')
    return keys


def profile(key):
    mode,drawing = key.split(':')
    return dict(mode=mode,decode='cuda' if mode in ('mapped','texture') else mode,
                software=drawing=='software')


def summarize(key,trials):
    p = profile(key)
    if not isinstance(trials,list) or len(trials)!=RUNS:
        raise ValueError('Incomplete benchmark')
    for r in trials:
        if (r['automatic_profile']!=p or r['decoders']!=[p['decode'].upper()] or
                r['compositors']!=['CPU' if p['software'] else 'OpenGL']):
            raise ValueError('Decoder or viewer fallback')
        allowed = {'mapped':{'CUDA mapped'},'texture':{'CUDA → GL texture'}}.get(p['mode'],{'Shared view','Pipe'})
        if not isinstance(r['transport'],list) or not r['transport'] or not set(r['transport'])<=allowed:
            raise ValueError('Transfer fallback')
        n = r['painted_frames']
        if (type(n)!=int or not 1<=n<=60 or r['target_frames']!=60 or r['start_frame']!=0
                or r['resolution']!=540 or r['missed_frames']!=60-n
                or r['layers_by_count'] not in ({2:n},{'2':n})):
            raise ValueError('Incomplete layer evidence')
        for field in ('fps','p95_gap_ms','longest_gap_ms','first_paint_ms','seconds'):
            v = r[field]
            if type(v) not in (int,float) or not isfinite(v) or v<0:
                raise ValueError('Invalid timing')
        if (r['seconds']<2 or abs(n/r['seconds']-r['fps'])>.02 or
                r['longest_gap_ms']<r['p95_gap_ms']):
            raise ValueError('Inconsistent timing')
    stats = {k:median(r[k] for r in trials) for k in ('missed_frames','fps','p95_gap_ms','first_paint_ms')}
    stats['worst_gap_ms'] = max(r['longest_gap_ms'] for r in trials)
    return dict(status='Measured',trials=trials,**stats)


def rank(results):
    # Bucket small clock variations. Stable ties preserve reference-first order.
    def score(k):
        r = results[k]
        return (r['missed_frames'],int(r['worst_gap_ms']/10),int(r['p95_gap_ms']/5),
                int(r['first_paint_ms']/25))
    return sorted((k for k,r in results.items() if r['status']=='Measured'),key=score)


def fixture(path):
    import av
    with av.open(str(path),mode='w',format='mp4') as out:
        stream = out.add_stream('libx264',rate=30)
        c = stream.codec_context
        c.width,c.height,c.pix_fmt = 1920,1080,'yuv420p'
        c.options = {'preset':'ultrafast','x264-params':'colorprim=bt709:transfer=bt709:colormatrix=bt709:range=tv'}
        for i in range(60):
            frame = av.VideoFrame(1920,1080,'yuv420p')
            y,u,v = frame.planes
            row = bytes([48])*(i*30)+bytes([205])*120
            y.update(row.ljust(y.line_size,b'0')*y.height)
            for plane in (u,v): plane.update(bytes([128])*plane.buffer_size)
            for packet in stream.encode(frame): out.mux(packet)
        for packet in stream.encode(): out.mux(packet)


def run(key,path):
    if key=='texture:gl':
        import texture_preview
        texture_preview.packages()
    try: fixture(path)
    except Exception: raise SystemExit(2) from None
    from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QSlider,QLabel,QPushButton
    from PySide6.QtCore import QTimer,Qt
    import sorter,volumes,multitrack as mt,qt_layer_live as live

    try:
        uid,rel = volumes.key(path)
        item = dict(uid=uid,rel=rel,signature=json.dumps(sorter.stamp(path)),
                    root=volumes.key(path.parent)[1],identity=list(sorter.folder_id(path.parent)))
    except (ValueError,OSError): raise SystemExit(3) from None

    class Sample(QWidget):
        def button(self,line,title,*args):
            b = QPushButton(title)
            line.addWidget(b)
            return b

        def safe(self,fn): pass
        def position(self): pass

    app = QApplication([])
    w = Sample()
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowTitle('Berserk Studios  /  Playback benchmark  /  '+key)
    w.w,w.duration,w.gpu_profile = w,2000,profile(key)
    w.data = mt.initial([dict(start=0,end=2000,item=item)],None)
    w.data['clips'].append(dict(mt.clip('V2',0,2000,item),opacity=55,size=65,x=95))
    w.slider,w.note = QSlider(),QLabel()
    w.slider.setRange(0,1999)
    w.monitor = live.monitor(w.gpu_profile['software'])
    w.monitor.setFixedSize(640,360)
    layout = QVBoxLayout(w)
    layout.addWidget(w.monitor)
    layout.addWidget(w.note)
    controls = QWidget(w)
    controls.hide()
    trials = []
    def finished(r):
        if r is None: return app.exit(1)
        trials.append(r)
        if len(trials)==RUNS: return app.quit()
        w.slider.setValue(0)
        QTimer.singleShot(0,player.benchmark)
    player = live.Player(w,QHBoxLayout(controls),finished)
    w.show()
    app.processEvents()
    QTimer.singleShot(0,player.benchmark)
    try: app.exec()
    finally: player.shutdown()
    return trials


if __name__=='__main__':
    import tempfile
    with tempfile.TemporaryDirectory(dir=sys.argv[2]) as folder:
        try: trials = run(sys.argv[1],Path(folder).resolve()/'sample.mp4')
        except Exception: raise SystemExit(4) from None
        print(json.dumps(trials))
