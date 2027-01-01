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
                        self.assertTrue(button(w, 'Development hub'))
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
                state = next(i for i in range(view.columnCount())
                             if view.horizontalHeaderItem(i).text() == 'Last state')
                seen.append(view.item(0, state).text() if view.rowCount() else 'Empty')
                if len(seen) == 1:
                    click(dialog, 'Track folder')
                elif len(seen) == 2:
                    script.write_text('changed contents')
                    click(dialog, 'Refresh folder')
                elif len(seen) == 3:
                    group = next(b for b in dialog.findChildren(QComboBox) if b.findText('Missing') >= 0)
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

    def test_monitor_review_and_stop(self):
        import qt_desktop as q
        import qt_project_registry as ui
        import project_registry as registry
        import project_monitor
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget

        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

            def job(self, name, fn, done, cancellable):
                done(fn(lambda msg: None, None))

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as temp:
            w = Window()
            w.directory = Path(temp).resolve()
            root = w.directory/'Code'
            root.mkdir()
            script = root/'sample.py'
            script.write_text('pass')
            rid = registry.register(w.directory, root)
            registry.refresh(w.directory)
            w.project_monitor = project_monitor.Monitor(w.directory)

            def click(d, name):
                next(b for b in d.findChildren(QPushButton) if b.text() == name).click()

            def inspect(d):
                view = d.findChild(QTableWidget)
                if not seen:
                    seen.append('start')
                    click(d, 'Start monitoring')
                elif len(seen) == 1:
                    seen.append(w.project_monitor.rules[rid][0])
                    script.write_text('modified')
                    click(d, 'Refresh folder')
                elif len(seen) == 2:
                    click(d, 'To review · 1')
                    seen.append(view.rowCount())
                    click(d, 'Mark reviewed')
                    seen.append(view.rowCount())
                    click(d, 'Stop monitoring')
                return ui.QDialog.Rejected

            with patch.object(ui.QDialog, 'exec', inspect):
                ui.open_registry(w, rid)
            self.assertEqual(seen, ['start', 5, 1, 0])
            self.assertEqual(project_monitor.snapshot(w.directory), ({}, {}))
            w.close()

    def test_studio_project_tick_and_notification(self):
        import qt_desktop as q
        import project_monitor
        import project_registry
        from unittest.mock import Mock

        app = q.QApplication.instance() or q.QApplication([])
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as temp:
            directory = Path(temp).resolve()
            root = directory/'Tracked'
            root.mkdir()
            source = root/'private-name.py'
            source.write_text('pass')
            rid = project_registry.register(directory, root)
            project_registry.refresh(directory)
            project_monitor.configure(directory, rid, 1)
            source.write_text('new content')
            with patch.object(q.fs, 'logdir', return_value=directory), \
                    patch.object(q.fs, 'defaults', return_value=[]), \
                    patch.dict(os.environ, LOCALAPPDATA=str(directory)):
                w = q.Studio()
                try:
                    w.tray = Mock()
                    w.check_projects()
                    w.project_monitor.thread.join(5)
                    w.check_projects()
                    self.assertIn('Storage · 1', w.tabs[2].text())
                    w.tray.notify.assert_called_once_with('Project registry', '1 project to review')
                    self.assertIsNone(w.worker)
                finally:
                    w.tray = None
                    w.close()

    def test_dashboard_risk_secondary_filter(self):
        import qt_desktop as q
        import qt_project_dashboard as dashboard
        import qt_project_risk as ui
        from PySide6.QtWidgets import QWidget, QComboBox, QTableWidget, QPushButton
        from development_discovery import Inventory
        from project_dashboard import Dashboard, Options
        from test_project_risk import entry

        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        def inspect(dialog):
            if dialog.windowTitle() == 'Development project dashboard':
                next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Risk assessment').click()
            else:
                view = dialog.findChild(QTableWidget)
                seen.append(view.item(0, 0).text())
                priority, reason = dialog.findChildren(QComboBox)
                reason.setCurrentText('Diverged')
                seen.append(view.rowCount())
                seen.append('Uncommitted changes' in dialog.findChild(ui.QPlainTextEdit).toPlainText())
                priority.setCurrentText('Verify')
                seen.append(view.rowCount())
            return ui.QDialog.Rejected

        w = Window()
        rows = (entry('aligned'), entry('edited', 'Diverged', 'Changes'))
        data = Dashboard(Inventory(Path('workspace'), (), 2, (), False), Options(git=True, live=True), rows)
        with patch.object(ui.QDialog, 'exec', inspect):
            dashboard.show(w, data)
        self.assertEqual(seen, ['edited', 1, True, 0])
        w.close()

    def test_registry_risk_keeps_pending_review(self):
        import qt_desktop as q
        import qt_project_registry as ui
        import project_monitor as monitor
        import project_registry as registry
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget

        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        def inspect(dialog):
            if dialog.windowTitle() == 'Development project registry':
                next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Risk assessment').click()
            elif dialog.windowTitle() == 'Project protection plan':
                from PySide6.QtWidgets import QListWidget
                from PySide6.QtCore import Qt
                tasks = dialog.findChild(QListWidget)
                tasks.item(0).setCheckState(Qt.Checked)
                seen.append('Recover' in tasks.item(1).text())
            else:
                view = dialog.findChild(QTableWidget)
                seen.append(view.item(0, 2).text())
                next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Protection plan').click()
            return ui.QDialog.Rejected

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as tmp:
            w = Window()
            w.directory = Path(tmp).resolve()
            folder = w.directory/'workspace'
            folder.mkdir()
            file = folder/'demo.py'
            file.write_text('pass')
            rid = registry.register(w.directory, folder)
            registry.refresh(w.directory)
            monitor.configure(w.directory, rid, 5)
            file.unlink()
            registry.refresh(w.directory)
            before = monitor.snapshot(w.directory)[1]
            with patch.object(ui.QDialog, 'exec', inspect):
                ui.show(w, registry.roots(w.directory), registry.records(w.directory), ui.volumes.online())
            self.assertEqual(seen, ['Missing at last scan', True])
            self.assertTrue(before)
            self.assertEqual(before, monitor.snapshot(w.directory)[1])
            w.close()

    def test_protection_plan_pages_and_temporary_checks(self):
        import qt_desktop as q
        import qt_project_risk as ui
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QWidget, QListWidget, QComboBox, QPushButton, QLabel
        from test_project_risk import entry

        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        def inspect(dialog):
            def button(name):
                return next(b for b in dialog.findChildren(QPushButton) if b.text() == name)

            if dialog.windowTitle() == 'Project protection plan':
                tasks = dialog.findChild(QListWidget)
                seen.append(any('app100' in l.text() for l in dialog.findChildren(QLabel)))
                seen.append(tasks.item(0).checkState())
                tasks.item(0).setCheckState(Qt.Checked)
                button('Previous project').click()
                seen.append(tasks.item(0).checkState())
                button('Next project').click()
                seen.append(tasks.item(0).checkState())
            else:
                button('Next').click()
                button('Protection plan').click()
                button('Protection plan').click()
                dialog.findChild(QComboBox).setCurrentText('Verify')
                seen.append(button('Protection plan').isEnabled())
            return ui.QDialog.Rejected

        w = Window()
        rows = [ui.risk.assess(entry(f'app{i}'), True) for i in range(101)]
        with patch.object(ui.QDialog, 'exec', inspect):
            ui.show(w, w, rows, 'Snapshot')
        self.assertEqual(seen, [True, Qt.Unchecked, Qt.Unchecked, Qt.Checked]*2+[False])
        w.close()

    def test_backup_scope_and_acknowledgement(self):
        import qt_desktop as q
        import qt_project_backup as ui
        from PySide6.QtWidgets import QWidget, QPushButton, QCheckBox, QComboBox
        from unittest.mock import Mock
        from dataclasses import replace
        app = q.QApplication.instance() or q.QApplication([])

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        w = Window()
        w.job = Mock()
        w.confirm = Mock(return_value=True)

        def options(dialog):
            mode = dialog.findChild(QComboBox)
            self.assertEqual(mode.currentText(), 'Full project')
            mode.setCurrentIndex(1)
            next(c for c in dialog.findChildren(QCheckBox) if c.text() == '.venv').click()
            return ui.QDialog.Accepted

        def inspect(dialog):
            buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
            self.assertFalse(buttons['Schedule…'].isEnabled())
            create = buttons['Create snapshot']
            self.assertFalse(create.isEnabled())
            dialog.findChild(QCheckBox).click()
            self.assertEqual(create.isEnabled(), not blocked)
            create.click()
            return ui.QDialog.Accepted

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as tmp:
            source, dest = Path(tmp).resolve()/'app', Path(tmp).resolve()/'safe'
            source.mkdir()
            dest.mkdir()
            (source/'code.py').touch()
            (source/'.next').mkdir()
            with patch.object(ui.QDialog, 'exec', options):
                rules = ui.scope(w, source)
            self.assertNotIn('.venv', rules)
            self.assertIn('.next', rules)
            plan = ui.engine.preview(source, dest, exclusions=rules)
            with patch.object(ui.QDialog, 'exec', inspect):
                for blocked in (True, False):
                    ui.review(w, replace(plan, blockers=('alias',) if blocked else ()))
                    self.assertEqual(w.job.call_count, int(not blocked))
            self.assertFalse(list(dest.iterdir()))
        w.close()

    def test_backup_preview_requires_approval(self):
        import qt_desktop as q
        import qt_project_backup as ui
        from PySide6.QtWidgets import QWidget, QPushButton
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        w = Window()
        w.confirm = Mock(side_effect=[False, True])
        w.job = Mock()
        observed = []

        def inspect(dialog):
            create = next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Create snapshot')
            for _ in range(2):
                create.click()
                observed.append(w.job.call_count)
            return ui.QDialog.Accepted

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as tmp:
            source, dest = Path(tmp).resolve()/'app', Path(tmp).resolve()/'safe'
            source.mkdir()
            dest.mkdir()
            (source/'code.py').write_text('pass')
            with patch.object(ui.QDialog, 'exec', inspect):
                ui.review(w, ui.engine.preview(source, dest))
            self.assertEqual(observed, [0, 1])
            self.assertFalse(list(dest.iterdir()))
            self.assertTrue(w.job.call_args.args[1](lambda msg: None, None).is_file())
        w.close()

    def test_backup_dashboard_selection_and_recovery(self):
        import qt_desktop as q
        import qt_backup_dashboard as ui
        from datetime import datetime, timezone
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget, QComboBox, QPlainTextEdit
        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        w = Window()
        now = datetime.now(timezone.utc)
        rows = tuple(ui.engine.Snapshot(Path(f'{i}.json'), f'app{i}', now, 2, 10,
                                        'Damaged' if i == 3 else 'Unchecked',
                                        'Missing object' if i == 3 else '') for i in range(101))
        report = ui.engine.Report(Path('vault'), now, rows, 10, 1000)

        def inspect(dialog):
            def button(name):
                return next(b for b in dialog.findChildren(QPushButton) if b.text() == name)

            table = dialog.findChild(QTableWidget)
            seen.append(table.item(0, 0).text())
            button('Restore copy').click()
            _, checks = dialog.findChildren(QComboBox)
            checks.setCurrentText('Damaged')
            seen.append(table.rowCount())
            seen.append('Missing object' in dialog.findChild(QPlainTextEdit).toPlainText())
            seen.append(button('Restore copy').isEnabled())
            checks.setCurrentText('Verified')
            seen.append(button('Verify selected').isEnabled())
            checks.setCurrentText('Unchecked')
            button('Verify selected').click()
            return ui.QDialog.Accepted

        with patch.object(ui.QDialog, 'exec', inspect), patch.object(ui.actions, 'restore_selected') as restore, \
                patch.object(ui, 'load') as load:
            ui.show(w, report, rows[-1].index)
        self.assertEqual(seen, ['app100', 1, True, False, False])
        self.assertEqual(restore.call_args.args[-1], rows[-1].index)
        load.assert_called_once_with(w, report.vault, False, rows[0].index)
        w.close()

    def test_schedule_approval_and_controls(self):
        import qt_desktop as q
        import qt_project_schedule as ui
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        w = Window()
        w.confirm = Mock(return_value=True)
        w.job = Mock()
        parent = ui.QDialog(w)

        def inspect(dialog):
            def button(title):
                return next(b for b in dialog.findChildren(QPushButton) if b.text() == title)
            view = dialog.findChild(QTableWidget)
            button('Pause').click()
            seen.append(view.item(0, 3).text())
            seen.append(button('Queue check').isEnabled())
            button('Resume').click()
            seen.append(view.item(0, 3).text())
            button('Remove').click()
            seen.append(view.rowCount())
            return ui.QDialog.Rejected

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as tmp:
            w.directory = Path(tmp).resolve()
            source, dest = w.directory/'app', w.directory/'safe'
            source.mkdir()
            dest.mkdir()
            (source/'code.py').write_text('pass')
            plan = ui.backups.engine.preview(source, dest)
            with patch.object(ui.QDialog, 'exec', return_value=ui.QDialog.Rejected):
                ui.enroll(w, parent, plan)
            w.job.assert_not_called()
            with patch.object(ui.QDialog, 'exec', return_value=ui.QDialog.Accepted):
                ui.enroll(w, parent, plan)
            path = w.job.call_args.args[1](lambda msg: None, None)
            with patch.object(ui.QDialog, 'exec', inspect):
                ui.show(w, parent)
            self.assertEqual(seen, ['Paused', False, 'Due', 0])
            self.assertTrue(path.is_file())
        w.close()

    def test_retention_requires_confirmation_and_preserves_cancel(self):
        import qt_desktop as q
        import qt_backup_retention as ui
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget, QSpinBox, QComboBox
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        w = Window()
        w.job = Mock()
        w.confirm = Mock(side_effect=[False, True])
        parent = ui.QDialog(w)

        def inspect(dialog):
            if dialog.windowTitle() == 'Retention policy':
                seen.append(dialog.findChild(QComboBox).currentIndex())
                newest, days = dialog.findChildren(QSpinBox)
                newest.setValue(1)
                days.setValue(0)
            else:
                view = dialog.findChild(QTableWidget)
                seen.extend(view.item(i, 3).text() for i in range(view.rowCount()))
                remove = next(b for b in dialog.findChildren(QPushButton) if b.text().startswith('Remove marked'))
                for _ in range(2):
                    remove.click()
                    seen.append(w.job.call_count)
            return ui.QDialog.Accepted

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as tmp:
            w.directory = Path(tmp).resolve()
            source, dest = w.directory/'app', w.directory/'safe'
            source.mkdir()
            dest.mkdir()
            (source/'main.py').write_text('sample')
            b = ui.engine.backup
            first = b.create(b.preview(source, dest))
            last = b.create(b.preview(source, dest))
            with patch.object(ui.QDialog, 'exec', inspect):
                ui.options(w, parent, dest/b.VAULT, str(source))
                plan = w.job.call_args.args[1](lambda msg: None, None)
                w.job.reset_mock()
                ui.show(w, plan)
            self.assertEqual(seen, [0, 'Keep', 'Remove', 0, 1])
            self.assertTrue(first.exists())
            self.assertEqual(w.job.call_args.args[1](lambda msg: None, None), (1,0))
            self.assertTrue(last.exists())
        w.close()

    def test_recovery_review_approval_and_filter(self):
        import qt_desktop as q
        import qt_recovery_readiness as ui
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget, QComboBox
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        seen = []

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

        w = Window()
        w.confirm = Mock(side_effect=[False, True])
        w.job = Mock()

        def inspect(dialog):
            def button(title):
                return next(b for b in dialog.findChildren(QPushButton) if b.text() == title)
            view = dialog.findChild(QTableWidget)
            seen.append(view.item(0,4).text())
            if view.item(0,4).text() == 'Not tested':
                for _ in range(2):
                    button('Test selected').click()
                    seen.append(w.job.call_count)
            else:
                seen.append(button('Restore copy').isEnabled())
                coverage, results = dialog.findChildren(QComboBox)
                results.setCurrentText('Failed')
                seen.append(view.rowCount())
            return ui.QDialog.Rejected

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as tmp:
            w.directory = Path(tmp).resolve()
            source, dest, scratch = [w.directory/n for n in ('project','vault','scratch')]
            for d in (source,dest,scratch):
                d.mkdir()
            (source/'main.py').write_text('pass')
            b = ui.engine.backup
            index = b.create(b.preview(source,dest))
            review = ui.engine.assess(w.directory, dest/b.VAULT)
            with patch.object(ui.QDialog, 'exec', inspect), patch.object(ui.actions, 'destination', return_value=str(scratch)):
                ui.show(w, review)
                index.unlink()
                work, done = w.job.call_args.args[1:3]
                done(work(lambda msg: None, None))
            self.assertEqual(seen, ['Not tested', 0, 1, 'Failed', False, 1])
            self.assertFalse(list(scratch.iterdir()))
        w.close()

    def test_portability_package_filter(self):
        import qt_project_portability as ui
        from PySide6.QtWidgets import QApplication, QWidget
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.button = lambda *args: None
        data = ui.engine.Report('workspace', 'Local project', ('Python',), ('abc','xyz'), (), (), (), (), ())
        seen = []

        def inspect(dialog):
            dialog.findChild(ui.QLineEdit).setText('Y')
            seen.append(dialog.findChildren(ui.QPlainTextEdit)[1].toPlainText())
            return ui.QDialog.Rejected

        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,data)
        self.assertEqual(seen,['xyz'])
        w.close()

    def test_destination_review_and_consent(self):
        import qt_destination_compatibility as ui
        from project_portability import Report
        from PySide6.QtWidgets import QApplication, QWidget, QTableWidget
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.button = Mock()
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        parent = Mock()
        report = Report('offline', 'Verified snapshot', ('Python >=3.11',), (), (), (), (), (), (), 100)
        seen = []

        def inspect(dialog):
            view = dialog.findChild(QTableWidget)
            seen.append((view.item(0,0).text(),view.item(0,3).text()))
            return ui.QDialog.Rejected

        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as tmp:
            folder = Path(tmp).resolve()
            with patch.object(ui,'destination',return_value=str(folder)), \
                    patch.object(ui.engine,'resolve',return_value={'Python':(folder/'tool',None)}):
                ui.launch(w,parent,report)
                w.confirm.assert_called_once()
                w.job.assert_not_called()
                parent.accept.assert_not_called()
                w.confirm.return_value = True
                ui.launch(w,parent,report)
                work, done = w.job.call_args.args[1:3]
                with patch.object(ui.engine,'probe',return_value='3.10.1'), patch.object(ui.QDialog,'exec',inspect):
                    done(work(lambda msg:None,None))
        self.assertEqual(seen,[('Python','Blocked')])
        w.close()

    def test_migration_review_filters_and_decline(self):
        import qt_migration_package as ui
        from PySide6.QtWidgets import QApplication, QWidget, QTableWidget, QPushButton, QComboBox
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        entries = (ui.engine.Entry('main.py',5),ui.engine.Entry('.env',0,reason='Private settings'))
        report = Mock(origin='Local project',source='example')
        plan = ui.engine.Plan(report, Path('example'), (), entries)
        seen = []

        def inspect(dialog):
            view = dialog.findChild(QTableWidget)
            button = lambda text: next(b for b in dialog.findChildren(QPushButton) if b.text()==text)
            button('Exclude file').click()
            seen.append(button('Build ZIP').isEnabled())
            button('Include file').click()
            dialog.findChild(QComboBox).setCurrentText('Excluded')
            seen.extend([view.rowCount(),button('Exclude file').isEnabled()])
            button('Build ZIP').click()
            return ui.QDialog.Rejected

        with patch.object(ui.QDialog,'exec',inspect), patch.object(ui,'destination',return_value='out'):
            ui.show(w,plan)
        self.assertEqual(seen,[False,1,False])
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_import_preview_conflict_and_decline(self):
        import qt_migration_import as ui
        from project_portability import Report
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        report = Report('archive.zip','Migration ZIP',('Python',),(),(),(),(),(),(),4)
        seen = []

        def inspect(dialog):
            button = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Import copy')
            seen.append(button.isEnabled())
            button.click()
            return ui.QDialog.Rejected

        with patch.object(ui.QDialog,'exec',inspect):
            for conflict in (True,False):
                plan = ui.engine.Plan(Path('archive.zip'),'digest',report,(('main.py',4,'digest'),),
                                      Path('new'),(),100,conflict)
                ui.show(w,plan)
        self.assertEqual(seen,[False,True])
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_post_import_validation_flow(self):
        import qt_migration_import as importer
        import qt_migration_validation as ui
        from PySide6.QtWidgets import QApplication, QWidget, QComboBox, QTableWidget, QPushButton
        from unittest.mock import Mock
        import qt_desktop as q
        from project_portability import Report
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        plan = Mock(archive=Path('atlas.zip'))
        root = Path('restored')
        importer.validate_copy(w,plan,root)
        work,done = w.job.call_args.args[1:3]
        with patch.object(ui.engine,'validate') as check:
            work(None,None)
            self.assertIs(check.call_args.kwargs['plan'],plan)
        declarations = Report('atlas.zip','Migration ZIP',('Python',),(),(),(),(),(),(),4)
        report = ui.engine.Report(plan.archive,root,'digest','UTC',1,1,(),
                                  (ui.engine.Finding('pkg','Manual','Review'),),declarations)
        seen = []

        def inspect(dialog):
            dialog.findChild(QComboBox).setCurrentText('Dependencies')
            view = dialog.findChild(QTableWidget)
            seen.append((view.rowCount(),view.item(0,0).text()))
            next(b for b in dialog.findChildren(QPushButton) if b.text()=='Validate again').click()
            return ui.QDialog.Rejected

        with patch.object(ui.QDialog,'exec',inspect):
            done(report)
        self.assertEqual(seen,[(1,'pkg')])
        with patch.object(ui.engine,'validate') as check:
            w.job.call_args.args[1](None,None)
            self.assertEqual(check.call_args.kwargs['fingerprint'],'digest')
        w.close()

    def test_migration_plan_approval_and_navigation(self):
        import qt_migration_repair as ui
        import qt_migration_import as importer
        import qt_migration_validation as validation
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QPlainTextEdit
        from unittest.mock import Mock
        from project_portability import Report
        from destination_compatibility import Check
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        info = Report('a.zip','Migration ZIP',('Python >=3.11',),(),(),(),(),(),(),4)
        report = ui.engine.Report(Path('a.zip'),Path('restored'),'digest','UTC',1,1,(),(),info)
        result = Mock(checks=(Check('Storage','4','8','Matched',''),
                              Check('Python','>=3.11','3.10.0','Blocked','')))
        with patch.object(validation,'run') as run:
            importer.validate_copy(w,Mock(archive=report.archive),report.root,result)
        tools = run.call_args.kwargs['tools']
        self.assertEqual(len(tools),1)
        seen = []

        def inspect(dialog):
            seen.append(dialog.findChild(QPlainTextEdit).toPlainText())
            next(b for b in dialog.findChildren(QPushButton) if b.text()=='Check tools').click()
            return ui.QDialog.Rejected

        with patch.object(ui.QDialog,'exec',inspect), patch.object(ui.engine.compatibility,'resolve',
                return_value={'Python':(Path('python'),None)}):
            ui.show(w,ui.engine.build(report,tools))
        self.assertIn('3.10.0',seen[0])
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_repair_selection_and_declined_execution(self):
        import qt_migration_execution as ui
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QTableWidget, QLineEdit, QCheckBox
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        report = Mock(root=Path('restored'),archive=Path('archive.zip'),digest='a'*64)
        change = ui.engine.Change
        ver = ui.engine.Version('f'*64,42,384)
        plan = ui.engine.Preview(report,(),(change('file1',None,ver),change('file2',None,ver)))
        seen = []

        def inspect(dialog):
            view = dialog.findChild(QTableWidget)
            btn = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Repair selected')
            seen.append(btn.isEnabled())
            view.item(0,0).setCheckState(Qt.Checked)
            dialog.findChild(QLineEdit).setText('file2')
            seen.append(view.item(0,0).checkState()==Qt.Unchecked)
            dialog.findChild(QLineEdit).clear()
            dialog.findChild(QCheckBox).setChecked(True)
            seen.append(view.rowCount())
            btn.click()
            return ui.QDialog.Rejected

        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,plan)
        self.assertEqual(seen,[False,True,1])
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_decline_recovery_and_block_conflict(self):
        import migration_execution as m
        import qt_migration_recovery as ui
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        report = Mock(root=Path('restored'),archive=Path('archive.zip'))
        item = m.Change('doc.txt',None,m.Version('a'*64,42,384))
        seen = []

        def inspect(dialog):
            for b in dialog.findChildren(QPushButton):
                if b.text() in ('Finish repair','Reverse repair'):
                    seen.append(b.isEnabled())
                    b.click()
            return ui.QDialog.Rejected

        with patch.object(ui.QDialog,'exec',inspect):
            for state in ('Waiting','Conflict'):
                ui.show(w,ui.engine.Review(report,Path('history/pending.json'),'a',(),False,
                                           (ui.engine.Row(item,state),)))
        self.assertEqual(seen,[True,True,False,False])
        self.assertEqual(w.confirm.call_count,2)
        w.job.assert_not_called()
        w.close()

    def test_migration_history_filters_and_decline(self):
        import qt_migration_history as ui
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QComboBox, QTableWidget, QLineEdit
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        event = ui.engine.Event('UTC','Validated','Files match',4,4)
        receipt = ui.engine.Receipt(Path('receipt'),'UTC','Repair',2)
        rows = [ui.engine.Entry(i,Path(name),Path('atlas.zip'),'a'*64,(),(event,),state,
                                (Path('pending.json'),) if i else (),(receipt,),())
                for i,(name,state) in enumerate([('First','Available'),('Second','Recovery review')])]
        seen = []
        def inspect(dialog):
            btn = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Check rollback')
            seen.append(btn.isEnabled())
            btn.click()
            dialog.findChildren(QComboBox)[0].setCurrentText('Pending recovery')
            seen.append(btn.isEnabled())
            view = dialog.findChildren(QTableWidget)[0]
            seen.append(view.item(0,0).text())
            dialog.findChild(QLineEdit).setText('absent')
            seen.append(view.rowCount())
            return ui.QDialog.Rejected

        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,rows)
        self.assertEqual(seen,[True,False,'Second',0])
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_migration_health_actions(self):
        import qt_migration_history as ui
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QComboBox, QTableWidget
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        w.directory = Path('local')
        event = ui.engine.Event('UTC','Validated','Files match',4,4)
        entries = tuple(ui.engine.Entry(i,Path(name),Path('atlas.zip'),'a'*64,(),(event,),'Available',(),(),())
                        for i,name in enumerate(['First','Second']))
        state = ui.health.Health(1440,1,1000,87400,'Files differ','1 missing','key',7)
        seen = []
        def inspect(dialog):
            buttons = {b.text():b for b in dialog.findChildren(QPushButton)}
            combos = dialog.findChildren(QComboBox)
            seen.append(buttons['Acknowledge'].isEnabled())
            combos[0].setCurrentText('Health alerts')
            seen.append(dialog.findChildren(QTableWidget)[0].rowCount())
            seen.append(combos[-1].currentText())
            buttons['Set interval'].click()
            buttons['Acknowledge'].click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect),patch.object(ui.health,'configure') as configure, \
                patch.object(ui.health,'acknowledge') as ack,patch.object(ui,'launch') as launch:
            ui.show(w,entries,{1:state},focus=1)
        self.assertEqual(seen,[True,1,'Daily'])
        configure.assert_not_called()
        ack.assert_called_once_with(w.directory,1,7)
        launch.assert_called_once_with(w,1)
        w.close()

    def test_migration_retention_decline(self):
        import qt_migration_retention as ui
        import migration_history as h
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QTableWidget
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        receipt = h.Receipt(Path('history/receipt.json'),'2026-11-01T12:00','Repair',1)
        item = ui.engine.Payload(Path('history/held/app.py'),h.execution.Version('a'*64,23,384),
                                 (),Path('history/before/app.py'),())
        rows = (ui.engine.Decision(receipt,'Newest operation',False,(),()),
                ui.engine.Decision(receipt,'',True,(),(item,)))
        plan = ui.engine.Plan(Mock(root=Path('copy')),ui.engine.Policy(),0,(),rows)
        seen = []

        def inspect(dialog):
            btn = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Remove selected…')
            seen.append(btn.isEnabled())
            view = dialog.findChild(QTableWidget)
            view.item(1,0).setCheckState(Qt.Checked)
            seen.append(btn.isEnabled())
            btn.click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,plan)
        self.assertEqual(seen,[False,True])
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_migration_lifecycle_sign_off(self):
        import qt_migration_lifecycle as ui
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QCheckBox
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        w.directory = Path('local')
        case = Mock(key=7,source=Path('project'),closed=None)
        steps = tuple(ui.engine.Stage(str(i),'Verified' if i<7 else 'Waiting','Review') for i in range(8))
        result = ui.engine.Review(case,steps,Mock(),('private.txt',))
        seen = []

        def inspect(dialog):
            btn = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Record sign-off')
            seen.append(btn.isEnabled())
            for check in dialog.findChildren(QCheckBox):
                check.setChecked(True)
                seen.append(btn.isEnabled())
            btn.click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,result)
        self.assertEqual(seen,[False,False,False,True])
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_handoff_trust_and_manual_checks(self):
        import qt_migration_handoff as ui
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QCheckBox
        from unittest.mock import Mock
        import qt_desktop as q
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.directory = Path('local')
        w.job = Mock()
        packet = ui.engine.Packet(Path('handoff.json'),Path('project.zip'),dict(transfer='a'*32,package='b'*64,files=3,omitted=1))
        report = Mock(root=Path('project'),integrity='Files match',matched=3,expected=3,pending=0,issues=(),interrupted=(),declarations=Mock(blockers=(),gaps=()))
        seen=[]
        def inspect(dialog):
            btn = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Export completion receipt')
            seen.append(btn.isEnabled())
            for check in dialog.findChildren(QCheckBox):
                check.setChecked(True)
                seen.append(btn.isEnabled())
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,packet,report)
            report.interrupted=(Path('pending.json'),)
            ui.show(w,packet,report)
        self.assertEqual(seen,[False,False,True,False,False,False])
        w.job.assert_not_called()
        w.close()

    def test_environment_filter_and_declined_probe(self):
        import qt_migration_environment as ui
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QLineEdit, QTableWidget, QPlainTextEdit
        from unittest.mock import Mock
        from types import SimpleNamespace
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        report = SimpleNamespace(root=Path('example'),integrity='Files match',checked='now',dependencies=(),declarations=None)
        plan = ui.engine.Plan(report,(ui.engine.Step('Python','.','Unchecked','Check version',('3.12',)),
                                     ui.engine.Step('Node.js','web','Hold','Check manager',('yarn.lock',))))
        def inspect(dialog):
            edit = dialog.findChild(QLineEdit)
            edit.setText('yarn')
            self.assertEqual(dialog.findChild(QTableWidget).rowCount(),1)
            self.assertIn('Check manager',dialog.findChild(QPlainTextEdit).toPlainText())
            next(b for b in dialog.findChildren(QPushButton) if b.text()=='Check this PC').click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect), patch.object(ui.engine.compatibility,'resolve',return_value={'Python':('python',None)}):
            ui.show(w,plan)
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_provisioning_decline(self):
        import qt_migration_provision as ui
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QCheckBox
        from unittest.mock import Mock
        from types import SimpleNamespace
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        req = SimpleNamespace(report=SimpleNamespace(root=Path('copy')),parent=Path('storage'),
                              packages=(('demo','1.2'),),manifest='requirements.txt')
        preview = ui.engine.Preview(req,Path('wheels'),(('demo.whl','a'*64),),Path('env'))
        def inspect(dialog):
            buttons = {b.text():b for b in dialog.findChildren(QPushButton)}
            if 'Create environment' in buttons:
                primary = buttons['Create environment']
                self.assertFalse(primary.isEnabled())
                dialog.findChild(QCheckBox).setChecked(True)
                self.assertTrue(primary.isEnabled())
                primary.click()
            else:
                buttons['Download from PyPI'].click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,req)
            ui.show(w,req,preview)
        self.assertEqual(w.confirm.call_count,2)
        w.job.assert_not_called()
        w.close()

    def test_locked_packages_decline(self):
        import qt_migration_multi as ui
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QCheckBox
        from unittest.mock import Mock
        from types import SimpleNamespace
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        plan = ui.engine.Plan(SimpleNamespace(root=Path('copy')),'package-lock.json','npm',
                              (ui.engine.locks.Package('demo','1.2.3','0'*128),),Path('target'),(),None)
        def inspect(dialog):
            button = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Download and prepare')
            self.assertFalse(button.isEnabled())
            trust = dialog.findChild(QCheckBox)
            self.assertIn('registry.npmjs.org',trust.text())
            trust.setChecked(True)
            self.assertTrue(button.isEnabled())
            button.click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,plan)
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_readiness_decline(self):
        import qt_migration_readiness as ui
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QCheckBox
        from unittest.mock import Mock
        from types import SimpleNamespace
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        review = ui.engine.Review(SimpleNamespace(root=Path('project')),'main.js','Node',Path('node'),
                                  'a'*64,None,None,1,ui.engine.commands('Node','main.js',False))
        def inspect(dialog):
            button = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Run checks')
            run,trust = dialog.findChildren(QCheckBox)
            self.assertFalse(run.isChecked())
            self.assertFalse(button.isEnabled())
            trust.setChecked(True)
            button.click()
            self.assertEqual(w.confirm.call_args.args[1].count('main.js'),1)
            run.setChecked(True)
            button.click()
            self.assertEqual(w.confirm.call_args.args[1].count('main.js'),2)
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,review)
        w.job.assert_not_called()
        w.close()

    def test_repair_plan_review(self):
        import qt_migration_readiness as ui
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QTabWidget, QLabel
        from unittest.mock import Mock
        from types import SimpleNamespace
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        review = ui.engine.Review(SimpleNamespace(root=Path('project')),'main.js','Node',Path('node'),
                                  'a'*64,None,None,1,ui.engine.commands('Node','main.js',False))
        steps = (ui.engine.Step('Syntax','Passed',0),ui.engine.Step('Launch','Failed',1))
        sample = ui.engine.diagnostics.Sample()
        sample.add(b'Error: Cannot find module private_credential')
        result = ui.engine.Result(review,'now',steps,ui.engine.diagnostics.diagnose(review,steps[-1],sample))
        def inspect(dialog):
            self.assertEqual(dialog.findChild(QTabWidget).tabText(0),'Repair plan')
            labels = ' '.join(x.text() for x in dialog.findChildren(QLabel))
            self.assertIn('node_modules',labels)
            self.assertNotIn('private_credential',labels)
            self.assertEqual({b.text() for b in dialog.findChildren(QPushButton)},{'Save receipt','Try repair','Close'})
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,review,result)
        w.job.assert_not_called()
        w.close()

    def test_repair_launch_approval(self):
        import qt_migration_build_repair as ui
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QCheckBox
        from unittest.mock import Mock
        from types import SimpleNamespace
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        checks = ui.engine.checks
        review = checks.Review(SimpleNamespace(root=Path('project')),'main.js','Node',Path('node'),
                               'a'*64,Path('prepared'),'b'*64,1,checks.commands('Node','main.js',True))
        steps = (checks.Step('Syntax','Passed',0),checks.Step('Launch','Failed',1))
        sample = checks.diagnostics.Sample()
        sample.add(b'Error: Cannot find module demo')
        before = checks.Result(review,'now',steps,checks.diagnostics.diagnose(review,steps[-1],sample))
        trial = ui.engine.Trial(before,review,None)
        def inspect(dialog):
            run,trust = dialog.findChildren(QCheckBox)
            button = next(b for b in dialog.findChildren(QPushButton) if b.text()=='Apply and recheck')
            trust.setChecked(True)
            self.assertFalse(button.isEnabled())
            run.setChecked(True)
            self.assertTrue(button.isEnabled())
            button.click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,trial)
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_build_history_filter_and_review(self):
        import qt_migration_build_history as ui
        import qt_desktop as q
        import test_migration_build_history as fixtures
        from PySide6.QtWidgets import QApplication, QWidget, QLineEdit, QPushButton, QTableWidget, QPlainTextEdit
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        f = fixtures.BuildHistory('test_rank_and_scope')
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.track()
        f.run_trial()
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.directory = f.folder
        def inspect(dialog):
            view = dialog.findChild(QTableWidget)
            search = dialog.findChild(QLineEdit)
            buttons = {b.text():b for b in dialog.findChildren(QPushButton)}
            self.assertIn('Successful trials',dialog.findChild(QPlainTextEdit).toPlainText())
            self.assertFalse(buttons['Verify copy'].isEnabled())
            search.setText('absent')
            self.assertEqual(view.rowCount(),0)
            self.assertFalse(buttons['Restart review'].isEnabled())
            search.setText('main.py')
            self.assertEqual(view.rowCount(),1)
            buttons['Restart review'].click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,f.entry,f.rows())
        w.job.assert_called_once()
        self.assertEqual(w.job.call_args.args[0],'Revalidate original inputs')
        w.close()

    def test_knowledge_filters(self):
        import qt_migration_knowledge as ui
        import qt_desktop as q
        import test_migration_knowledge as fixtures
        from PySide6.QtWidgets import QApplication, QWidget, QLineEdit, QPushButton, QTableWidget, QPlainTextEdit, QComboBox
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        f = fixtures.Knowledge('test_different_context')
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.run_trial()
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.directory = f.folder
        def inspect(dialog):
            view = dialog.findChild(QTableWidget)
            search = dialog.findChild(QLineEdit)
            tool,scope = dialog.findChildren(QComboBox)
            detail = dialog.findChild(QPlainTextEdit)
            self.assertIn('Launch passed on 1',detail.toPlainText())
            self.assertNotIn('private-marker',detail.toPlainText())
            self.assertEqual([b.text() for b in dialog.findChildren(QPushButton)],['Close'])
            search.setText('not here')
            self.assertEqual(view.rowCount(),0)
            self.assertEqual(detail.toPlainText(),'')
            search.setText('Syntax')
            self.assertEqual(view.rowCount(),1)
            tool.setCurrentText('Node')
            self.assertEqual(view.rowCount(),0)
            tool.setCurrentText('Python')
            scope.setCurrentText('Multiple ZIPs')
            self.assertEqual(view.rowCount(),0)
            scope.setCurrentText('Launch passed')
            self.assertEqual(view.rowCount(),1)
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,ui.engine.catalog(w.directory,f.other()))
        w.job.assert_not_called()
        w.close()

    def test_prevention_review(self):
        import qt_migration_prevention as ui
        import migration_prevention as engine
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QTableWidget, QPlainTextEdit
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        report = engine.Forecast((engine.Finding('Conflict','web','npm version drift','Evidence','Check lock'),
                                  engine.Finding('History','Node','Syntax','2 ZIPs','Inspect entry')),'Tool family only')
        def inspect(box):
            view = box.findChild(QTableWidget)
            detail = box.findChild(QPlainTextEdit)
            self.assertIn('Check lock',detail.toPlainText())
            view.selectRow(1)
            self.assertIn('Inspect entry',detail.toPlainText())
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,report)
        w.job.assert_not_called()
        w.close()

    def test_preventative_plan_review(self):
        import qt_migration_prevention as ui
        import migration_prevention as engine
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QTableWidget, QPlainTextEdit, QPushButton
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        f = engine.Finding('Conflict','web','npm version drift','Evidence','Check lock','lock','Node')
        seen = []
        def inspect(box):
            seen.append(box.windowTitle())
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            if 'Plan repairs' in buttons:
                buttons['Plan repairs'].click()
            else:
                view = box.findChild(QTableWidget)
                detail = box.findChild(QPlainTextEdit)
                self.assertIn('Check lock',detail.toPlainText())
                view.selectRow(view.rowCount()-1)
                self.assertIn('build receipt',detail.toPlainText())
                buttons['Save private plan'].click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect),patch.object(ui.planner,'destination',return_value=''), \
                patch.object(ui.planner.engine,'save') as save:
            ui.show(w,engine.Forecast((f,),''))
            save.assert_not_called()
        self.assertEqual(seen,['Build risks','Preventative repair plan'])
        w.job.assert_not_called()
        w.close()

    def test_preventative_trial_consent(self):
        import qt_migration_preventative_execution as ui
        import test_migration_preventative_execution as fixtures
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        f = fixtures.Execution('test_trial_approval_and_publish')
        self.addCleanup(f.doCleanups)
        f.setUp()
        trial = f.pins()
        seen = []
        def inspect(box):
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            seen.append(set(buttons))
            if 'Run disposable trial' in buttons:
                buttons['Run disposable trial'].click()
            if 'Save verified ZIP' in buttons:
                buttons['Save verified ZIP'].click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect),patch.object(ui,'destination',return_value=str(f.workspace)):
            ui.show(w,trial)
            ui.show(w,trial,ui.engine.execute(trial,approved=True))
        self.assertIn('Run disposable trial',seen[0])
        self.assertIn('Save verified ZIP',seen[1])
        self.assertEqual(w.confirm.call_count,2)
        w.job.assert_not_called()
        w.close()

    def test_preventative_receipts(self):
        import qt_migration_preventative_history as ui
        import qt_migration_import as importer
        import test_migration_preventative_history as fixtures
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QTableWidget, QComboBox, QPushButton
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        f = fixtures.Receipts('test_link_and_forget')
        self.addCleanup(f.doCleanups)
        f.setUp()
        w.directory = f.folder
        result = f.save(f.run_trial())
        saved,trial = ui.engine.timeline(f.folder)
        checked = ui.engine.reconcile(f.folder,saved)
        def inspect(box):
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            self.assertTrue(buttons['Review corrected'].isEnabled())
            buttons['Forget receipt'].click()
            box.findChild(QComboBox).setCurrentText('Trials')
            self.assertEqual(box.findChild(QTableWidget).rowCount(),1)
            self.assertFalse(buttons['Review corrected'].isEnabled())
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,(checked,trial))
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        with patch.object(importer,'destination',return_value=str(f.workspace)), \
                patch.object(importer.QInputDialog,'getText',return_value=('new',True)):
            importer.launch(w,archive=result.saved,expected=checked.output_hash)
        result.saved.write_bytes(f.zip.read_bytes())
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            w.job.call_args.args[1](lambda msg:None,None)
        w.close()

    def test_project_recovery_center(self):
        import qt_project_recovery_center as ui
        import qt_migration_build_history as build
        import qt_desktop as q
        from PySide6.QtWidgets import QApplication, QWidget, QTableWidget, QComboBox, QPushButton, QLineEdit
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        rows = (ui.engine.Item('source','Build',0,'Unfinished trial','Inspect','abc',(1,'trial')),
                ui.engine.Item('source','Backup',2,'Unchecked','Verify','vault',Path('vault/index')))
        def inspect(box):
            view = box.findChild(QTableWidget)
            self.assertEqual(view.rowCount(),2)
            box.findChildren(QComboBox)[0].setCurrentText('Build')
            self.assertEqual(view.rowCount(),1)
            search = box.findChild(QLineEdit)
            search.setText('missing')
            self.assertEqual(view.rowCount(),0)
            search.clear()
            next(b for b in box.findChildren(QPushButton) if b.text()=='Review build').click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect),patch.object(build,'launch') as launch:
            ui.show(w,ui.engine.Report(rows,(),()))
            self.assertEqual(launch.call_args.args[2:],(1,'trial'))
        w.job.assert_not_called()
        w.close()

    def test_recovery_assessment(self):
        import qt_project_recovery_assessment as ui
        import qt_desktop as q
        import test_project_recovery_assessment as fixtures
        from PySide6.QtWidgets import QWidget, QTableWidget, QPushButton, QLineEdit
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.confirm = Mock(return_value=False)
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        case = fixtures.Evidence()
        self.addCleanup(case.doCleanups)
        case.setUp()
        def inspect(box):
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            view = box.findChild(QTableWidget)
            self.assertEqual(view.item(0,2).text(),'40')
            search = box.findChild(QLineEdit)
            search.setText('missing XYZ')
            self.assertFalse(buttons['Test restore'].isEnabled())
            search.clear()
            buttons['Test restore'].click()
            w.confirm.assert_called_once()
            w.job.assert_not_called()
            buttons['Compare source'].click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect),patch.object(ui,'destination',return_value=case.f.src), \
                patch('qt_recovery_readiness.actions.destination',return_value=case.f.scratch):
            ui.show(w,case.report())
        result = w.job.call_args.args[1](lambda msg:None,None)
        self.assertTrue(result.rows[0].comparison.matches)
        w.close()

    def test_recovery_analytics(self):
        import qt_desktop as q
        import qt_recovery_analytics as ui
        import test_recovery_analytics as cases
        from PySide6.QtWidgets import QWidget, QTableWidget, QPushButton, QLineEdit, QComboBox, QPlainTextEdit
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        rows = (cases.analyze([]),cases.analyze(cases.series(),id=2,vault='V:/Second'))
        def inspect(box):
            table = box.findChild(QTableWidget)
            self.assertEqual(table.rowCount(),2)
            search = box.findChild(QLineEdit)
            search.setText('unknown')
            self.assertEqual(table.rowCount(),0)
            search.clear()
            box.findChild(QComboBox).setCurrentText('Stable')
            self.assertEqual(table.rowCount(),1)
            self.assertIn('6 latest-copy passes',box.findChild(QPlainTextEdit).toPlainText())
            next(b for b in box.findChildren(QPushButton) if b.text()=='Recovery drills').click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect),patch('qt_recovery_drills.show') as history:
            ui.show(w,rows)
            history.assert_called_once_with(w,2)
        w.close()

    def test_adaptive_scheduling(self):
        import qt_desktop as q
        import qt_adaptive_recovery as ui
        from PySide6.QtWidgets import QWidget, QPushButton, QLineEdit
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.job = Mock()
        w.directory = Path.cwd()
        w.confirm = Mock(side_effect=[False,True])
        plan = ui.engine.Plan('Drill',1,2,'Example','Vault',7,1,1750000000,'Increase',('Review',))
        def inspect(box):
            button = next(b for b in box.findChildren(QPushButton) if b.text()=='Review change')
            search = box.findChild(QLineEdit)
            search.setText('absent')
            self.assertFalse(button.isEnabled())
            search.clear()
            button.click()
            w.job.assert_not_called()
            button.click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect),patch.object(ui.engine,'apply') as apply:
            ui.show(w,(plan,))
            w.job.assert_called_once()
            w.job.call_args.args[1](str,None)
            apply.assert_called_once_with(w.directory,plan,str,None,approved=True)
        w.close()

    def test_recovery_policy_assignment(self):
        import qt_desktop as q
        import qt_recovery_policies as ui
        from PySide6.QtWidgets import QWidget, QPushButton, QLineEdit, QTableWidget
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.confirm = Mock(side_effect=[False,True])
        with tempfile.TemporaryDirectory() as tmp:
            w.directory = Path(tmp).resolve()
            paths = [str(w.directory/k) for k in ('policy-demo1','policy-demo2','third')]
            report = ui.engine.scan(w.directory,extra=paths)
            def inspect(box):
                buttons = {b.text():b for b in box.findChildren(QPushButton)}
                self.assertFalse(buttons['Edit'].isEnabled())
                box.findChild(QLineEdit).setText('policy-demo')
                buttons['Select visible'].click()
                self.assertEqual(len(box.findChild(QTableWidget).selectionModel().selectedRows()),2)
                buttons['Assign policy'].click()
                self.assertFalse(ui.engine.load(w.directory).assignments)
                buttons['Assign policy'].click()
                return ui.QDialog.Rejected
            with patch.object(ui.QDialog,'exec',inspect),patch.object(ui,'launch') as reload:
                ui.show(w,report)
                reload.assert_called_once()
            self.assertEqual(set(ui.engine.load(w.directory).assignments),set(paths[:2]))
        w.close()

    def test_compliance_dispatch_and_filter(self):
        import qt_desktop as q
        import qt_recovery_drift as ui
        import recovery_policies as p
        from PySide6.QtWidgets import QWidget, QPushButton, QComboBox, QTableWidget
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.safe = lambda fn:fn()
        w.button = q.Studio.button.__get__(w)
        w.confirm = Mock(return_value=True)
        w.job = Mock()
        with tempfile.TemporaryDirectory() as tmp:
            w.directory = Path(tmp).resolve()
            p.save(w.directory,p.load(w.directory),sources=[str(w.directory/'demo')],assign='Experimental',approved=True)
            self.assertFalse(ui.dispatch(w))
            def inspect(box):
                table = box.findChild(QTableWidget)
                self.assertEqual(table.rowCount(),2)
                box.findChild(QComboBox).setCurrentText('Critical')
                self.assertEqual(table.rowCount(),1)
                buttons = {b.text():b for b in box.findChildren(QPushButton)}
                buttons['Enable monitoring'].click()
                return ui.QDialog.Rejected
            with patch.object(ui.QDialog,'exec',inspect):
                ui.show(w,ui.engine.check(w.directory))
            self.assertFalse(ui.dispatch(w))
            w.next_drift = 0
            self.assertTrue(ui.dispatch(w))
            self.assertFalse(ui.dispatch(w))
            w.job.assert_called_once()
            ui.engine.monitor(w.directory,False)
            self.assertFalse((w.directory/ui.engine.FLAG).exists())
        w.close()

    def test_recovery_remediation_review(self):
        import qt_desktop as q
        import qt_recovery_remediation as ui
        import test_recovery_remediation as fixtures
        from PySide6.QtWidgets import QWidget, QPushButton, QLineEdit, QPlainTextEdit
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        case = fixtures.Planning()
        self.addCleanup(case.doCleanups)
        case.setUp()
        blocked, = ui.engine.scan(case.app)
        pending = case.ready()
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        def inspect(box):
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            button = buttons['Approve plan']
            detail = box.findChild(QPlainTextEdit).toPlainText()
            self.assertEqual(button.isEnabled(),'RESOLVE FIRST' not in detail)
            self.assertIn('ORDERED STEPS',detail)
            button.click()
            box.findChild(QLineEdit).setText('no matching plans')
            self.assertFalse(button.isEnabled())
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,[blocked])
            ui.show(w,[pending])
        w.confirm.assert_called_once()
        w.job.assert_not_called()
        w.close()

    def test_schedule_execution_dialog(self):
        import qt_desktop as q
        import qt_recovery_execution as ui
        import test_recovery_execution as fixtures
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        case = fixtures.Execution()
        self.addCleanup(case.doCleanups)
        case.setUp()
        w = QWidget()
        w.directory = case.app
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        def inspect(box):
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            view = box.findChild(QTableWidget)
            if 'Apply change' in buttons:
                self.assertEqual(view.rowCount(),2)
                view.selectRow(1)
                buttons['Apply change'].click()
            else:
                self.assertEqual(view.rowCount(),1)
                buttons['Roll back'].click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,(),case.plan)
            case.apply(case.backup)
            ui.show(w,ui.engine.history(case.app))
        self.assertEqual(w.confirm.call_count,2)
        w.job.assert_not_called()
        w.close()

    def test_recovery_effectiveness_filters(self):
        import qt_desktop as q
        import qt_recovery_effectiveness as ui
        import test_recovery_effectiveness as fixtures
        from PySide6.QtWidgets import QWidget, QLineEdit, QPlainTextEdit, QTableWidget, QComboBox
        app = q.QApplication.instance() or q.QApplication([])
        case = fixtures.Effectiveness()
        self.addCleanup(case.doCleanups)
        case.correction()
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        def inspect(box):
            view = box.findChild(QTableWidget)
            self.assertEqual(view.rowCount(),1)
            self.assertIn(case.r.token,box.findChild(QPlainTextEdit).toPlainText())
            outcome = box.findChildren(QComboBox)[-1]
            outcome.setCurrentText('Cleared')
            self.assertEqual(view.rowCount(),0)
            outcome.setCurrentText('Pending')
            self.assertEqual(view.rowCount(),1)
            box.findChild(QLineEdit).setText('unrelated receipt')
            self.assertFalse(box.findChild(QPlainTextEdit).toPlainText())
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,ui.engine.scan(case.app))
        w.close()

    def test_policy_optimization_preview(self):
        import qt_desktop as q
        import qt_recovery_optimization as ui
        import test_recovery_optimization as fixtures
        from PySide6.QtWidgets import QWidget, QPushButton, QPlainTextEdit, QComboBox
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        w.confirm = Mock(return_value=False)
        def inspect(box):
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            save = buttons['Save policy copy']
            self.assertTrue(save.isEnabled())
            buttons['Current limits'].click()
            self.assertFalse(save.isEnabled())
            box.findChildren(QComboBox)[0].setCurrentText('Weekly')
            self.assertIn('WEAKER LIMITS',box.findChild(QPlainTextEdit).toPlainText())
            save.click()
            return ui.QDialog.Rejected
        with patch.object(ui.QDialog,'exec',inspect),patch.object(ui.QInputDialog,'getText',return_value=('Example',True)):
            ui.show(w,ui.engine.analyze(*fixtures.fixture(),()))
        w.confirm.assert_called_once()
        w.close()

    def test_development_hub_routes(self):
        from contextlib import ExitStack
        from PySide6.QtWidgets import QWidget,QPushButton,QTableWidget
        import qt_desktop as q
        import qt_development_hub as ui

        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        targets = """development.launch project_registry.open_registry workspace_consolidation.launch git_worktrees.launch project_schedule.show
            migration_lifecycle.launch migration_history.launch migration_knowledge.launch
            project_recovery_center.launch backup_dashboard.launch recovery_drills.show
            recovery_policies.launch recovery_effectiveness.launch recovery_optimization.launch""".split()
        def inspect(box):
            self.assertEqual(box.findChild(QTableWidget).rowCount(),7)
            for button in box.findChildren(QPushButton):
                if button.text() not in ('Check again','Close','Run pilot'):
                    button.click()
            return ui.QDialog.Rejected
        with ExitStack() as stack:
            directory = stack.enter_context(tempfile.TemporaryDirectory())
            tools = [stack.enter_context(patch('qt_'+name,autospec=True)) for name in targets]
            stack.enter_context(patch.object(ui.QDialog,'exec',inspect))
            ui.show(w,ui.audit.inspect(Path(directory)))
            for tool in tools:
                tool.assert_called_once()
        w.close()

    def test_pilot_consent_and_export(self):
        from PySide6.QtWidgets import QWidget,QPushButton,QCheckBox,QTableWidget
        from unittest.mock import Mock
        import qt_desktop as q
        import qt_development_pilot as ui
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        hub = ui.QDialog(w)
        w.job = Mock()
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as tmp:
            root = Path(tmp).resolve()
            (root/'private.py').write_text('# demo')
            with patch.object(ui.QFileDialog,'getExistingDirectory',return_value=str(root)), \
                    patch.object(ui.QDialog,'exec',return_value=ui.QDialog.Rejected):
                ui.launch(w,hub)
                w.job.assert_not_called()
            def accept(box):
                git,live,trial = box.findChildren(QCheckBox)
                self.assertFalse(git.isChecked() or live.isEnabled() or trial.isChecked())
                return ui.QDialog.Accepted
            with patch.object(ui.QFileDialog,'getExistingDirectory',return_value=str(root)), \
                    patch.object(ui.QDialog,'exec',accept):
                ui.launch(w,hub)
            report = w.job.call_args.args[1](lambda msg:None,None)
            def save(box):
                self.assertEqual(box.findChild(QTableWidget).rowCount(),1)
                next(b for b in box.findChildren(QPushButton) if b.text()=='Save counts only').click()
                return ui.QDialog.Accepted
            path = root/'counts.json'
            with patch.object(ui.QFileDialog,'getSaveFileName',return_value=(str(path),'')), \
                    patch.object(ui.QDialog,'exec',save):
                ui.show(w,report)
            self.assertNotIn('private',path.read_text())
        w.close()

    def test_pilot_diagnostics_paging_and_recheck(self):
        from PySide6.QtWidgets import QWidget,QPushButton,QTableWidget,QLineEdit,QCheckBox
        from unittest.mock import Mock
        import qt_desktop as q
        import qt_development_pilot as ui
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        w.job = Mock()
        w.confirm = Mock(side_effect=[False,True])
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as tmp:
            root = Path(tmp).resolve()
            (root/'.git').mkdir()
            (root/'sample.py').write_text('pass')
            report = ui.pilot.run(root,expected=[f'folder{i}' for i in range(260)])
            def inspect(box):
                table = box.findChild(QTableWidget)
                buttons = {b.text():b for b in box.findChildren(QPushButton)}
                self.assertEqual(table.rowCount(),100)
                buttons['Next'].click()
                buttons['Next'].click()
                self.assertEqual(table.rowCount(),61)
                box.findChild(QCheckBox).click()
                box.findChild(QLineEdit).setText('folder259')
                self.assertEqual(table.rowCount(),1)
                buttons['Recheck'].click()
                w.job.assert_not_called()
                buttons['Recheck'].click()
                return ui.QDialog.Accepted
            with patch.object(ui.QDialog,'exec',inspect):
                ui.show(w,report)
            w.job.assert_called_once()
            rerun = w.job.call_args.args[1](lambda msg:None,None)
            self.assertEqual(rerun.summary['changes']['unverified projects'],260)
        w.close()

    def test_backup_browser_deleted_file_and_history(self):
        import qt_desktop as q
        import qt_backup_dashboard as ui
        from PySide6.QtWidgets import QWidget, QPushButton, QTableWidget, QComboBox
        from PySide6.QtCore import QSettings
        app = q.QApplication.instance() or q.QApplication([])

        class Window(QWidget):
            button = q.Studio.button

            def safe(self, fn):
                fn()

            def confirm(self, title, msg):
                return True

            def job(self, name, run, done, cancellable):
                done(run(lambda msg: None, None))

        w = Window()
        b = ui.engine.backup
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name == 'nt' else None) as tmp:
            root = Path(tmp).resolve()
            project, dest = root/'project', root/'backups'
            project.mkdir()
            dest.mkdir()
            (project/'keep').write_bytes(b'keep')
            (project/'test.txt').write_bytes(b'old')
            first = b.create(b.preview(project, dest, exclusions=b.GENERATED))
            (project/'test.txt').unlink()
            last = b.create(b.preview(project, dest, exclusions=b.GENERATED))
            report = ui.engine.collection(dest, verify=True)
            store = QSettings(str(root/'prefs.ini'), QSettings.IniFormat)
            self.assertTrue(ui.prefs.record(report, store))
            ui.prefs.record(ui.engine.collection(dest), store)
            store = QSettings(str(root/'prefs.ini'), QSettings.IniFormat)
            key = ui.prefs.history_key(first)
            self.assertIn('UTC · Verified', store.value(key, [], type=list)[0])
            self.assertEqual(ui.engine.collection(dest).snapshots[0].integrity, 'Unchecked')
            seen = []

            def inspect(dialog):
                def click(name):
                    next(b for b in dialog.findChildren(QPushButton) if b.text() == name).click()
                if dialog.windowTitle() == 'Backup management dashboard':
                    click('Files and changes…')
                else:
                    dialog.findChildren(QComboBox)[1].setCurrentText('Deleted')
                    view = dialog.findChild(QTableWidget)
                    seen.append((view.item(0, 0).text(), view.item(0, 3).text()))
                    click('Restore file…')
                return ui.QDialog.Accepted

            with patch.object(ui.QDialog,'exec',inspect), patch.object(ui.prefs,'settings',return_value=store), \
                    patch.object(ui.actions,'recovery_destination',return_value=str(root)), \
                    patch.object(ui.actions,'receipt') as receipt:
                ui.show(w, report, last)
            self.assertEqual(seen, [('test.txt','Earlier')])
            self.assertEqual(receipt.call_args.args[-1].read_bytes(), b'old')
            self.assertFalse((project/'test.txt').exists())
        w.close()

    def test_consolidation_primary_and_confirmations(self):
        import qt_desktop as q
        import qt_workspace_consolidation as ui
        from PySide6.QtWidgets import QWidget,QPushButton,QTableWidget
        from unittest.mock import Mock
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        w.job = Mock()
        w.confirm = Mock(return_value=False)
        with tempfile.TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as tmp:
            root = Path(tmp).resolve()
            w.directory = root
            ws = root/'workspace'
            for name in ('first','second'):
                path = ws/name
                path.mkdir(parents=True)
                (path/'package.json').write_bytes(b'{}')
            dest = root/'vaults'
            dest.mkdir()
            groups,notes = ui.engine.scan(ws)
            lead,other = groups[0]
            ui.engine.backup.create(ui.engine.backup.preview(lead.path,dest))
            def inspect(box):
                view = box.findChild(QTableWidget)
                buttons = {b.text():b for b in box.findChildren(QPushButton)}
                self.assertFalse(buttons['Check full backup…'].isEnabled())
                view.selectRow(1)
                buttons['Use as primary'].click()
                self.assertEqual(view.item(1,3).text(),'Primary')
                self.assertTrue(buttons['Check full backup…'].isEnabled())
                buttons['Check full backup…'].click()
                return ui.QDialog.Accepted
            with patch.object(ui.QDialog,'exec',inspect),patch.object(ui,'choose',return_value=str(dest)):
                ui.show(w,str(ws),groups,notes)
            w.job.assert_called_once()
            _,run,done,_ = w.job.call_args.args
            plan = run(lambda msg:None,None)
            self.assertEqual(plan.pair.primary,other)
            done(plan)
            w.confirm.assert_called_once()
            w.confirm.return_value = True
            with patch.object(ui.QInputDialog,'getText',return_value=('wrong',True)),patch.object(ui,'notice'):
                done(plan)
            w.job.assert_called_once()
            self.assertTrue(lead.path.exists())
        w.close()

    def test_worktree_evidence_and_confirmation(self):
        from unittest.mock import Mock
        from PySide6.QtWidgets import QWidget,QComboBox,QPushButton,QTableWidget,QPlainTextEdit
        import qt_desktop as q
        import qt_git_worktrees as ui
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.directory = Path.home()
        w.safe = lambda fn:fn()
        w.job = Mock()
        w.confirm = Mock(return_value=True)
        root = Path.home()
        branch = ui.engine.Branch('main','a'*40,True,'Same tip',140)
        detached = ui.engine.Checkout(root/'demo','Linked','','b'*40,('refs/heads/main',),
                                     'Clean',(),('Detached HEAD',),(1,))
        group = ui.engine.Family(root/'host','sample/repo','main',(branch,),(detached,),(2,))
        def inspect(box):
            view = box.findChild(QTableWidget)
            mode = box.findChildren(QComboBox)[-1]
            mode.setCurrentText('Detached HEAD')
            self.assertEqual(view.rowCount(),1)
            self.assertIn('refs/heads/main',box.findChild(QPlainTextEdit).toPlainText())
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            self.assertFalse(buttons['Preview retirement…'].isEnabled())
            self.assertFalse(buttons['Preview dependency cleanup…'].isEnabled())
            mode.setCurrentText('All local branches')
            self.assertIn('Review',view.item(0,4).text())
            return ui.QDialog.Accepted
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,root,(group,),())
        plan = Mock(output='',phrase='RETIRE sample',snapshot=Mock(identities=((1,),(2,)),total=10,additional=10,files=(),source=root,vault=root/'vault'))
        ui.approve(w,plan)
        w.job.assert_called_once()
        with patch.object(ui.QInputDialog,'getText',return_value=('wrong',True)),patch.object(ui,'notice'):
            w.job.call_args.args[2]((root/'snapshot.json',1000))
        w.job.assert_called_once()
        w.close()

    def test_environment_review(self):
        from unittest.mock import Mock
        from PySide6.QtWidgets import QWidget,QComboBox,QPushButton
        import qt_desktop as q
        import qt_dependency_environments as ui
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        item = ui.env.Environment(Mock(path=Path.home(),role='Linked',branch='topic'),45,
                                  Mock(size=100,repeated=50),key='demo')
        def inspect(box):
            buttons = {b.text():b for b in box.findChildren(QPushButton)}
            self.assertFalse(buttons['Reconstruct…'].isEnabled())
            self.assertTrue(buttons['Preview cache…'].isEnabled())
            self.assertFalse(buttons['Preview idle cleanup…'].isEnabled())
            box.findChildren(QComboBox)[-1].setCurrentText('30 days')
            self.assertTrue(buttons['Preview idle cleanup…'].isEnabled())
            return ui.QDialog.Accepted
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,Path.home(),Mock(host=Path.home()),[item])
        w.close()

    def test_publication_consent_and_filters(self):
        from unittest.mock import Mock
        from PySide6.QtWidgets import QWidget,QComboBox,QTableWidget,QPlainTextEdit,QLineEdit
        import qt_desktop as q
        import qt_publication_audit as ui
        app = q.QApplication.instance() or q.QApplication([])
        w = QWidget()
        w.button = q.Studio.button.__get__(w)
        w.safe = lambda fn:fn()
        w.confirm = Mock(return_value=False)
        w.job = Mock()
        group = Mock(origin='sample/repo')
        parent = Mock()
        ui.launch(w,parent,group)
        parent.accept.assert_not_called()
        w.job.assert_not_called()
        w.confirm.return_value = True
        ui.launch(w,parent,group)
        w.job.assert_called_once()
        e = ui.engine.Entry
        entries = (e(Path.home()/'host','main','a'*40,'Same tip','Fully published','main','a'*40,1,0,()),
                   e(Path.home()/'experiment','','b'*40,'Detached','Fully published','release','',0,0,()))
        report = ui.engine.Report(group.origin,'now',entries,2,('release',),0,())
        def inspect(box):
            view = box.findChild(QTableWidget)
            self.assertEqual(view.rowCount(),2)
            box.findChild(QComboBox).setCurrentText('Detached HEAD')
            self.assertEqual(view.rowCount(),1)
            self.assertIn('Published through · release',box.findChild(QPlainTextEdit).toPlainText())
            box.findChild(QLineEdit).setText('absent')
            self.assertEqual(view.rowCount(),0)
            self.assertFalse(box.findChild(QPlainTextEdit).toPlainText())
            return ui.QDialog.Accepted
        with patch.object(ui.QDialog,'exec',inspect):
            ui.show(w,group,report)
        w.close()
