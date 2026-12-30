"""Worker-local, cooperative rate control. Optional Windows counters, no service."""
from collections import defaultdict
import ctypes as c
import math
import os
import time

MODES = ('Auto','Editing','Full speed')
FILE = 'performance.json'


def settings(directory):
    import json
    try:
        mode = json.loads((directory/FILE).read_text(encoding='utf8'))
        if mode in MODES: return mode,False
        if isinstance(mode,dict) and mode.get('mode') in MODES:
            return mode['mode'],mode.get('idle') is True
    except (OSError,ValueError):
        pass
    return MODES[0],False


def load(directory):
    return settings(directory)[0]


def idle_enabled(directory):
    return os.name=='nt' and settings(directory)[1]


def save(directory,mode,idle=False):
    import scan_jobs
    if mode not in MODES: raise ValueError('Unknown performance mode.')
    scan_jobs.write(directory,dict(mode=mode,idle=idle),FILE)


class Value(c.Structure):
    _fields_ = [('status',c.c_uint32),('number',c.c_double)]


class Item(c.Structure):
    _fields_ = [('name',c.c_wchar_p),('value',Value)]


class Memory(c.Structure):
    _fields_ = [('length',c.c_uint32),('load',c.c_uint32),('sizes',c.c_uint64*7)]


def gpu_peak(rows):
    # Multiple processes can use the same physical engine.
    engines = defaultdict(float)
    for name,value in rows:
        key = name.partition('luid_')[2] or name
        engines[key] += value
    return min(100,max(engines.values(),default=0))


class Sensors:
    paths = {'CPU':r'\Processor(_Total)\% Processor Time',
             'Disk':r'\PhysicalDisk(*)\% Idle Time',
             'GPU':r'\GPU Engine(*)\Utilization Percentage'}

    def __init__(self):
        self.query = c.c_void_p()
        self.counters = {}
        if os.name!='nt': return
        try:
            self.pdh = p = c.WinDLL('pdh.dll',winmode=0x800)
            if p.PdhOpenQueryW(None,0,c.byref(self.query)): return
            for key,path in self.paths.items():
                handle = c.c_void_p()
                if not p.PdhAddEnglishCounterW(self.query,path,0,c.byref(handle)):
                    self.counters[key] = handle
            p.PdhCollectQueryData(self.query)
        except (AttributeError,OSError):
            self.close()

    def close(self):
        if self.query.value:
            self.pdh.PdhCloseQuery(self.query)
            self.query = c.c_void_p()

    def rows(self,handle):
        size,count = c.c_uint32(),c.c_uint32()
        get = self.pdh.PdhGetFormattedCounterArrayW
        fmt = 0x200  # PDH_FMT_DOUBLE
        get(handle,fmt,c.byref(size),c.byref(count),None)
        if not 0<size.value<=4*1024*1024: return []
        buf = c.create_string_buffer(size.value)
        if get(handle,fmt,c.byref(size),c.byref(count),buf): return []
        items = (Item*count.value).from_buffer(buf)
        return [(i.name or '',i.value.number) for i in items
                if i.value.status in (0,1) and math.isfinite(i.value.number)]

    def read(self):
        values = {}
        if os.name!='nt': return values
        mem = Memory(c.sizeof(Memory))
        if c.windll.kernel32.GlobalMemoryStatusEx(c.byref(mem)):
            values['RAM'] = mem.load
        if not self.query.value or self.pdh.PdhCollectQueryData(self.query): return values
        for key,handle in self.counters.items():
            if key in ('CPU','Read','Write'):
                value = Value()
                if not self.pdh.PdhGetFormattedCounterValue(handle,0x200 if key=='CPU' else 0x8200,None,c.byref(value)):
                    if value.status in (0,1): values[key] = value.number
                continue
            rows = self.rows(handle)
            if not rows: continue
            if key=='Disk': values[key] = 100-min(v for _,v in rows)
            else: values[key] = gpu_peak(rows)
        return values


class Manager:
    """Wait outside the UI at most 150 ms per 100 ms of work."""
    def __init__(self,mode,clock=time.monotonic,wait=time.sleep):
        self.mode = mode
        self.clock,self.wait = clock,wait
        self.next_step = clock()+.1
        self.next_sample = clock()+.5
        self.sensors = None
        self.quiet = 0
        self.delay = 0
        self.status = 'Starting'
        self.last_mode = None

    def close(self):
        if self.sensors:
            self.sensors.close()
            self.sensors = None

    def adjust(self,values):
        levels = {k:v for k,v in values.items() if math.isfinite(v) and 0<=v<=100}
        peak = max(levels.values(),default=0)
        if peak>=85:
            self.delay = .15 if peak>=95 else .06
            self.quiet = 0
        elif levels and peak>=75:
            self.quiet = 0
        else:
            self.quiet += 1
            if self.quiet>=2: self.delay = 0
        detail = '  '.join(f'{k} {v:.0f}%' for k,v in levels.items()) or 'Counters unavailable'
        self.status = ('Easing off' if self.delay else 'Normal')+' · '+detail

    def step(self):
        now = self.clock()
        if now<self.next_step: return
        mode = self.mode
        if mode!=self.last_mode:
            self.close()
            self.last_mode = mode
            self.delay = .15 if mode=='Editing' else 0
            self.quiet = 0
            self.status = 'Easing off · Editing' if self.delay else ('Sampling' if mode=='Auto' else 'Full speed')
            self.next_sample = now+.4
        if mode=='Auto' and now>=self.next_sample:
            try:
                if self.sensors is None: self.sensors = Sensors()
                self.adjust(self.sensors.read())
            except (AttributeError,ValueError,OSError,OverflowError,c.ArgumentError):
                self.adjust({})
            self.next_sample = now+2
        if self.delay: self.wait(self.delay)
        self.next_step = self.clock()+.1
