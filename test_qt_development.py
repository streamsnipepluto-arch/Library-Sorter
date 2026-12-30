"""Exercise Storage to inventory with a disposable project tree."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import PySide6
except ImportError:
    PySide6 = None


@unittest.skipUnless(PySide6, 'Qt desktop dependencies required')
class DesktopDiscovery(unittest.TestCase):
    def test_storage_scan_filter_paging(self):
        import qt_desktop as q
        import qt_development as ui
        from PySide6.QtWidgets import QTableWidget, QPushButton

        app = q.QApplication.instance() or q.QApplication([])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for name in ['one.py', 'two.ts']:
                folder = root/name.split('.')[0]
                folder.mkdir()
                (folder/name).touch()
            with patch.object(q.fs, 'logdir', return_value=root), \
                    patch.object(q.fs, 'defaults', return_value=[]), \
                    patch.object(q.volumes, 'online', return_value={}), \
                    patch.dict(os.environ, LOCALAPPDATA=str(root)):
                w = q.Studio()
                errors, shown = [], []
                w.warn = errors.append

                def button(widget, title):
                    return next(b for b in widget.findChildren(QPushButton) if b.text() == title)

                def inspect(dialog):
                    view = dialog.findChild(QTableWidget)
                    if view is None:
                        return ui.QDialog.Accepted
                    shown.append(view.item(0, 0).text())
                    button(dialog, 'Next').click()
                    shown.append(view.item(0, 0).text())
                    dialog.findChild(ui.QLineEdit).setText('Python')
                    shown.append(view.item(0, 0).text())
                    dialog.findChild(ui.QLineEdit).setText('absent')
                    shown.append(view.rowCount())
                    return ui.QDialog.Rejected

                try:
                    with patch.object(ui, 'PAGE', 1), \
                            patch.object(ui.QFileDialog, 'getExistingDirectory', return_value=str(root)), \
                            patch.object(ui.QDialog, 'exec', inspect):
                        w.page(2)
                        button(w, 'Code projects').click()
                        deadline = time.monotonic()+10
                        while w.worker:
                            app.processEvents()
                            time.sleep(.01)
                            self.assertLess(time.monotonic(), deadline)
                    self.assertFalse(errors)
                    self.assertEqual(shown, ['one', 'two', 'one', 0])
                finally:
                    w.close()
