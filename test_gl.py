"""Exercise the GL widget, shader compilation and geometry with a real context."""
def main():
    import sys
    from PySide6.QtWidgets import QApplication
    import qt_space
    errors = []
    sys.excepthook = lambda kind,ex,tb: errors.append(ex)
    app = QApplication([])
    w = qt_space.explorer()
    assert isinstance(w,qt_space.Hardware)
    w.resize(800,600)
    w.populate([('Users',100),('Projects',45),('Samples',1)])
    w.show()
    app.processEvents()
    image = w.grabFramebuffer()
    if errors: raise errors[0]
    assert w.gpu and not image.isNull()
    print('Center',image.pixelColor(400,300).name())
    assert image.pixelColor(400,300).red()>45
    w.close()
    import qt_layer_live as live
    from PySide6.QtGui import QImage
    monitor = live.monitor()
    assert isinstance(monitor,live.GL)
    monitor.resize(320,180)
    a = QImage(320,180,QImage.Format_RGB32)
    b = QImage(160,180,QImage.Format_RGB32)
    a.fill(0xff0000ff)
    b.fill(0xffff0000)
    monitor.layers = [(a,50,50,100),(b,100,0,50)]
    monitor.resolution = 320
    monitor.show()
    app.processEvents()
    result = monitor.grabFramebuffer()
    if errors: raise errors[0]
    assert not result.isNull() and result.pixelColor(40,90).blue()>250
    color = result.pixelColor(280,90)
    print('GL layer blend',color.name())
    assert abs(color.red()-128)<4 and abs(color.blue()-128)<4
    pool = live.Surfaces()
    region = pool.available()
    raw,lease = pool.receive(region,0,16*12)
    raw[:] = bytes((12,200,90))*64
    monitor.layers = live.decode(dict(rows=[[4,16,12,0,50,50,100,'CPU']]),raw,lease)
    monitor.resolution = 16
    del raw,lease
    result = monitor.grabFramebuffer()
    if errors: raise errors[0]
    assert abs(result.pixelColor(160,90).green()-200)<3
    print('GL shared surface',result.pixelColor(160,90).name())
    monitor.close()
    # Exercise native shader, placement, reuse and orientation without CUDA.
    from PySide6.QtOpenGL import QOpenGLTexture
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
    import texture_preview,texture_probe
    class Native(QOpenGLWidget):
        renderer = None
        overlay = True
        def paintGL(self):
            if self.renderer is None:
                self.renderer = texture_preview.Renderer()
                self.base = QOpenGLTexture(b.scaled(320,180))
                tile = QImage(160,180,QImage.Format_RGB32)
                tile.fill(0xff0000ff)
                for x in range(160): tile.setPixel(x,0,0xff00ff00)
                self.tile = QOpenGLTexture(tile)
            self.renderer.draw(self.rect(),[(self.base,50,50,100),
                               (self.tile,100,50,50 if self.overlay else 0)],320)
    n = Native()
    n.resize(320,180)
    n.show()
    app.processEvents()
    for n.overlay in (True,False,True):
        image = n.grabFramebuffer()
        if errors: raise errors[0]
        print('Native texture',image.pixelColor(240,90).name())
        texture_probe.validate(image,n.overlay)
        if n.overlay: assert image.pixelColor(240,0).green()>110
    n.makeCurrent()
    n.renderer.close()
    n.base.destroy()
    n.tile.destroy()
    n.doneCurrent()
    n.close()



if __name__=='__main__':
    main()
