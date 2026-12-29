"""Interactive storage spheres, with a painter fallback for remote and headless systems."""
from array import array
from math import pi, sin, cos, sqrt
import os

from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import (QColor, QMatrix4x4, QOpenGLContext, QPainter, QPen,
                           QRadialGradient, QSurfaceFormat)
from PySide6.QtWidgets import QWidget
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram
from PySide6.QtOpenGLWidgets import QOpenGLWidget

VERTEX = """
attribute vec3 point;
uniform mat4 transform;
varying vec3 normal;
void main(){normal=point; gl_Position=transform*vec4(point,1.0);}
"""
FRAGMENT = """
#ifdef GL_ES
precision mediump float;
#endif
varying vec3 normal;
void main(){
    vec3 n = normalize(normal);
    float rim = pow(1.0-abs(n.z),2.0);
    float light = max(dot(n,normalize(vec3(-0.5,0.7,0.4))),0.0);
    float grid = smoothstep(0.97,1.0,cos(n.y*50.0));
    float l = 0.12+0.64*light+rim*0.8+grid*0.09;
    gl_FragColor=vec4(l,l,l,1.0);
}
"""


def mesh():
    vertices = array('f')
    for i in range(20):
        for j in range(32):
            for a,b in ((0,0),(1,0),(1,1),(0,0),(1,1),(0,1)):
                lat = pi*((i+a)/20-.5)
                lon = 2*pi*(j+b)/32
                vertices.extend((cos(lat)*cos(lon),sin(lat),cos(lat)*sin(lon)))
    return vertices.tobytes()


class Orbit:
    def setup(self):
        self.setMinimumSize(280,280)
        self.names = []
        self.points = []
        self.selected = -1
        self.angle,self.tilt,self.zoom = 0.,.74,1.
        self.hit = []
        self.gpu = False

    def populate(self,items):
        self.names = [str(name) for name,size in items]
        peak = max([1]+[size for name,size in items])
        self.points = []
        for i,(_,size) in enumerate(items):
            ring,j = divmod(i,10)
            angle = j*2*pi/min(10,len(items)-ring*10)+ring*.36
            radius = .45+ring*.24
            self.points.append((radius*cos(angle),radius*sin(angle),.035+.085*sqrt(size/peak)))
        self.selected = -1
        self.hit = []
        self.update()

    def scene(self):
        data = [(0.,0.,0.,.172,-1)]
        for i,(x,z,r) in enumerate(self.points):
            a = x*cos(self.angle)-z*sin(self.angle)
            b = x*sin(self.angle)+z*cos(self.angle)
            data.append((a,b*sin(self.tilt),b*cos(self.tilt),r,i))
        return sorted(data,key=lambda p:p[2])

    def draw(self,p):
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor('#0c0c0d'))
        w,h = self.width(),self.height()
        scale = min(w,h)*.48*self.zoom/max(1.,.61+.24*((len(self.points)-1)//10))
        center = QPointF(w/2,h/2)
        # Fixed field and range marks make rotation legible on sparse drives.
        p.setPen(QPen(QColor('#363638'),1))
        for k in range(160):
            p.drawPoint(QPointF((k*83.73%101)/101*w,(k*41.6%79)/79*h))
        for k in range(96):
            a = k*2*pi/96
            d = QPointF(cos(a),sin(a))
            p.drawLine(center+d*(scale*.89),center+d*(scale*.89+(6 if k%8==0 else 2)))
        p.setPen(QPen(QColor('#343436'),1))
        for ring in range(max(2,(len(self.points)+9)//10)):
            a = scale*(.45+.24*ring)
            p.drawEllipse(center,a,a*sin(self.tilt))
        self.hit = []
        for x,y,z,r,i in self.scene():
            s = scale*3/(3-z)
            c = center+QPointF(x*s,y*s)
            self.hit.append((i,c,r*s))
            if i>=0:
                p.drawLine(center,c)
        if self.gpu:
            p.beginNativePainting()
            f = self.context().functions()
            f.glEnable(0x0B71)
            f.glClear(0x0100)
            self.program.bind()
            self.buffer.bind()
            self.program.enableAttributeArray(0)
            self.program.setAttributeBuffer(0,0x1406,0,3,12)
            for i,c,r in self.hit:
                m = QMatrix4x4()
                m.ortho(0.,float(w),float(h),0.,-1000.,1000.)
                m.translate(float(c.x()),float(c.y()),float(i+1))
                m.scale(float(r),float(-r),float(r))
                self.program.setUniformValue('transform',m)
                f.glClear(0x0100)
                f.glDrawArrays(4,0,self.count)
            self.program.disableAttributeArray(0)
            self.buffer.release()
            self.program.release()
            f.glDisable(0x0B71)
            p.endNativePainting()
        for i,c,r in self.hit:
            if not self.gpu:
                g = QRadialGradient(c-QPointF(r*.34,r*.48),r*1.55)
                g.setColorAt(0,QColor('#e3e3e3'))
                g.setColorAt(.72,QColor('#343436'))
                g.setColorAt(1,QColor('#888888'))
                p.setBrush(g)
                p.setPen(Qt.NoPen)
                p.drawEllipse(c,r,r)
            if i==self.selected:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor('white'),1))
                p.drawEllipse(c,r+5,r+5)
            if i>=0 and (i<5 or i==self.selected):
                p.setPen(QColor('white'))
                name = p.fontMetrics().elidedText(self.names[i],Qt.ElideMiddle,106)
                p.drawText(QRectF(c.x()-56,c.y()+r+6,112,22),Qt.AlignCenter,name)
        p.setPen(QColor('#aaaaad'))
        p.drawText(12,22,'OPENGL  /  3D' if self.gpu else '3D  /  COMPATIBILITY')
        p.drawText(12,h-14,'Drag to orbit   ·   Scroll to zoom')

    def mousePressEvent(self,e):
        self.start = self.last = e.position()

    def mouseMoveEvent(self,e):
        if e.buttons() and hasattr(self,'last'):
            d = e.position()-self.last
            self.angle += d.x()*.01
            self.tilt = min(1.54,max(.16,self.tilt+d.y()*.01))
            self.last = e.position()
            self.update()

    def mouseReleaseEvent(self,e):
        if hasattr(self,'start') and (e.position()-self.start).manhattanLength()<5:
            for i,c,r in reversed(self.hit):
                d = c-e.position()
                if d.x()**2+d.y()**2<=(r+4)**2:
                    self.chosen.emit(i)
                    break

    def wheelEvent(self,e):
        self.zoom = max(.45,min(3.,self.zoom*1.12**(e.angleDelta().y()/120)))
        self.update()


class Software(Orbit,QWidget):
    chosen = Signal(int)

    def paintEvent(self,event):
        with QPainter(self) as painter:
            self.draw(painter)


class Hardware(Orbit,QOpenGLWidget):
    chosen = Signal(int)

    def initializeGL(self):
        self.program = QOpenGLShaderProgram(self)
        if not self.program.addShaderFromSourceCode(QOpenGLShader.Vertex,VERTEX): return
        if not self.program.addShaderFromSourceCode(QOpenGLShader.Fragment,FRAGMENT): return
        self.program.bindAttributeLocation('point',0)
        if not self.program.link(): return
        self.buffer = QOpenGLBuffer()
        if not self.buffer.create() or not self.buffer.bind(): return
        data = mesh()
        self.count = len(data)//12
        self.buffer.allocate(data,len(data))
        self.buffer.release()
        self.gpu = True

    def paintGL(self):
        with QPainter(self) as painter:
            self.draw(painter)


def explorer():
    from PySide6.QtWidgets import QApplication
    fmt = QSurfaceFormat()
    fmt.setVersion(2,1)
    fmt.setDepthBufferSize(24)
    probe = QOpenGLContext()
    probe.setFormat(fmt)
    if (QApplication.platformName() not in ('minimal','offscreen') and
            not os.getenv('LIBRARY_SORTER_SOFTWARE') and probe.create()):
        widget = Hardware()
        widget.setFormat(fmt)
    else:
        widget = Software()
    widget.setup()
    return widget
