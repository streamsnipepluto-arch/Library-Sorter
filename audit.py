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
sorter spatial storage time_machine transfer_recovery weekly pipelines development_discovery github_reconciliation project_intelligence project_dashboard project_registry project_monitor project_risk project_protection project_backup project_schedule backup_dashboard workspace_consolidation git_worktrees dependency_environments publication_audit backup_retention recovery_readiness project_portability destination_compatibility migration_package migration_import migration_validation migration_repair migration_execution migration_recovery migration_history migration_health migration_retention migration_lifecycle migration_handoff migration_environment migration_provision migration_multi migration_readiness migration_diagnostics migration_build_repair migration_build_history migration_knowledge migration_prevention migration_preventative migration_preventative_execution migration_preventative_history project_recovery_center project_recovery_assessment recovery_drills recovery_analytics adaptive_recovery recovery_policies recovery_drift recovery_remediation recovery_execution recovery_effectiveness recovery_optimization development_audit development_pilot media_metadata timeline phone cleanup destinations discovery integration universal_index manual_bin app_cleanup review_export deep_storage universal_duplicates duplicate_cleanup purge_audit reclamation scan_schedule live_sources import_sessions media_ratings shoot camera_import media_catalog visual_stacks photo_quality editor_handoff""".split()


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
    migration = '--windows-migration' in sys.argv[1:]
    if migration and (os.name!='nt' or sys.platform!='win32'):
        print('INCOMPLETE - Migration verification requires native Windows.')
        return 2
    production = '--production' in sys.argv[1:]
    development = '--development' in sys.argv[1:]
    if development and (migration or production or native):
        raise SystemExit('Run development verification separately.')
    if migration and (production or '--windows-purge' in sys.argv):
        raise SystemExit('Run migration verification separately.')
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
    if migration:
        print('Running disposable Windows migration checks.',flush=True)
    elif production:
        from importlib.util import find_spec
        missing = [name for name in ('av','PIL','numpy','miniaudio','cv2') if find_spec(name) is None]
        if missing:
            print('INCOMPLETE · Missing packages',', '.join(missing))
            print('Install the missing media, playback or tracking tools and rerun Production-Audit.cmd.')
            return 2
        print('Running disposable production workflow and stress tests.',flush=True)
    else:
        print('Running Library Sorter checks. A test window may appear briefly.',flush=True)
    # Windows TEMP normally lives under AppData, which production scanning excludes.
    with tempfile.TemporaryDirectory(prefix='SorterTest-',dir=Path.home() if os.name=='nt' else None) as folder, tempfile.NamedTemporaryFile(
            mode='w',encoding='utf-8',dir=reports,prefix='migration-audit-' if migration else 'development-audit-' if development else 'production-audit-' if production else 'audit-',suffix='.txt',delete=False) as report:
        print('Report:',report.name,flush=True)
        print(TITLE,datetime.now().isoformat(timespec='seconds'),
              sys.platform,sys.version.split()[0],file=report)
        if not migration:
            print('Drive transfers use temporary fixtures and simulated volume identities. Physical drives and visual quality require manual checks.',file=report)
        tempfile.tempdir=folder
        os.environ['LOCALAPPDATA']=folder
        if migration:
            names = ['test_migration_native','test_migration_multi','test_migration_readiness','test_migration_diagnostics','test_migration_build_repair','test_migration_build_history','test_migration_knowledge','test_migration_prevention','test_migration_preventative','test_migration_preventative_execution','test_migration_preventative_history','test_project_recovery_center','test_project_recovery_assessment','test_recovery_drills','test_recovery_analytics','test_adaptive_recovery','test_recovery_policies','test_recovery_drift','test_recovery_remediation','test_recovery_execution','test_recovery_effectiveness','test_recovery_optimization','test_development_audit','test_migration_provision','test_migration_environment','test_migration_handoff','test_migration_lifecycle']
            print('Windows',sys.getwindowsversion().build,'- single host, separate local databases.',file=report)
            print('Synthetic data only. Manual approvals simulated. No transferred code executed.',file=report)
        elif development:
            from development_audit import MILESTONES
            names = ['test_'+m for m in MILESTONES]+['test_development_audit','test_development_pilot','test_workspace_consolidation','test_git_worktrees','test_dependency_environments','test_publication_audit','test_qt_development']
            print('05.01–05.50 plus integration and desktop routes. Disposable fixtures only.',file=report)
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
        if migration:
            print('Verify a disposable handoff on two physical PCs before migrating real projects.',file=report)
        elif production:
            print('Open both exports in your editor and test a disposable restore from a separate physical drive.',file=report)
        else:
            print('Confirm the weekly buttons, counts and destination paths fit your screen at normal scaling.',file=report)
        print('Use only disposable files to check real external transfers and Recovery.',file=report)
        incomplete = native and result.testsRun!=purge_audit.EXPECTED
        if development:
            missing = set(names)-{name.split('.')[0] for _,name in result.times}
            if missing:
                print('INCOMPLETE - Missing modules:',sorted(missing),file=report)
                incomplete = True
        if (migration or development) and result.wasSuccessful():
            # Require both native file handling and the complete fixture path.
            ran = {name for _,name in result.times}
            if not {'test_development_audit.Integration.test_discovery_to_recovery',
                    'test_migration_native.WindowsFiles.test_exclusive_zip_lock_then_retry',
                    'test_migration_native.RoundTrip.test_repair_rollback_repair_and_signoff'} <= ran:
                print('INCOMPLETE - Required migration checks missing.',file=report)
                incomplete = True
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
