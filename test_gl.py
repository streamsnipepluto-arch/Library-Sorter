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


if __name__=='__main__':
    main()
