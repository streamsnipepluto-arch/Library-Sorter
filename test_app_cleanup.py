"""No real software scans, Settings launches or uninstalls."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,MagicMock
import app_cleanup as ac


class Software(unittest.TestCase):
    def test_suggestions_are_narrow(self):
        self.assertTrue(ac.App('user','Example Free Trial').reason)
        self.assertTrue(ac.App('user','HP JumpStarts').reason)
        for name in ['NVIDIA Trial','Audio Driver Trial','Adobe Trial','Python Trial','Security Trial',
                     'Example','Blender','Trialware Antivirus','Visual C++ Redistributable','Evaluation tools']:
            self.assertFalse(ac.App('key',name).reason)
        self.assertFalse(ac.App('key','Trial',protected=True).reason)

    def test_desktop_filters_and_estimate(self):
        fields=dict(DisplayName='A',EstimatedSize=1024,UninstallString='never run')
        self.assertEqual(ac.desktop_app('key',fields).size,1048576)
        self.assertIsNone(ac.desktop_app('key',dict(fields,SystemComponent=1)))
        self.assertIsNone(ac.desktop_app('key',dict(fields,ParentKeyName='Parent')))
        self.assertTrue(ac.desktop_app('key',dict(fields,NoRemove=1)).protected)
        self.assertEqual(ac.desktop_app('key',dict(fields,EstimatedSize='unknown')).size,0)

    def test_current_user_packages(self):
        payload=b'[{"Name":"Microsoft.BingNews","PackageFamilyName":"News_id","NonRemovable":false},{"Name":"test","PackageFamilyName":"test_id","IsFramework":true},{"Name":"Microsoft.Getstarted","PackageFamilyName":"Tips_id","NonRemovable":true}]'
        with patch.dict(ac.os.environ,SystemRoot='C:/Windows'),patch.object(ac.subprocess,'CREATE_NO_WINDOW',0,create=True),patch.object(ac.subprocess,'run') as run:
            run.return_value.stdout=payload
            apps=list(ac.packages())
            self.assertEqual(len(apps),2)
            self.assertTrue(apps[0].reason)
            self.assertFalse(apps[1].reason)
            command=run.call_args.args[0][-1]
            self.assertIn('Get-AppxPackage',command)
            self.assertNotIn('Remove-AppxPackage',command)
            self.assertNotIn('-AllUsers',command)

    def test_partial_scan_deduplicates(self):
        a=ac.App('u','Demo Trial')
        with patch.dict('sys.modules',winreg=MagicMock()),patch.object(ac,'registry',return_value=[a,a]),patch.object(ac,'packages',side_effect=OSError()):
            apps,notes=ac.scan()
            self.assertEqual(apps,[a])
            self.assertIn('Packaged apps unavailable',notes)

    def test_keep_and_search(self):
        a=ac.App('user','Trial','Example')
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            ac.keep(directory,a,True)
            with closing(ac.store(directory)) as db:
                saved={r[0] for r in db.execute('SELECT id FROM kept')}
            self.assertFalse(list(ac.filtered([a],saved,'Suggestions','')))
            self.assertEqual(list(ac.filtered([a],saved,'Keep','exam')),[a])
            ac.keep(directory,a,False)
            with closing(ac.store(directory)) as db:
                self.assertFalse(db.execute('SELECT id FROM kept').fetchall())

    def test_only_fixed_settings_uris(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(ac.os,'startfile',create=True) as launch:
            ac.settings(ac.App('a','danger & command'),Path(tmp))
            launch.assert_called_once_with('ms-settings:appsfeatures')
            ac.settings(ac.App('b','app',family='family?&'),Path(tmp))
            launch.assert_called_with('ms-settings:appsfeatures-app?family%3F%26')
            with closing(ac.store(Path(tmp))) as db:
                self.assertEqual(db.execute('SELECT DISTINCT action FROM reviews').fetchall(),[('Requested Settings',)])

    def test_cancel_keep_and_protected(self):
        review=ac.Review.__new__(ac.Review)
        review.w=None
        review.kept=set()
        with patch.object(ac,'settings') as launch,patch.object(ac.messagebox,'askokcancel',return_value=False) as ask:
            review.current=ac.App('a','Trial')
            review.open_settings()
            self.assertEqual(ask.call_args.kwargs['default'],'cancel')
            ask.return_value=True
            review.kept.add(ac.identity(review.current))
            review.open_settings()
            review.current=ac.App('b','GPU Driver')
            review.open_settings()
            launch.assert_not_called()
