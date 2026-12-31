"""Silent monochrome title cards on the same 30 fps clock as the portrait encoder."""
import base64
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QImage,QPainter,QFont,QFontMetrics,QColor
import berserk_brand


class Cards:
    def __init__(self,spec):
        self.spec = spec
        self.tiles = {}
        data = spec['image']
        self.logo = QImage.fromData(base64.b64decode(data),'PNG') if data else QImage(str(berserk_brand.LOGO))
        if self.logo.isNull(): raise ValueError('Cannot read the brand sequence logo.')

    def tile(self,end):
        if end in self.tiles: return self.tiles[end]
        tile = QImage(1080,920,QImage.Format_ARGB32_Premultiplied)
        tile.fill(Qt.transparent)
        p = QPainter(tile)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            logo = self.logo.scaled(530,530,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            p.drawImage((1080-logo.width())//2,300-logo.height()//2,logo)
            p.fillRect(453,605,174,3,Qt.white)
            for text,y,size in [(self.spec['prefix'],650,87),(self.spec['closing_line'] if end else '',766,44)]:
                if not text: continue
                face = QFont(self.spec['font'])
                face.setBold(y==650)
                face.setPixelSize(size)
                width = QFontMetrics(face).horizontalAdvance(text)
                face.setPixelSize(max(28,min(size,int(size*920/max(width,1)))))
                p.setFont(face)
                p.setPen(Qt.white if y==650 else QColor('#cccccc'))
                p.drawText(QRectF(64,y,952,110),Qt.AlignCenter,QFontMetrics(face).elidedText(text,Qt.ElideRight,930))
        finally:
            p.end()
        self.tiles[end] = tile
        return tile

    def frame(self,end,index):
        count = self.spec['outro' if end else 'intro']*30//1000
        if not 0<=index<count: raise ValueError('Frame outside brand sequence.')
        t = index/(count-1)
        x = min(1,t/.32,(1-t)/.22)
        ease = x*x*(3-2*x)
        image = QImage(1080,1920,QImage.Format_RGB888)
        image.fill(Qt.black)
        p = QPainter(image)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.setOpacity(ease)
            p.translate(540,960)
            motion = self.spec['motion']
            if motion=='Focus':
                scale = .86+.12*ease+.045*t
                p.scale(scale,scale)
            elif motion=='Rise':
                p.translate(0,120*(1-ease)*(1 if t<.5 else -1))
            else:
                p.setClipRect(QRectF(-540*ease,-460,1080*ease,920))
            p.drawImage(-540,-460,self.tile(end))
        finally:
            p.end()
        return image

    def picture(self,end,index):
        from PIL import Image
        frame = self.frame(end,index)
        return Image.frombytes('RGB',(1080,1920),bytes(frame.constBits()))
