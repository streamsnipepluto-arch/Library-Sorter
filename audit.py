"""Run the packaged regression suite and save a new local report."""
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent
MODULES="""archive_index constellation dependency_map desktop drive_map drive_transfer
duplicates filing_rules hologram live_transfer recommendations recovery selection
sorter spatial storage time_machine transfer_recovery weekly pipelines media_metadata timeline phone cleanup destinations discovery""".split()


def main():
    sys.path.insert(0,str(ROOT))
    reports=Path(os.environ.get('LOCALAPPDATA',tempfile.gettempdir()))/'LibrarySorter'/'Reports'
    reports.mkdir(exist_ok=True,parents=True)
    print('Running Library Sorter checks. A test window may appear briefly.',flush=True)
    # Windows TEMP normally lives under AppData, which production scanning excludes.
    with tempfile.TemporaryDirectory(prefix='SorterTest-',dir=Path.home() if os.name=='nt' else None) as folder, tempfile.NamedTemporaryFile(
            mode='w',encoding='utf-8',dir=reports,prefix='audit-',suffix='.txt',delete=False) as report:
        print('Report:',report.name,flush=True)
        print('Library Sorter 03.08',datetime.now().isoformat(timespec='seconds'),
              sys.platform,sys.version.split()[0],file=report)
        print('Drive transfers use temporary fixtures and simulated volume identities. Physical drives and visual quality require manual checks.',file=report)
        tempfile.tempdir=folder
        os.environ['LOCALAPPDATA']=folder
        suite=unittest.defaultTestLoader.loadTestsFromNames(['test_'+name for name in MODULES])
        result=unittest.TextTestRunner(stream=report,verbosity=2).run(suite)
        label='FAILED' if not result.wasSuccessful() or not result.testsRun else 'INCOMPLETE' if result.skipped else 'PASSED'
        summary=(f'{label}   {result.testsRun} tests   {len(result.failures)} failures   '
                 f'{len(result.errors)} errors   {len(result.skipped)} skipped')
        print(summary,file=report)
        print(summary)
        for test,why in result.skipped:
            print('Skipped',test.id(),why)
    if sys.platform=='win32':
        try:
            os.startfile(report.name)
        except OSError:
            print('Open the report at the path above.')
    return {'FAILED':1,'INCOMPLETE':2,'PASSED':0}[label]


if __name__=='__main__':
    sys.exit(main())
