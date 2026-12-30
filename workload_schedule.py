"""In-session scheduling at cooperative worker checkpoints. No persisted commands."""
import math
import threading
import time

from adaptive_performance import Sensors
from scan_schedule import idle_enough


class IdleGate:
    """Admit work after idle input and two quiet samples. Never block the GUI."""
    def __init__(self,clock=time.monotonic):
        self.clock = clock
        self.override = threading.Event()
        self.status = ''
        self.next_check = 0
        self.running = False

    def check(self,interrupted,wait,heartbeat=None):
        if self.override.is_set() or self.clock()<self.next_check: return
        sensors = None
        quiet = 0
        sample_at = 0
        try:
            while not self.override.is_set() and not interrupted():
                now = self.clock()
                try:
                    idle = idle_enough()
                except (OSError,AttributeError):
                    idle = False
                if not idle:
                    self.running = False
                    self.status = 'Waiting for 5 minutes without input'
                    if sensors:
                        sensors.close()
                        sensors = None
                    quiet = 0
                elif self.running:
                    break
                elif sensors is None:
                    sensors = Sensors()
                    sample_at = now+1
                    self.status = 'Checking available resources'
                elif now>=sample_at:
                    try:
                        readings = sensors.read()
                    except (OSError,ValueError,AttributeError,OverflowError):
                        readings = {}
                    busy = [key for key,v in readings.items() if math.isfinite(v) and v>=85]
                    quiet = 0 if busy else quiet+1
                    if quiet>=2:
                        self.running = True
                        break
                    self.status = 'Waiting for '+', '.join(busy) if busy else 'Checking available resources'
                    sample_at = now+2
                if heartbeat: heartbeat(self.status)
                wait(.5)
        finally:
            if sensors: sensors.close()
            self.status = ''
            self.next_check = self.clock()+1 if self.running else 0


class ProxyPacer:
    """Keep the subprocess watchdog informed even before the first clip opens."""
    def __init__(self,pacer,parent,cancel,run_now,emit,cancelled):
        import sorter as fs
        import volumes
        self.pacer = pacer
        self.cancelled = cancelled
        self.gate = IdleGate()
        self.cancel,self.run_now,self.emit = cancel,run_now,emit
        self.identity = lambda:(volumes.key(parent)[0],fs.folder_id(parent))
        self.expected = self.identity()
        self.last = -10

    @property
    def status(self):
        return self.pacer.status

    def heartbeat(self,status):
        self.waited = True
        now = time.monotonic()
        if now-self.last>=2:
            self.emit(waiting=status)
            self.last = now

    def interrupt(self):
        if self.run_now(): self.gate.override.set()
        return self.cancel() or self.gate.override.is_set()

    def step(self):
        self.waited = False
        self.gate.check(self.interrupt,time.sleep,self.heartbeat)
        if self.cancel():
            raise self.cancelled()
        if self.waited: self.validate()
        self.pacer.step()

    def validate(self):
        if self.identity()!=self.expected:
            raise ValueError('Proxy destination changed while waiting.')
