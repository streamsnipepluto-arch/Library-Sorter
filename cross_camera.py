"""Match camera groups directly to a chosen reference, using observed clip intervals."""
from dataclasses import dataclass
from datetime import datetime
import re
import unicodedata

import duplicates

NEAR = 120


@dataclass(frozen=True)
class Bundle:
    groups: tuple
    corrections: tuple = ()

    @property
    def title(self): return self.groups[0].title

    @property
    def layout(self): return self.groups[0].layout

    @property
    def window(self): return f'{len(self.groups)} camera groups'


def members(suggestion):
    return suggestion.groups if isinstance(suggestion,Bundle) else (suggestion,)


@dataclass(frozen=True)
class Drift:
    start: float
    end: float
    initial: float
    rate: float
    error: float
    count: int
    utc: bool

    def at(self,t):
        # Hold the nearest supported value beyond the measured interval.
        return self.initial+self.rate*(max(self.start,min(self.end,t))-self.start)

    @property
    def caption(self):
        return f'{self.initial:+.3f} → {self.at(self.end):+.3f} s'


def describe(value):
    return value.caption if isinstance(value,Drift) else f'{value:+} s'


@dataclass(frozen=True)
class Match:
    group: object
    overlap: float
    nearest: float
    clock: str
    common_name: bool
    correction: int | Drift = 0

    @property
    def evidence(self):
        if self.overlap>0:
            return f'{self.overlap:,.1f} s overlap'
        return f'Starts {self.nearest:,.0f} s apart'


def normalized(value):
    return ' '.join(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',value).casefold()))


def event_key(group):
    from incoming_shoots import event
    clip = group.clips[0]
    name = normalized(event(group.root,clip.path.relative_to(group.root)))
    if (name in ('dcim','imports','inbox','camera inbox','videos','video','footage','clips','shoot',
                 'camera','media','downloads','private','unknown','phone','phone imports','photos')
            or name in ('canon','dji','iphone','apple','sony','nikon','gopro','fuji','fujifilm')
            or name==normalized(group.camera) or re.fullmatch(r'camera [a-z0-9]|[0-9 ]+',name)):
        return ''
    return name


def times(group):
    if not group.clips or group.camera=='Unknown camera': return []
    result = []
    for clip in group.clips:
        if not clip.stamp or clip.status not in ('Capture','Local time'): return []
        try: dt = datetime.fromisoformat(clip.stamp)
        except ValueError: return []
        wall = (dt.replace(tzinfo=None)-datetime(1970,1,1)).total_seconds()
        offset = dt.utcoffset()
        result.append((wall,offset.total_seconds() if offset is not None else None,clip.duration))
    return result


def spans(records,utc,correction=0):
    result = []
    for t,off,duration in records:
        start = t-off if utc else t
        start += correction.at(start) if isinstance(correction,Drift) else correction
        result.append((start,start+duration))
    return sorted(result)


def merged(spans):
    out = []
    for a,b in spans:
        if a==b: continue
        if out and a<=out[-1][1]: out[-1] = out[-1][0],max(out[-1][1],b)
        else: out.append((a,b))
    return out


def evidence(left,right):
    i = j = 0
    nearest = float('inf')
    while i<len(left) and j<len(right):
        a,b = left[i][0],right[j][0]
        nearest = min(nearest,abs(a-b))
        if a<b: i += 1
        else: j += 1
    left,right = merged(left),merged(right)
    i = j = 0
    overlap = 0.
    while i<len(left) and j<len(right):
        a,b = left[i]
        c,d = right[j]
        overlap += max(0,min(b,d)-max(a,c))
        if b<d: i += 1
        else: j += 1
    return overlap,nearest


def matches(reference,groups,cancel=None,corrections=None):
    from camera_clock import key
    records = times(reference)
    if not records: return []
    name = event_key(reference)
    result = []
    cached = {}
    longest = max(NEAR,max(d for _,_,d in records))
    zoned = all(off is not None for _,off,_ in records)
    for group in groups:
        duplicates.checkpoint(cancel)
        if normalized(group.camera)==normalized(reference.camera) or not group.clips: continue
        other = event_key(group)
        if name and other and name!=other: continue
        common = bool(name and name==other)
        data = times(group)
        if not data: continue
        utc = zoned and all(off is not None for _,off,_ in data)
        if not common and not utc: continue
        if utc not in cached: cached[utc] = spans(records,utc)
        left = cached[utc]
        seconds = corrections.get(id(group),corrections.get(key(reference,group,utc),0)) if corrections else 0
        right = spans(data,utc,seconds)
        if left[0][0]>right[-1][0]+max(NEAR,max(d for _,_,d in data)): continue
        if right[0][0]>left[-1][0]+longest: continue
        overlap,nearest = evidence(left,right)
        if overlap>0 or (common and nearest<=NEAR):
            result.append(Match(group,overlap,nearest,'UTC' if utc else 'Local · verify',common,seconds))
    return sorted(result,key=lambda m:(not m.common_name,-m.overlap,m.nearest,m.group.camera))


def bundle(reference,chosen):
    groups = (reference,*chosen)
    if not chosen: raise ValueError('Select another camera to combine.')
    if len({normalized(g.camera) for g in groups})!=len(groups):
        raise ValueError('Choose one group per camera model.')
    return Bundle(groups)
