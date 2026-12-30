"""Read-only, millisecond placement of incoming clips on the reference clock."""
from collections import Counter,defaultdict
from dataclasses import dataclass
from math import isfinite

import cross_camera as cross


@dataclass(frozen=True)
class Clip:
    start: int
    end: int
    track: int
    path: object
    adjustment: int


@dataclass(frozen=True)
class Interval:
    start: int
    end: int
    cameras: tuple
    uncertain: bool

    @property
    def kind(self):
        if len(self.cameras)>=2: return 'Overlap'
        if self.uncertain: return 'Uncertain'
        return 'Single' if self.cameras else 'Gap'


@dataclass(frozen=True)
class Timeline:
    names: tuple
    basis: str
    clips: tuple
    intervals: tuple

    def duration(self,kind):
        return sum(i.end-i.start for i in self.intervals if i.kind==kind)


def coverage(clips):
    """Sweep half-open ranges. A second clip on the same camera adds no angle."""
    changes = defaultdict(Counter)
    unknown = set()
    for clip in clips:
        if clip.end==clip.start:
            changes[clip.start]
            unknown.add(clip.start)
        else:
            changes[clip.start][clip.track] += 1
            changes[clip.end][clip.track] -= 1
    active = Counter()
    uncertain = False
    times = sorted(changes)
    out = []
    for start,end in zip(times,times[1:]):
        active += changes[start]
        # A marker has no known end. Later gaps cannot be asserted.
        uncertain |= start in unknown
        cameras = tuple(sorted(active))
        if out and out[-1].cameras==cameras and out[-1].uncertain==uncertain:
            start = out.pop().start
        out.append(Interval(start,end,cameras,uncertain))
    return tuple(out)


def align(bundle):
    groups = bundle.groups
    cross.bundle(groups[0],groups[1:])
    offsets = bundle.corrections or (0,)*len(groups)
    if len(offsets)!=len(groups) or offsets[0]:
        raise ValueError('Refresh the camera selection.')
    records = [cross.times(group) for group in groups]
    if not all(records): raise ValueError('Choose dated footage from known cameras.')
    zoned = [all(zone is not None for _,zone,_ in rows) for rows in records]
    utc = all(zoned)
    # Mixed comparisons must preserve the clock basis used for each pair.
    shift = 0
    if not utc and zoned[0] and any(zoned[1:]):
        zones = {zone for _,zone,_ in records[0]}
        if len(zones)!=1:
            raise ValueError('Reference offset changed. Review local and UTC groups separately.')
        shift = zones.pop()
    clips = []
    for i,(group,rows,offset) in enumerate(zip(groups,records,offsets)):
        pair_utc = zoned[0] and zoned[i]
        if isinstance(offset,cross.Drift) and offset.utc!=pair_utc:
            raise ValueError('Clock basis changed. Calibrate again.')
        for clip,(wall,zone,length) in zip(group.clips,rows):
            raw = wall-zone if pair_utc else wall
            adjustment = offset.at(raw) if isinstance(offset,cross.Drift) else offset
            if not isfinite(adjustment) or abs(adjustment)>86400:
                raise ValueError('Invalid camera correction.')
            start = round(1000*(raw+adjustment+(shift if pair_utc else 0)))
            duration = round(length*1000) if isfinite(length) and 0<length<=86400 else 0
            clips.append(Clip(start,start+duration,i,clip.path,round(adjustment*1000)))
    clips.sort(key=lambda c:(c.start,c.track,str(c.path)))
    return Timeline(tuple(g.camera for g in groups),'UTC' if utc else 'Local · verify clocks',
                    tuple(clips),coverage(clips))
