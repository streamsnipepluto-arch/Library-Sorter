"""Advisory photo stacks from small RGB grids. No file or cleanup operations."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from itertools import product
from pathlib import Path

import duplicates

# Mean channel differences on 8-bit 8x8 previews. These are review heuristics.
CLOSE = 11
BURST = 24


@dataclass(frozen=True)
class Frame:
    item: dict
    pixels: bytes
    aspect: float
    clock: datetime | None


@dataclass(frozen=True)
class Result:
    stacks: list
    scanned: int
    unavailable: int


def clock(item):
    if (item.get('evidence') or '').split(' · ')[0] not in ('Capture','Local time'):
        return None
    try: return datetime.fromisoformat(item['capture'])
    except (TypeError,ValueError): return None


def burst_key(frame):
    item = frame.item
    if frame.clock is None or not item.get('camera'): return None
    return item['uid'],Path(item['rel']).parent,item['camera'],frame.clock.utcoffset()


def bucket(pixels):
    # Each signed sum changes by at most the total absolute channel error.
    # Adjacent buckets therefore cover every candidate within CLOSE.
    block = len(pixels)*CLOSE
    total = sum(pixels)
    left = sum(sum(pixels[y:y+12]) for y in range(0,192,24))
    return total//block,(2*left-total)//block,(2*sum(pixels[:96])-total)//block


def build(items,decode,progress,cancel=None):
    """Input comes in reference priority order. Only stack anchors enter the index."""
    spatial,bursts = defaultdict(list),defaultdict(list)
    leaders,groups = [],[]
    scanned = unavailable = 0
    for item in items:
        duplicates.checkpoint(cancel)
        scanned += 1
        if scanned==1 or scanned%100==0: progress(f'Comparing cached photos · {scanned:,}')
        item = item.copy()
        jpeg = item.pop('jpeg',None)
        sample = decode(jpeg) if jpeg else None
        if not sample:
            unavailable += 1
            continue
        pixels,aspect = sample
        if len(pixels)!=192 or aspect<=0: raise ValueError('Invalid photo sample.')
        frame = Frame(item,pixels,aspect,clock(item))
        key = bucket(pixels)
        nearby = set()
        for cell in product(*(range(n-1,n+2) for n in key)):
            nearby.update(spatial.get(cell,()))
        camera = burst_key(frame)
        if camera:
            # Naive calendar arithmetic avoids host timezone and DST conversions.
            second = (frame.clock.replace(tzinfo=None)-datetime(1,1,1)).total_seconds()
            window = int(second//2)
            for slot in range(window-1,window+2):
                nearby.update(bursts.get((camera,slot),()))
        best = None
        for n,i in enumerate(sorted(nearby)):
            if n%256==0: duplicates.checkpoint(cancel)
            leader = leaders[i]
            if max(aspect,leader.aspect)>min(aspect,leader.aspect)*1.04: continue
            burst = bool(camera and burst_key(leader)==camera and
                         abs((leader.clock-frame.clock).total_seconds())<=2)
            error = sum(abs(a-b) for a,b in zip(leader.pixels,pixels))/192
            if error>(BURST if burst else CLOSE): continue
            candidate = (error,i,burst)
            if best is None or candidate<best: best = candidate
            if not error: break
        if best is None:
            i = len(leaders)
            spatial[key].append(i)
            if camera: bursts[camera,window].append(i)
            leaders.append(frame)
            groups.append([])
        else:
            error,i,burst = best
            groups[i].append((item,error,burst))
    stacks = [(leaders[i].item,group) for i,group in enumerate(groups) if group]
    stacks.sort(key=lambda pair:-len(pair[1]))
    return Result(stacks,scanned,unavailable)
