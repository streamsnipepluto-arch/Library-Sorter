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
sorter spatial storage storage_api time_machine transfer_recovery weekly pipelines media_metadata timeline phone cleanup destinations discovery integration universal_index manual_bin app_cleanup review_export deep_storage universal_duplicates duplicate_cleanup purge_audit reclamation scan_schedule live_sources import_sessions media_ratings shoot camera_import media_catalog visual_stacks photo_quality editor_handoff""".split()


DESKTOP = "qt_studio raw_engine audio_review audio_sync multicam production_projects nle_export edit_proxies media_cache production_archive production_recovery production_backups production_dashboard".split()

PRODUCTION = """camera_import shoot audio_review audio_sync multicam production_projects
nle_export edit_proxies media_cache production_archive production_recovery production_backups
production_dashboard production_workflow production_pilot video_acceleration adaptive_performance workload_schedule workload_queue operation_metrics shoot_workflow camera_devices ingest card_readiness backup_repair media_identity asset_library smart_collections visual_tags scene_tags semantic_video media_batch index_dashboard video_events incoming_shoots cross_camera camera_clock shoot_alignment camera_angles rough_cut cut_projects cut_playback cut_speech transcript_library speaker_groups dialogue_edit dialogue_cleanup cut_transitions cut_broll cut_story cut_shorts short_hooks short_batch short_music short_montage short_effects short_grade content_calendar post_copy cover_frames brand_kit""".split()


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
    production = '--production' in sys.argv[1:]
    desktop = '--desktop' in sys.argv[1:]
    if desktop and (production or native):
        raise SystemExit('Run the desktop check separately.')
    if production and native:
        raise SystemExit('Run the production and purge checks separately.')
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
    if production:
        from importlib.util import find_spec
        missing = [name for name in ('av','PIL','numpy') if find_spec(name) is None]
        if missing:
            print('INCOMPLETE · Missing packages',', '.join(missing))
            print('Open Browse footage for media tools and Group by audio for NumPy. Then rerun Production-Audit.cmd.')
            return 2
        print('Running disposable production workflow and stress tests.',flush=True)
    else:
        print('Running Library Sorter checks. A test window may appear briefly.',flush=True)
    # Windows TEMP normally lives under AppData, which production scanning excludes.
    with tempfile.TemporaryDirectory(prefix='SorterTest-',dir=Path.home() if os.name=='nt' else None) as folder, tempfile.NamedTemporaryFile(
            mode='w',encoding='utf-8',dir=reports,prefix='production-audit-' if production else 'desktop-audit-' if desktop else 'audit-',suffix='.txt',delete=False) as report:
        print('Report:',report.name,flush=True)
        print(TITLE,datetime.now().isoformat(timespec='seconds'),
              sys.platform,sys.version.split()[0],file=report)
        print('Drive transfers use temporary fixtures and simulated volume identities. Physical drives and visual quality require manual checks.',file=report)
        tempfile.tempdir=folder
        os.environ['LOCALAPPDATA']=folder
        if desktop:
            names = ['test_'+name for name in DESKTOP]
            print('Desktop, playback and production integration tests using disposable media.',file=report)
        elif production:
            names = ['test_'+name for name in PRODUCTION]
            print('Production workflow · synthetic clips, simulated drives, exports, backups and offline restore.',file=report)
            print('Load cases · 8 cameras, 500 revisions, 256 assets and a 32 MiB payload.',file=report)
        else:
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
        if production:
            print('Open both exports in your editor and test a disposable restore from a separate physical drive.',file=report)
        else:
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
