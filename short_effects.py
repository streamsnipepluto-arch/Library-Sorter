"""Stateless portrait effects on the existing edit clock, before titles and captions."""
from bisect import bisect_right
import short_grade

TRANSITIONS = ('Cut','Auto','Dip to black','Shutter','Zoom')
LOOKS = ('Natural','Monochrome','Warm','Cool')
DEFAULT = dict(transition='Cut',duration=400,look='Natural',vignette=0,push=0,grade=None)


def settings(options):
    spec = dict(DEFAULT,**(options or {}))
    if spec.keys()!=DEFAULT.keys() or spec['transition'] not in TRANSITIONS or spec['look'] not in LOOKS:
        raise ValueError('Unknown effect or transition.')
    for key,low,high in [('duration',150,900),('vignette',0,80),('push',0,12)]:
        if type(spec[key])!=int or not low<=spec[key]<=high:
            raise ValueError('Check the effect settings.')
    spec['grade'] = short_grade.validate(spec['grade'])
    if not spec['grade'] and spec['transition']=='Cut' and spec['look']=='Natural' and not (spec['push'] or spec['vignette']):
        return None
    return spec


class Effects:
    def __init__(self,rows,options):
        self.spec = settings(options) or DEFAULT
        self.events = []
        self.shots = []
        mode = self.spec['transition']
        for i,row in enumerate(rows):
            at = row['start']
            if i:
                prev = rows[i-1]
                same = row.get('item')==prev.get('item')
                if same and row.get('item') and prev['trim']+at-prev['start']==row['trim']:
                    self.shots[-1][1] = row['end']
                    continue
                length = min(at-prev['start'],row['end']-at)
                if (mode!='Cut' and length>=240 and prev.get('item') and row.get('item')
                        and (mode!='Auto' or length>=600)):
                    kind = mode
                    if mode=='Auto':
                        kind = 'Zoom' if same or length<1000 else 'Dip to black' if length>=2200 else 'Shutter'
                    radius = min(self.spec['duration']/2,length*.30)
                    self.events.append((at,radius,kind))
            self.shots.append([at,row['end']])
        self.cuts = [event[0] for event in self.events]
        self.starts = [a for a,b in self.shots]

    def state(self,ms):
        i = max(0,bisect_right(self.starts,ms)-1)
        a,b = self.shots[i]
        zoom = 1+self.spec['push']/100*max(0,min(1,(ms-a)/(b-a)))
        pos = bisect_right(self.cuts,ms)
        for at,radius,kind in self.events[max(0,pos-1):pos+1]:
            x = 1-abs(at-ms)/radius
            if x>0:
                amount = x*x*(3-2*x)
                if kind=='Zoom': zoom *= 1+.20*amount
                return zoom,kind,amount
        return zoom,'Cut',0

    def needed(self,ms):
        return bool(self.spec['grade']) or self.spec['look']!='Natural' or self.spec['vignette'] or self.spec['push'] or self.state(ms)[2]

    def paint(self,source,ms,graded=False):
        from PySide6.QtCore import QRectF,Qt
        from PySide6.QtGui import QImage,QPainter,QColor,QRadialGradient
        if self.spec['grade'] and not graded:
            source = short_grade.qt(short_grade.apply(short_grade.rgb(source),self.spec['grade']))
        w,h = source.width(),source.height()
        out = QImage(w,h,QImage.Format_RGB32)
        zoom,kind,amount = self.state(ms)
        look = self.spec['look']
        if look=='Monochrome': source = source.convertToFormat(QImage.Format_Grayscale8)
        p = QPainter(out)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(0,0,w,h),source,QRectF((w-w/zoom)/2,(h-h/zoom)/2,w/zoom,h/zoom))
            if look in ('Warm','Cool'):
                p.setCompositionMode(QPainter.CompositionMode_SoftLight)
                p.fillRect(out.rect(),QColor(255,161,68,84) if look=='Warm' else QColor(46,160,241,84))
                p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            if self.spec['vignette']:
                p.save()
                p.scale(w,h)
                gradient = QRadialGradient(.5,.5,.71)
                gradient.setColorAt(.25,Qt.transparent)
                gradient.setColorAt(1,QColor(0,0,0,round(self.spec['vignette']*2.55)))
                p.fillRect(QRectF(0,0,1,1),gradient)
                p.restore()
            if kind=='Dip to black':
                p.fillRect(out.rect(),QColor(0,0,0,round(amount*255)))
            elif kind=='Shutter':
                depth = round(h*amount/2)
                p.fillRect(0,0,w,depth,Qt.black)
                p.fillRect(0,h-depth,w,depth,Qt.black)
        finally: p.end()
        return out

    def render(self,image,ms):
        if not self.needed(ms): return image
        from PySide6.QtGui import QImage
        from PIL import Image
        if self.spec['grade']:
            image = short_grade.apply(image,self.spec['grade'])
            if self.spec['look']=='Natural' and not self.spec['vignette'] and self.state(ms)==(1,'Cut',0):
                return image
        w,h = image.size
        raw = image.convert('RGB').tobytes()
        source = QImage(raw,w,h,w*3,QImage.Format_RGB888)
        result = self.paint(source,ms,graded=True).convertToFormat(QImage.Format_RGBA8888)
        return Image.frombytes('RGB',(w,h),bytes(result.constBits()),'raw','RGBX')
