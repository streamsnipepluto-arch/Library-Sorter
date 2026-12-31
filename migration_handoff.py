"""Offline migration requests and historical completion receipts. No remote path resolution."""
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
from uuid import uuid4

from duplicates import checkpoint
import migration_history as history
import migration_import as importer
import migration_lifecycle as life
import migration_health as health
import project_backup as backup


@dataclass(frozen=True)
class Packet:
    record: Path
    archive: Path
    request: dict


@dataclass(frozen=True)
class Evidence:
    path: Path
    data: dict
    fingerprint: str


def encode(data):
    return json.dumps(data,sort_keys=True,separators=(',',':')).encode()


def fingerprint(data):
    return sha256(encode(data)).hexdigest()


def write(path,data):
    raw = encode(dict(record=data,checksum=fingerprint(data)))
    backup.write_file(path,lambda stream:stream.write(raw))


def read(path,kind):
    path = Path(path)
    backup.directory(path.parent)
    info = backup.checked(path,False)
    if info.st_size>4096 or info.st_nlink!=1:
        raise ValueError('Invalid handoff record size or link.')
    with path.open('rb') as stream:
        raw = stream.read(4097)
    try:
        obj = json.loads(raw)
        data = obj['record']
        if (len(raw)>4096 or not isinstance(data,dict) or raw!=encode(obj)
                or set(obj)!={'record','checksum'} or obj['checksum']!=fingerprint(data)
                or data['kind']!=kind or type(data['schema']) is not int or data['schema']!=1):
            raise ValueError('Unexpected record format or checksum.')
        fields = {'kind','schema','transfer','package','files','omitted'}
        if kind=='completion':
            fields.update(('request','checked','manual_checks'))
            if (not re.fullmatch('[0-9a-f]{64}',data['request']) or data['manual_checks'] is not True
                    or datetime.fromisoformat(data['checked']).tzinfo is None):
                raise ValueError('Invalid destination evidence.')
        if (set(data)!=fields or not re.fullmatch('[0-9a-f]{32}',data['transfer'])
                or not re.fullmatch('[0-9a-f]{64}',data['package'])
                or type(data['files']) is not int or not 1<=data['files']<=backup.LIMIT
                or type(data['omitted']) is not int or not 0<=data['omitted']<=backup.LIMIT):
            raise ValueError('Invalid handoff fields.')
    except (KeyError,TypeError,RecursionError,OverflowError) as exc:
        raise ValueError('Malformed handoff record.') from exc
    return data


def active(directory,case):
    with history.database(directory) as db:
        row = db.execute("""SELECT request,receipt FROM migration_handoff h
                            JOIN migration_lifecycle l ON l.id=h.lifecycle
                            WHERE h.lifecycle=? AND h.revision=? AND l.revision=h.revision""",
                         (case.key,case.revision)).fetchone()
    return (json.loads(row[0]),json.loads(row[1]) if row[1] else None) if row else (None,None)


def source(case,progress,cancel):
    if not case.archive or not case.snapshot or not case.digest or case.closed or case.copy:
        raise ValueError('Choose an open source migration with a verified ZIP and no local destination.')
    files = life.protected(case,progress,cancel)
    _,omitted = life.compare_package(case,files,progress,cancel)
    return len(files)-len(omitted),len(omitted)


def output_folder(folder,root):
    folder = Path(folder)
    identity = backup.directory(folder)
    if folder.is_relative_to(root) or any(p.casefold()==backup.VAULT.casefold() for p in folder.parts):
        raise ValueError('Choose private storage outside the project and backup vault.')
    return identity


def export(directory,case,folder,progress=lambda msg:None,cancel=None):
    folder = Path(folder)
    identity = output_folder(folder,case.source)
    count,omitted = source(case,progress,cancel)
    request = dict(schema=1,kind='handoff',transfer=uuid4().hex,package=case.digest,
                   files=count,omitted=omitted)
    target = folder/('Handoff-'+request['transfer'])
    with tempfile.TemporaryDirectory(dir=folder,prefix='.sending-') as tmp:
        stage = Path(tmp)/'transfer'
        stage.mkdir(mode=0o700)
        progress('Copying verified migration ZIP')
        archive = stage/'project.zip'
        digest = backup.write_file(archive,lambda out:backup.stream(case.archive,cancel,out))
        if digest!=case.digest or backup.stream(archive,cancel)!=digest:
            raise ValueError('Package changed during transfer.')
        write(stage/'handoff.json',request)
        if read(stage/'handoff.json','handoff')!=request or identity!=backup.directory(folder):
            raise ValueError('Transfer location or record changed.')
        with history.database(directory) as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM migration_lifecycle WHERE id=? AND revision=? AND closed IS NULL',
                              (case.key,case.revision)).fetchone():
                raise ValueError('Source case changed. Reopen the lifecycle.')
            db.execute('INSERT OR REPLACE INTO migration_handoff VALUES(?,?,?,NULL)',
                       (case.key,case.revision,encode(request).decode()))
            checkpoint(cancel)
            importer.publish(stage,target)
    return Packet(target/'handoff.json',target/'project.zip',request)


def receive(record,progress=lambda msg:None,cancel=None):
    path = Path(record)
    request = read(path,'handoff')
    archive = path.parent/'project.zip'
    digest,_,files = importer.process(archive,progress,cancel)
    if digest!=request['package'] or len(files)!=request['files']:
        raise ValueError('This ZIP does not match the handoff.')
    return Packet(path,archive,request)


def verify_copy(directory,packet,root,progress=lambda msg:None,cancel=None):
    root = Path(root)
    if packet.archive.is_relative_to(root) or read(packet.record,'handoff')!=packet.request:
        raise ValueError('Keep the original handoff together outside the restored copy.')
    report = history.validation.validate(packet.archive,root,progress,cancel,fingerprint=packet.request['package'])
    if report.expected!=packet.request['files']:
        raise ValueError('File count differs from the handoff.')
    checkpoint(cancel)
    history.record(directory,report,'Handoff validation',track=True)
    return report


def complete(directory,packet,report,folder,progress=lambda msg:None,cancel=None,*,approved=False):
    if approved is not True or report.archive!=packet.archive or report.digest!=packet.request['package']:
        raise ValueError('Confirm the correct destination and manual checks first.')
    folder = Path(folder)
    identity = output_folder(folder,report.root)
    if read(packet.record,'handoff')!=packet.request:
        raise ValueError('Handoff changed. Reopen it.')
    with history.database(directory) as db:
        row = db.execute('SELECT id FROM copies WHERE root=? AND archive=? AND digest=? AND identity=?',
                         (str(report.root),str(packet.archive),report.digest,json.dumps(report.identity))).fetchone()
    if not row:
        raise ValueError('Validate and track the destination again.')
    entries = history.dashboard(directory,progress,cancel,only=row[0])
    if not entries or entries[0].pending or entries[0].warnings:
        raise ValueError('Review pending recovery and receipt warnings in Migrations.')
    entry = entries[0]
    current = history.validate(entry,progress,cancel)
    if (replace(current,checked=report.checked)!=report or current.issues or current.interrupted
            or current.matched!=packet.request['files'] or current.declarations.blockers
            or current.declarations.gaps or list(health.evidence(entry,cancel))):
        raise ValueError('Destination changed or has unresolved findings. Review validation and recovery.')
    data = dict(packet.request,kind='completion',request=fingerprint(packet.request),
                checked=current.checked,manual_checks=True)
    target = folder/('Completion-'+uuid4().hex+'.json')
    with tempfile.TemporaryDirectory(dir=folder,prefix='.return-') as tmp:
        part = Path(tmp)/'receipt.json'
        write(part,data)
        if read(part,'completion')!=data or identity!=backup.directory(folder):
            raise ValueError('Completion record verification failed.')
        checkpoint(cancel)
        importer.publish(part,target)
    return Evidence(target,data,fingerprint(data))


def inspect(directory,case,path):
    request,previous = active(directory,case)
    data = read(path,'completion')
    if (not request or previous or case.closed or case.copy or data['request']!=fingerprint(request)
            or any(data[k]!=request[k] for k in ('transfer','package','files','omitted'))):
        raise ValueError('Receipt is stale, already accepted or belongs to another transfer.')
    return Evidence(Path(path),data,fingerprint(data))


def accept(directory,case,evidence,progress=lambda msg:None,cancel=None,*,approved=False):
    if approved is not True or inspect(directory,case,evidence.path)!=evidence:
        raise ValueError('Review the trusted completion receipt and confirm all checks.')
    count,omitted = source(case,progress,cancel)
    data = evidence.data
    if (count,omitted,case.digest)!=(data['files'],data['omitted'],data['package']):
        raise ValueError('Source no longer matches the returned evidence.')
    closed = datetime.now(timezone.utc).isoformat(timespec='seconds')
    with history.database(directory) as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT request FROM migration_handoff WHERE lifecycle=? AND revision=? AND receipt IS NULL',
                         (case.key,case.revision)).fetchone()
        checkpoint(cancel)
        if (not row or fingerprint(json.loads(row[0]))!=data['request'] or
                not db.execute("""UPDATE migration_lifecycle SET closed=?,revision=revision+1
                              WHERE id=? AND revision=? AND closed IS NULL AND copy IS NULL""",
                              (closed,case.key,case.revision)).rowcount):
            raise ValueError('Transfer changed. Reopen the lifecycle.')
        db.execute('UPDATE migration_handoff SET revision=revision+1,receipt=? WHERE lifecycle=?',
                   (encode(data).decode(),case.key))
    return replace(case,revision=case.revision+1,closed=closed)
