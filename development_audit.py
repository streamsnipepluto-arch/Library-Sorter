"""Read-only structural checks for existing development stores. No drive discovery."""
from contextlib import closing
from dataclasses import dataclass
import sqlite3

from duplicates import checkpoint
import recovery_policies as policies

# In milestone order. Native migration verification is a fixture, not a runtime module.
MILESTONES = """development_discovery github_reconciliation project_intelligence project_dashboard
project_registry project_monitor project_risk project_protection project_backup backup_dashboard
project_schedule backup_retention recovery_readiness project_portability destination_compatibility
migration_package migration_import migration_validation migration_repair migration_execution
migration_recovery migration_history migration_health migration_retention migration_lifecycle
migration_handoff migration_native migration_environment migration_provision migration_multi
migration_readiness migration_diagnostics migration_build_repair migration_build_history migration_knowledge
migration_prevention migration_preventative migration_preventative_execution migration_preventative_history
project_recovery_center project_recovery_assessment recovery_drills recovery_analytics adaptive_recovery
recovery_policies recovery_drift recovery_remediation recovery_execution recovery_effectiveness recovery_optimization""".split()

STORES = (
    ('Registry','project-registry.sqlite3','projects','roots events project_watch project_alert'),
    ('Backup schedules','project-schedules.sqlite3','schedules',''),
    ('Migration history','migration-history.sqlite3','copies','events migration_lifecycle migration_handoff migration_health build_trials preventative_receipts build_signals'),
    ('Recovery drills','recovery-drills.sqlite3','drills','trials'),
    ('Policy assignments',policies.DB,'assignments','profiles'),
    ('Policy findings','recovery-drift.sqlite3','findings','clock'),
    ('Plan reviews','recovery-plan-reviews.sqlite3','reviews',''),
)


@dataclass(frozen=True)
class Store:
    label: str
    filename: str
    status: str
    count: int | None
    detail: str


def inspect(directory,progress=lambda msg:None,cancel=None):
    reports = []
    for label,filename,primary,related in STORES:
        checkpoint(cancel)
        progress('Checking '+label)
        path = directory/filename
        try:
            path.stat()
        except FileNotFoundError:
            reports.append(Store(label,filename,'Unused',None,'No local database yet.'))
            continue
        except OSError:
            reports.append(Store(label,filename,'Review',None,'Cannot access this location.'))
            continue
        try:
            with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
                db.set_progress_handler(lambda:int(cancel is not None and cancel.is_set()),2000)
                db.execute('BEGIN')
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                missing = {primary,*related.split()}-tables
                if missing:
                    raise ValueError('Missing tables · '+', '.join(sorted(missing)))
                if db.execute('PRAGMA quick_check(1)').fetchone()!=('ok',):
                    raise ValueError('SQLite integrity check failed.')
                if db.execute('PRAGMA foreign_key_check').fetchone():
                    raise ValueError('Broken foreign key reference.')
                if filename==policies.DB:
                    policies.load(directory)
                if 'policy_baselines' in tables and db.execute("""SELECT 1 FROM policy_baselines b
                        LEFT JOIN policy_receipts r ON b.token=r.token WHERE r.token IS NULL LIMIT 1""").fetchone():
                    raise ValueError('A policy baseline has no receipt.')
                count = db.execute(f'SELECT count(*) FROM {primary}').fetchone()[0]
                reports.append(Store(label,filename,'Checked',count,'Primary table · '+primary))
        except (sqlite3.Error,OSError,ValueError,TypeError,AttributeError) as exc:
            checkpoint(cancel)
            reports.append(Store(label,filename,'Review',None,str(exc)))
    checkpoint(cancel)
    return tuple(reports)
