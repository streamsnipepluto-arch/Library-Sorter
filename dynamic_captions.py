"""Build captions on the edited clock and paint identical 1080px overlays."""
from bisect import bisect_left,bisect_right

STYLES = ('Off','Subtitles','Highlight','One word')
POSITIONS = ('Lower','Middle','Upper')


def plan(edit,evidence):
    """Remap intact source words through reorders and removed intervals."""
    source = (evidence or {}).get('words',[])
    starts = [a for a,_,_ in source]
    mapped = []
    for a,b,origin in edit.ranges:
        for i in range(bisect_left(starts,origin),bisect_left(starts,origin+b-a)):
            t,u,word = source[i]
            if t<u<=origin+b-a and word.strip():
                mapped.append([a+t-origin,a+u-origin,word.strip()])
    starts = [w[0] for w in mapped]
    words = []
    estimated = 0
    for n,(a,b,text) in enumerate(edit.cues):
        tokens = text.split()
        if not tokens or b<=a: continue
        line = mapped[bisect_left(starts,a):bisect_left(starts,b)]
        if [w[2] for w in line]!=tokens or line[-1][1]>b:
            estimated += 1
            weights = [max(2,len(token)) for token in tokens]
            total = sum(weights)
            offset = 0
            line = []
            for token,weight in zip(tokens,weights):
                start = a+(b-a)*offset/total
                offset += weight
                line.append([start,a+(b-a)*offset/total,token])
        words.extend([t,u,word,n] for t,u,word in line)
    return words,estimated


class Overlay:
    def __init__(self,words,style,position,font='Arial'):
        from PySide6.QtGui import QFont,QFontMetrics
        self.style = style
        self.center = (1410,960,460)[POSITIONS.index(position)]
        self.font = QFont(font)
        self.font.setBold(True)
        self.font.setPixelSize({'Subtitles':58,'Highlight':76,'One word':108}[style])
        metrics = QFontMetrics(self.font)
        self.pages = []
        self.last = self.cached = None
        lines = []
        for word in words:
            if (not lines or word[3]!=lines[-1][-1][3] or word[0]-lines[-1][-1][1]>500
                    or style=='One word'):
                lines = [[]]
                self.pages.append(lines)
            line = lines[-1]
            if line and sum(metrics.horizontalAdvance(w[2])+38 for w in line+[word])>910:
                if len(lines)==2:
                    lines = []
                    self.pages.append(lines)
                lines.append([])
            lines[-1].append(word)
        for page in self.pages:
            if len(page)!=2: continue
            words = page[0]+page[1]
            widths = [metrics.horizontalAdvance(w[2])+38 for w in words]
            def imbalance(i):
                return abs(sum(widths[:i])-sum(widths[i:]))
            split = min(range(1,len(words)),key=imbalance)
            page[:] = [words[:split],words[split:]]
        self.starts = [page[0][0][0] for page in self.pages]

    def get(self,ms):
        index = bisect_right(self.starts,ms)-1
        if index<0: return None
        page = self.pages[index]
        if ms>=page[-1][-1][1]: return None
        active = next((w[0] for line in page for w in line if w[0]<=ms<w[1]),None)
        key = index,active if self.style=='Highlight' else None
        if self.last!=key:
            self.cached = self.draw(page,key[1])
            self.last = key
        return self.cached

    def draw(self,page,active):
        from PySide6.QtCore import Qt,QRectF
        from PySide6.QtGui import QImage,QPainter,QColor,QFontMetrics
        step = self.font.pixelSize()+42
        height = step*len(page)
        tile = QImage(1080,height,QImage.Format_RGBA8888)
        tile.fill(Qt.transparent)
        brush = QPainter(tile)
        try:
            brush.setRenderHint(QPainter.Antialiasing)
            brush.setFont(self.font)
            metrics = QFontMetrics(self.font)
            for i,line in enumerate(page):
                widths = [metrics.horizontalAdvance(w[2])+38 for w in line]
                scale = min(1,910/sum(widths))
                brush.save()
                brush.translate(540,i*step+step/2)
                brush.scale(scale,scale)
                x = -sum(widths)/2
                brush.setPen(Qt.NoPen)
                brush.setBrush(QColor(0,0,0,215))
                brush.drawRoundedRect(QRectF(x,-step/2+3,sum(widths),step-6),16,16)
                for (start,_,text,_),width in zip(line,widths):
                    rect = QRectF(x,-step/2+3,width,step-6)
                    if active==start:
                        brush.setPen(Qt.NoPen)
                        brush.setBrush(Qt.white)
                        brush.drawRoundedRect(rect,16,16)
                    brush.setPen(Qt.black if active==start else Qt.white)
                    brush.drawText(rect,Qt.AlignCenter,text)
                    x += width
                brush.restore()
        finally:
            brush.end()
        return tile,self.center-height//2

    def burn(self,image,ms):
        from PIL import Image
        result = self.get(ms)
        if result:
            tile,y = result
            layer = Image.frombytes('RGBA',(tile.width(),tile.height()),bytes(tile.constBits()))
            image.paste(layer,(0,y),layer)
