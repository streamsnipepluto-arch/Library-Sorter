"""One local, opt-in inventory schedule. No system tasks or file actions."""
from dataclasses import dataclass, asdict, replace
from datetime import datetime, timedelta
import json
import os

import scan_jobs
import transfer_recovery
import volumes
from duplicates import checkpoint

FILE = 'scan-schedule.json'
DAYS = ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday','Every day')
MINIMUMS = (0,1,10,100,1024)


@dataclass(frozen=True)
class Plan:
    enabled: bool = False
    day: int = 6
    minute: int = 120
    compare: bool = False
    minimum: int = 10
    idle: bool = False
    low: bool = True
    due: str = ''
    last: str = ''

    def __post_init__(self):
        if (any(type(x)!=bool for x in (self.enabled,self.compare,self.idle,self.low))
                or type(self.day)!=int or self.day not in range(8)
                or type(self.minute)!=int or self.minute not in range(1440)
                or type(self.minimum)!=int or self.minimum not in MINIMUMS
                or not isinstance(self.last,str) or not isinstance(self.due,str)
                or len(self.last)>160 or bool(self.due)!=self.enabled):
            raise ValueError('Invalid schedule')
        if self.enabled:
            when = datetime.strptime(self.due,'%Y-%m-%d %H:%M')
            if when.hour*60+when.minute!=self.minute or (self.day!=7 and when.weekday()!=self.day):
                raise ValueError('Invalid scheduled date')

    def advance(self,now):
        target = now.replace(hour=self.minute//60,minute=self.minute%60,second=0,microsecond=0)
        if self.day!=7:
            target += timedelta(days=(self.day-now.weekday())%7)
        if target<=now:
            target += timedelta(days=1 if self.day==7 else 7)
        return replace(self,enabled=True,due=target.strftime('%Y-%m-%d %H:%M'))


def load(directory):
    try:
        data = json.loads((directory/FILE).read_text(encoding='utf8'))
        if not isinstance(data,dict) or data.keys()!=asdict(Plan()).keys(): raise ValueError()
        return Plan(**data)
    except FileNotFoundError:
        return Plan()
    except (TypeError,ValueError) as exc:
        raise ValueError('Invalid schedule. Save new settings to replace it.') from exc


def save(directory,plan):
    with transfer_recovery.exclusive(directory):
        scan_jobs.write(directory,asdict(plan),FILE)


def idle_enough():
    if os.name!='nt': return False
    import ctypes as c
    class Input(c.Structure):
        _fields_ = [('size',c.c_uint32),('tick',c.c_uint32)]
    value = Input(c.sizeof(Input),0)
    if not c.windll.user32.GetLastInputInfo(c.byref(value)): return False
    return ((c.windll.kernel32.GetTickCount()-value.tick) & 0xffffffff) >= 300000


def claim(directory,plan,now):
    """Claim the most recent missed interval only. A stopped run never loops."""
    if not plan.enabled or now<datetime.fromisoformat(plan.due): return None
    if plan.idle and not idle_enough(): return None
    try:
        with transfer_recovery.exclusive(directory):
            if load(directory)!=plan or scan_jobs.read(directory) is not None or not volumes.online():
                return None
            started = replace(plan.advance(now),last=f'{now:%Y-%m-%d %H:%M} · Started')
            scan_jobs.write(directory,asdict(started),FILE)
            return started
    except ValueError:  # Another instance holds the folder operation lock.
        return None


def complete(directory,started,outcome,now):
    with transfer_recovery.exclusive(directory):
        if load(directory)==started:
            # An extremely long run may span another scheduled time.
            plan = started.advance(now) if now>=datetime.fromisoformat(started.due) else started
            scan_jobs.write(directory,asdict(replace(plan,last=f'{now:%Y-%m-%d %H:%M} · {outcome}')),FILE)


def execute(directory,fs,progress,cancel,plan):
    skipped = scan_jobs.run(directory,fs,progress,cancel,'index')
    if plan.compare and not skipped:
        checkpoint(cancel)
        progress('Inventory saved · Comparing indexed files…')
        scan_jobs.run(directory,fs,progress,cancel,'compare',('File',plan.minimum<<20,False))
    return skipped
