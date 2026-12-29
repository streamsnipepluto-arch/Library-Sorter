"""Run the packaged regression suite and save a new local report."""
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
import uuid

ROOT=Path(__file__).resolve().parent
MODULES="""archive_index constellation dependency_map desktop drive_map drive_transfer
duplicates filing_rules hologram live_transfer recommendations recovery selection
sorter spatial storage time_machine transfer_recovery weekly pipelines media_metadata timeline phone cleanup destinations discovery integration universal_index manual_bin app_cleanup review_export deep_storage universal_duplicates duplicate_cleanup purge_audit reclamation scan_schedule live_sources import_sessions media_ratings shoot camera_import media_catalog visual_stacks photo_quality editor_handoff""".split()


class TimedResult(unittest.TextTestResult):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.times=[]

    def startTest(self,test):
        self.started=time.perf_counter()
        super().startTest(test)

    def stopTest(self,test):
        self.times.append((time.perf_counter()-self.started,test.id()))
        super().stopTest(test)


def main():
    native = sys.argv[1:2]==['--windows-purge']
    if native and os.name!='nt':
        print('INCOMPLETE · Windows purge audit requires native Windows. No purge attempted.')
        return 2
    sys.path.insert(0,str(ROOT))
    from berserk_brand import TITLE
    import purge_audit
    reports=Path(os.environ.get('LOCALAPPDATA',tempfile.gettempdir()))/'LibrarySorter'/'Reports'
    reports.mkdir(exist_ok=True,parents=True)
    if native:
        token = sys.argv[2] if len(sys.argv)>2 else uuid.uuid4().hex
        purge_audit.write(reports,token)
    print('Running Library Sorter checks. A test window may appear briefly.',flush=True)
    # Windows TEMP normally lives under AppData, which production scanning excludes.
    with tempfile.TemporaryDirectory(prefix='SorterTest-',dir=Path.home() if os.name=='nt' else None) as folder, tempfile.NamedTemporaryFile(
            mode='w',encoding='utf-8',dir=reports,prefix='audit-',suffix='.txt',delete=False) as report:
        print('Report:',report.name,flush=True)
        print(TITLE,datetime.now().isoformat(timespec='seconds'),
              sys.platform,sys.version.split()[0],file=report)
        print('Drive transfers use temporary fixtures and simulated volume identities. Physical drives and visual quality require manual checks.',file=report)
        tempfile.tempdir=folder
        os.environ['LOCALAPPDATA']=folder
        names = [] if native else ['test_'+name for name in MODULES]
        names.append('test_quarantine.PurgeAudit')
        if os.name=='nt':
            names.append('test_quarantine.WindowsPurge')
        print('Windows purge tests:', 'native, disposable files' if os.name=='nt' else 'NOT RUN',file=report)
        suite=unittest.defaultTestLoader.loadTestsFromNames(names)
        result=unittest.TextTestRunner(stream=report,verbosity=2,resultclass=TimedResult).run(suite)
        print('\nSlowest checks on this machine (including fixture setup)',file=report)
        for seconds,name in sorted(result.times,reverse=True)[:5]:
            print(f'{seconds:8.3f} s   {name}',file=report)
        print('\nDesktop and storage follow-up',file=report)
        print('Confirm the weekly buttons, counts and destination paths fit your screen at normal scaling.',file=report)
        print('Use only disposable files to check real external transfers and Recovery.',file=report)
        incomplete = native and result.testsRun!=purge_audit.EXPECTED
        label='FAILED' if not result.wasSuccessful() or not result.testsRun else 'INCOMPLETE' if result.skipped or incomplete else 'PASSED'
        summary=(f'{label}   {result.testsRun} tests   {len(result.failures)} failures   '
                 f'{len(result.errors)} errors   {len(result.skipped)} skipped')
        print(summary,file=report)
        print(summary)
        for test,why in result.skipped:
            print('Skipped',test.id(),why)
    if native:
        purge_audit.write(reports,token,Path(report.name),result)
    if native or '--ci' in sys.argv:
        print(Path(report.name).read_text(encoding='utf8').encode('ascii','replace').decode())
    elif sys.platform=='win32':
        try:
            os.startfile(report.name)
        except OSError:
            print('Open the report at the path above.')
    return {'FAILED':1,'INCOMPLETE':2,'PASSED':0}[label]


if __name__=='__main__':
    sys.exit(main())
