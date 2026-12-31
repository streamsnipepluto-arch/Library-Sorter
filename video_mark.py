"""One cached RGBA tile shared by the 9:16 preview and encoder."""
import base64
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QImage,QPainter,QFont,QFontMetrics,QColor
import berserk_brand


class Mark:
    def __init__(self,mark,corner,opacity,size,image,prefix,font):
        side = round(1080*size/100)
        logo = None
        if 'Logo' in mark:
            logo = QImage.fromData(base64.b64decode(image),'PNG') if image else QImage(str(berserk_brand.LOGO))
            if logo.isNull(): raise ValueError('Cannot read watermark logo. Choose a new PNG in Brand kit.')
            logo = logo.scaled(side,side,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        face = QFont(font)
        face.setBold(True)
        face.setPixelSize(round(side*.31))
        metrics = QFontMetrics(face)
        text = metrics.elidedText(prefix,Qt.ElideRight,510) if mark!='Logo' else ''
        gap = 14 if logo and text else 0
        width = (logo.width() if logo else 0)+gap+(metrics.horizontalAdvance(text)+32 if text else 0)
        height = max(logo.height() if logo else 0,metrics.height()+18 if text else 0)
        self.x = 62 if corner.endswith('left') else 1080-132-width
        self.y = 122 if corner.startswith('Top') else 1640-height
        self.tile = QImage(width,height,QImage.Format_RGBA8888)
        self.tile.fill(Qt.transparent)
        p = QPainter(self.tile)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            x = 0
            if logo:
                p.drawImage(0,(height-logo.height())//2,logo)
                x = logo.width()+gap
            if text:
                h = metrics.height()+18
                rect = QRectF(x,(height-h)/2,width-x,h)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0,0,0,190))
                p.drawRoundedRect(rect,10,10)
                p.setPen(Qt.white)
                p.setFont(face)
                p.drawText(rect,Qt.AlignCenter,text)
            p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            p.fillRect(self.tile.rect(),QColor(0,0,0,round(255*opacity/100)))
        finally:
            p.end()
        self.layer = None

    def paint(self,target):
        scale = target.width()/1080
        p = QPainter(target)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(self.x*scale,self.y*scale,self.tile.width()*scale,self.tile.height()*scale),self.tile)
        finally:
            p.end()

    def burn(self,image):
        if self.layer is None:
            from PIL import Image
            self.layer = Image.frombytes('RGBA',(self.tile.width(),self.tile.height()),bytes(self.tile.constBits()))
        image.paste(self.layer,(self.x,self.y),self.layer)
