"""Summarize existing recovery evidence. Never infer identity from a display name."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
import sqlite3

import backup_dashboard as backups
from duplicates import checkpoint
import migration_health as health
import migration_history as history
import migration_lifecycle as lifecycle
import migration_preventative_history as preventative
import project_schedule as schedules

LEVELS = ('Urgent','Review','Unchecked','Recorded')
AREAS = ('Backup','Migration','Build','Preventative')
ERRORS = (OSError,ValueError,sqlite3.Error,TypeError,KeyError)


@dataclass(frozen=True)
class Item:
    project: str
    area: str
    rank: int
    status: str
    advice: str
    detail: str
    ref: object

    @property
    def name(self):
        return PureWindowsPath(self.project).name or self.project


@dataclass(frozen=True)
class Report:
    items: tuple
    warnings: tuple
    vaults: tuple

    @property
    def priorities(self):
        result = {}
        for item in self.items:
            result.setdefault(item.project,item.rank)
        return result


def migration(entry,state):
    latest = entry.events[0]
    if entry.pending:
        return 0,'Interrupted repair','Inspect the pending journal before changing any files.'
    if entry.status!='Available':
        return 1,entry.status,'Reconnect the recorded location and validate its identity.'
    if state and state.status not in ('Healthy','Unchecked'):
        return 1,state.status,state.detail or 'Repeat the migration health check.'
    if entry.warnings:
        return 1,'Receipt warning','Check recovery receipts before relying on rollback.'
    if latest.integrity!='Files match' or latest.matched!=latest.expected:
        return 1,latest.integrity,'Validate the restored copy and inspect differences before repair.'
    return 3,'Last check matched','Revalidate the current files before switching to this copy.'


def build_items(directory,projects,cancel):
    # A later result supersedes only a completed attempt with the same signature.
    # Pending publications are independent recovery obligations.
    seen = set()
    with history.database(directory) as db:
        for key,token,stamp,signature,state,finished,target,published in db.execute(
                """SELECT copy,id,started,signature,outcome,finished,target,published FROM build_trials
                   ORDER BY started DESC,rowid DESC"""):
            checkpoint(cancel)
            if key not in projects:
                continue
            if not finished or (target and not published):
                rank = 0
                status = 'Check publication' if target else 'Unfinished trial'
                advice = 'Verify the working copy before relying on it.' if target else 'Check for an active job before restarting review.'
            else:
                if (key,signature) in seen:
                    continue
                seen.add((key,signature))
                status = state
                if state=='All checks passed':
                    rank,advice = 3,'Review the trial receipt and verify any retained working copy.'
                elif state=='Build checks passed':
                    rank,advice = 2,'Launch remains unverified. Review the entry before a separate launch check.'
                else:
                    rank,advice = 1,'Inspect the first failed stage and review the original inputs before retrying.'
            project,entry = projects[key]
            yield Item(project,'Build',rank,status,advice,f'{entry.root}\n{stamp}\nAttempt {token}',(entry,token))


def scan(directory,progress=lambda message:None,cancel=None,*,locations=(),verify=False):
    items,errors = [],[]
    roots,archives = defaultdict(set),defaultdict(set)
    vaults = {}
    projects = {}
    checkpoint(cancel)

    def read(name,fn,default=()):
        checkpoint(cancel)
        try:
            return fn()
        except ERRORS:
            errors.append(name+' unavailable. Refresh or inspect the source separately.')
            return default

    if (directory/'migration-history.sqlite3').is_file():
        for case in read('Lifecycle',lambda:lifecycle.cases(directory)):
            checkpoint(cancel)
            if case.snapshot:
                vaults[case.snapshot.parent.parent] = None
            if case.archive and case.digest:
                archives[case.archive,case.digest].add(str(case.source))
                if case.copy:
                    roots[case.copy,case.archive,case.digest].add(str(case.source))
        states = read('Health checks',lambda:health.snapshot(directory),{})
        for entry in read('Migration history',lambda:history.dashboard(directory,progress,cancel)):
            checkpoint(cancel)
            sources = roots[entry.key,entry.archive,entry.digest]
            project = next(iter(sources)) if len(sources)==1 else str(entry.root)
            projects[entry.key] = project,entry
            archives[entry.archive,entry.digest].add(project)
            state = states.get(entry.key)
            info = f'{entry.root}\n{entry.archive}\n{entry.digest}\nLast event   {entry.events[0].stamp}'
            if entry.warnings:
                info += '\n'+'\n'.join(entry.warnings)
            items.append(Item(project,'Migration',*migration(entry,state),info,entry.key))
        items.extend(read('Build history',lambda:tuple(build_items(directory,projects,cancel))))
        for receipt in read('Preventative history',lambda:preventative.timeline(directory,cancel)):
            checkpoint(cancel)
            links = archives[Path(receipt.original),receipt.source_hash].copy()
            if receipt.target:
                links.update(archives[Path(receipt.target),receipt.output_hash])
            project = next(iter(links)) if len(links)==1 else receipt.original
            rank = 0 if not receipt.finished else 1 if receipt.attention else 2 if not receipt.checked else 3
            status = 'Check save' if receipt.target and not receipt.finished else receipt.state
            if receipt.finished and receipt.attention and receipt.state in ('Recovered','Saved','Improved'):
                status = 'Check ZIP access'
            advice = ('Check both ZIP fingerprints before repeating an interrupted save.' if receipt.target else
                      'Inspect the receipt and verify the original before a new trial.')
            if rank==3:
                advice = 'Review the recorded file check. Verify build and launch separately.'
            info = f'{receipt.original}\n{receipt.source_hash}\n{receipt.declaration}\n{receipt.started}\n{receipt.id}'
            if receipt.target:
                info += f'\n{receipt.target}\n{receipt.output_hash}'
            items.append(Item(project,'Preventative',rank,status,advice,info,receipt.id))

    for rule in read('Backup schedules',lambda:schedules.records(directory)):
        checkpoint(cancel)
        vault = Path(rule['destination'])/backups.backup.VAULT
        if read('Scheduled vault',lambda:schedules.identity(backups.backup.directory(vault)),None)!=rule['vault']:
            items.append(Item(rule['source'],'Backup',1,'Vault unavailable',
                              'Reconnect the enrolled vault and confirm its identity.',str(vault),None))
            continue
        vaults[vault] = rule['vault']
        if rule['paused'] or rule['status'] not in ('Snapshot verified','Unchanged · verified'):
            items.append(Item(rule['source'],'Backup',1,'Paused' if rule['paused'] else rule['status'],
                              'Inspect the backup schedule and the latest successful snapshot.',str(vault),None))
    for path in locations:
        path = Path(path)
        vaults.setdefault(path if path.name==backups.backup.VAULT else path/backups.backup.VAULT,None)
    for vault,identity in vaults.items():
        def inspect():
            if identity and schedules.identity(backups.backup.directory(vault))!=identity:
                raise ValueError
            return backups.scan(vault,progress,cancel,verify=verify)
        report = read('Vault '+str(vault),inspect,None)
        if not report:
            continue
        for snap in report.snapshots:
            checkpoint(cancel)
            if snap.issue:
                rank,advice = 0,'Avoid this snapshot. Inspect damage and verify an alternate snapshot before restoring.'
            elif snap.integrity=='Unchecked':
                rank,advice = 2,'Verify file contents before restoring. Only the index and object sizes were checked.'
            else:
                rank,advice = 3,'Use a new folder for a restore trial and validate the restored project.'
            info = str(snap.index)+'\n'+snap.issue
            items.append(Item(snap.source or str(snap.index),'Backup',rank,snap.integrity,advice,info,snap.index))
    checkpoint(cancel)
    items.sort(key=lambda i:(i.rank,i.project.casefold(),i.area))
    return Report(tuple(items),tuple(dict.fromkeys(errors)),tuple(vaults))
