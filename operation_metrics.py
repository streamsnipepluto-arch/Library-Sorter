"""Read-only system samples and measured work, independent of the Qt event loop."""
from collections import deque
from dataclasses import dataclass
import math
import threading
import time

from adaptive_performance import Sensors


class DashboardSensors(Sensors):
    paths = dict(Sensors.paths, Read=r'\PhysicalDisk(_Total)\Disk Read Bytes/sec',
                 Write=r'\PhysicalDisk(_Total)\Disk Write Bytes/sec')


def clean(values):
    return {k:v for k,v in values.items() if math.isfinite(v) and v>=0 and
            (k in ('Read','Write') or v<=100)}


class Monitor:
    """Only the sampler touches Windows handles. The UI reads immutable snapshots."""
    def __init__(self):
        self.stop = threading.Event()
        self.samples = ()

    def run(self):
        sensors = DashboardSensors()
        points = deque(maxlen=60)
        try:
            while not self.stop.is_set():
                try: values = clean(sensors.read())
                except Exception: values = {}
                points.append((time.monotonic(),values))
                self.samples = tuple(points)
                self.stop.wait(1)
        finally:
            sensors.close()


@dataclass(frozen=True)
class Reading:
    name: str
    fraction: float
    eta: float | None
    stamp: float

    def remaining(self,now):
        if self.eta is None or now-self.stamp>8: return None
        return max(1,self.eta-(now-self.stamp))


class WorkMeter:
    """Estimate the current phase only. Discard timing across long gaps and restarts."""
    def __init__(self,clock=time.monotonic):
        self.clock = clock
        self.latest = None

    def sample(self,name,fraction):
        if not math.isfinite(fraction) or not 0<=fraction<=1: return
        now = self.clock()
        last = self.latest
        if (not last or name!=last.name or fraction<last.fraction or
                now-last.stamp>8 or fraction==0):
            self.start,self.base = now,fraction
        elapsed = now-self.start
        eta = None
        if elapsed>=2 and self.base<fraction<1:
            eta = (1-fraction)*elapsed/(fraction-self.base)
        self.latest = Reading(name,fraction,eta,now)
