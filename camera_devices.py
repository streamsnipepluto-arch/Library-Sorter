"""Read-only discovery of mounted DCIM cards. No Qt or transfer execution."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import json
import sqlite3
import threading

import camera_import as camera
import duplicates
import scan_jobs
import shoot_workflow as flow
import sorter as fs
import transfer_recovery
import volumes

FILE = 'camera-devices.json'


@dataclass(frozen=True)
class Device:
    uid: str
    root: Path
    hint: str = ''
    workflow: str = ''
    total: int = 0
    fresh: int | None = None
    size: int = 0
    skipped: int = 0
    error: str = ''

    def check(self):
        path = self.root/'DCIM'
        if (self.error or not self.hint or volumes.online().get(self.uid)!=self.root
                or volumes.key(path)[0]!=self.uid):
            raise ValueError('Card changed or disconnected. Refresh devices.')
        fs.ensure(path)
        return path


def profiles(directory):
    try:
        data = json.loads((directory/FILE).read_text(encoding='utf8'))
    except FileNotFoundError:
        return {}
    if not isinstance(data,dict): raise ValueError('Invalid camera preferences.')
    for values in data.values():
        if (not isinstance(values,list) or len(values)!=3 or not isinstance(values[0],str)
                or not camera.shoot.valid_name(values[0]) or type(values[1])!=int
                or abs(values[1])>86400 or not isinstance(values[2],str)):
            raise ValueError('Invalid camera preferences.')
    return data


def remember(directory,device,source=None,recipe=None):
    device.check()
    with transfer_recovery.exclusive(directory):
        data = profiles(directory)
        if source is None:
            data.pop(device.uid,None)
        else:
            if (source.uid!=device.uid or source.path!=device.root/'DCIM'
                    or not camera.shoot.valid_name(source.label) or type(source.seconds)!=int
                    or abs(source.seconds)>86400 or recipe and recipe not in flow.load(directory)):
                raise ValueError('Check camera name, clock and workflow.')
            data[device.uid] = [source.label,source.seconds,recipe.name if recipe else '']
        scan_jobs.write(directory,data,FILE)


def recorded(directory,uid):
    db = directory/'history.sqlite3'
    if not db.exists(): return set()
    try:
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=1)) as conn:
            return set(conn.execute("""SELECT l.src_rel,l.original FROM locations l
                JOIN entries e ON e.id=l.entry WHERE l.src_vol=? AND e.kind='copy'
                AND e.state='done' AND e.batch LIKE '%-CAMERA-%'""",(uid,)))
    except sqlite3.Error:
        return None


def inspect(directory,uid,root,stop):
    path = root/'DCIM'
    try:
        try:
            fs.ensure(path)
        except FileNotFoundError:
            return Device(uid,root)
        source = camera.Source(path,uid,'Card')
        previous = recorded(directory,uid)
        total = size = fresh = 0
        notes,brands = [],set()
        video = photo = False
        for paths,media in camera.inventory(source,notes,stop):
            for item in media:
                parts = [p.upper() for p in item.relative_to(path).parts]
                for brand in ('Canon','DJI','Apple'):
                    if any(brand.upper() in p for p in parts[:-1]) or parts[-1].startswith(brand.upper()+'_'):
                        brands.add(brand)
                video |= item.suffix.lower() in flow.VIDEO
                photo |= camera.pipelines.TYPES[camera.creative.MEDIA[item.suffix[1:].lower()]]=='Photos'
            for item in paths:
                duplicates.checkpoint(stop)
                try:
                    sig = fs.existing_signature(item)
                except ValueError:
                    notes.append(str(item))
                    continue
                size += sig[2]
                total += 1
                if previous is not None and (str(item.relative_to(root)),json.dumps(sig)) not in previous:
                    fresh += 1
        hint = next(iter(brands)) if len(brands)==1 else 'Card'
        recipe = ('Shorts' if hint=='DJI' else 'Convention video') if video else ('Photography' if photo else '')
        return Device(uid,root,hint,recipe,total,None if previous is None else fresh,size,len(notes))
    except (OSError,ValueError) as exc:
        return Device(uid,root,error=str(exc))


class Monitor:
    def __init__(self,directory):
        self.directory = directory
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.latest = ()
        self.status = 'Looking for local drives…'
        self.thread = threading.Thread(target=self.run,daemon=True)

    def close(self):
        self.stop.set()
        self.wake.set()

    def poll(self,refresh=False):
        mounts = dict(volumes.online())
        old = {(d.uid,d.root):d for d in self.latest}
        current = []
        for uid,root in mounts.items():
            duplicates.checkpoint(self.stop)
            device = old.get((uid,root))
            if refresh or device is None:
                self.status = f'Checking {root}…'
                device = inspect(self.directory,uid,root,self.stop)
            current.append(device)
        if mounts!=dict(volumes.online()):
            self.latest = ()
            self.status = 'Drives changed. Checking again…'
            self.wake.set()
            return
        self.latest = tuple(sorted(current,key=lambda d:(not d.hint,str(d.root))))
        self.status = f'{len(current)} local drives · {sum(bool(d.hint) for d in current)} DCIM cards'

    def run(self):
        while not self.stop.is_set():
            refresh = self.wake.is_set()
            self.wake.clear()
            try:
                self.poll(refresh)
            except duplicates.Cancelled:
                return
            except Exception as exc:
                self.latest = ()
                self.status = f'Device check failed · {exc}'
            self.wake.wait(4)
