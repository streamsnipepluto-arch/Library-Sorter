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
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as temp:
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

    def test_compare_from_results(self):
        import qt_desktop as q
        import qt_development as ui
        import qt_reconciliation as review
        from PySide6.QtWidgets import QTableWidget, QPushButton, QWidget, QComboBox
        from development_discovery import discover
        from github_reconciliation import Finding

        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

            def job(self, name, fn, done, cancellable):
                seen.append(name)
                done(fn(lambda message: None, None))

        def inspect(dialog):
            if dialog.windowTitle() == 'Development projects':
                next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Reconcile GitHub').click()
            elif dialog.findChild(QTableWidget) is None:
                ok = dialog.findChild(review.QDialogButtonBox).button(review.QDialogButtonBox.Ok)
                seen.append(ok.isEnabled())
                dialog.findChildren(ui.QCheckBox)[0].click()
                seen.append(ok.isEnabled())
                return ui.QDialog.Accepted
            else:
                view = dialog.findChild(QTableWidget)
                seen.append(view.rowCount())
                dialog.findChild(QComboBox).setCurrentText('Working changes')
                seen.append(view.rowCount())
                seen.append(view.item(0, 1).text())
            return ui.QDialog.Rejected

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as temp:
            root = Path(temp).resolve()
            inventory = discover(root)
            rows = [Finding(root/'alpha', 'org/alpha', 'Ahead', 'Changes'),
                    Finding(root/'beta', 'org/beta', 'Same tip', 'No changes seen')]
            w = Window()
            with patch.object(ui.QDialog, 'exec', inspect), patch.object(review, 'reconcile', return_value=rows) as run:
                ui.show(w, inventory)
                self.assertFalse(run.call_args.kwargs['live'])
            self.assertEqual(seen, [False, True, 'GitHub reconciliation', 2, 1, 'org/alpha'])
            w.close()

    def test_intelligence_consent_search_and_details(self):
        import qt_desktop as q
        import qt_development as ui
        import qt_intelligence as review
        from PySide6.QtWidgets import QTableWidget, QPushButton, QWidget, QComboBox
        from development_discovery import discover

        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button
            consent = False

            def confirm(self, title, message):
                return self.consent

            def safe(self, fn):
                fn()

            def job(self, name, fn, done, cancellable):
                done(fn(lambda message: None, None))

        def inspect(dialog):
            if dialog.windowTitle() == 'Development projects':
                next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Project intelligence').click()
            else:
                view = dialog.findChild(QTableWidget)
                seen.append(view.rowCount())
                dialog.findChild(QComboBox).setCurrentText('Matching trees')
                seen.append(view.rowCount())
                dialog.findChild(ui.QLineEdit).setText('express')
                seen.append('npm · express' in dialog.findChild(review.QPlainTextEdit).toPlainText())
                dialog.findChild(ui.QLineEdit).setText('absent')
                seen.append(view.rowCount())
            return ui.QDialog.Rejected

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as temp:
            root = Path(temp).resolve()
            for folder in ['a', 'b']:
                (root/folder).mkdir()
                (root/folder/'package.json').write_text('{"dependencies":{"express":"1"}}')
                (root/folder/'code.js').write_text('let x = 1')
            (root/'script.py').write_text('pass')
            w = Window()
            with patch.object(ui.QDialog, 'exec', inspect):
                ui.show(w, discover(root))
                self.assertFalse(seen)
                w.consent = True
                ui.show(w, discover(root))
            self.assertEqual(seen, [3, 2, True, 0])
            w.close()

    def test_dashboard_options_and_filtered_paging(self):
        import qt_desktop as q
        import qt_development as ui
        import qt_project_dashboard as dashboard
        from PySide6.QtWidgets import QTableWidget, QPushButton, QWidget, QComboBox

        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

            def job(self, name, fn, done, cancellable):
                done(fn(lambda message: None, None))

        def click(dialog, name):
            next(b for b in dialog.findChildren(QPushButton) if b.text() == name).click()

        def inspect(dialog):
            if dialog.windowTitle() == 'Development projects':
                click(dialog, 'Project dashboard')
                return ui.QDialog.Rejected
            if dialog.windowTitle() == 'Dashboard checks':
                content, git, live = dialog.findChildren(ui.QCheckBox)
                seen.append(live.isEnabled())
                git.click()
                live.click()
                seen.append(live.isChecked())
                git.click()
                seen.append(live.isChecked())
                content.click()
                return ui.QDialog.Accepted
            view = dialog.findChild(QTableWidget)
            seen.append(view.item(0, 0).text())
            click(dialog, 'Next')
            seen.append(view.item(0, 0).text())
            group, language = dialog.findChildren(QComboBox)
            language.setCurrentText('Python')
            seen.append(view.item(0, 0).text())
            seen.append('requests' in dialog.findChild(dashboard.QPlainTextEdit).toPlainText())
            group.setCurrentText('Local edits')
            seen.append(view.rowCount())
            return ui.QDialog.Rejected

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as temp:
            root = Path(temp).resolve()
            for name in ['a', 'b']:
                (root/name).mkdir()
            (root/'a'/'main.py').write_text('pass')
            (root/'a'/'requirements.txt').write_text('requests')
            (root/'b'/'main.ts').write_text('let a=1')
            w = Window()
            with patch.object(ui.QFileDialog, 'getExistingDirectory', return_value=str(root)), \
                    patch.object(dashboard, 'PAGE', 1), patch.object(ui.QDialog, 'exec', inspect):
                ui.launch(w)
            self.assertEqual(seen, [False, True, False, 'a', 'b', 'a', True, 0])
            w.close()

    def test_registry_track_refresh_filter_and_forget(self):
        import qt_desktop as q
        import qt_project_registry as ui
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget, QComboBox

        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

            def confirm(self, title, message):
                return True

            def job(self, name, fn, done, cancellable):
                done(fn(lambda msg: None, None))

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as temp:
            w = Window()
            w.directory = Path(temp).resolve()
            root = w.directory/'workspace'
            root.mkdir()
            script = root/'demo.py'
            script.write_text('pass')

            def click(dialog, name):
                next(b for b in dialog.findChildren(QPushButton) if b.text() == name).click()

            def inspect(dialog):
                view = dialog.findChild(QTableWidget)
                seen.append(view.item(0, 1).text() if view.rowCount() else 'Empty')
                if len(seen) == 1:
                    click(dialog, 'Track folder')
                elif len(seen) == 2:
                    script.write_text('changed contents')
                    click(dialog, 'Refresh folder')
                elif len(seen) == 3:
                    group = dialog.findChildren(QComboBox)[1]
                    group.setCurrentText('Missing')
                    seen.append(view.rowCount())
                    group.setCurrentText('Modified')
                    seen.append('New' in dialog.findChild(ui.QPlainTextEdit).toPlainText())
                    click(dialog, 'Forget folder')
                return ui.QDialog.Rejected

            with patch.object(ui.QFileDialog, 'getExistingDirectory', return_value=str(root)), \
                    patch.object(ui.QDialog, 'exec', inspect):
                ui.open_registry(w)
            self.assertEqual(seen, ['Empty', 'New', 'Modified', 0, True, 'Empty'])
            self.assertTrue(script.exists())
            w.close()
