"""Fixed-clock smoothing at discontinuities in an edited source timeline."""
from array import array
from bisect import bisect_right
from dataclasses import dataclass,replace
from math import cos,pi

import camera_angles
import rough_cut

MODES = ('Auto','Off','4 ms','8 ms','16 ms')
STRIDE = 192


@dataclass(frozen=True)
class Join:
    at: int
    before: int
    after: int
    radius: int
    clip: object = None
    hold: int = 0
    score: float | None = None

    @property
    def key(self):
        return f'{self.before}/{self.after}/{self.clip.track}' if self.clip else None


def joins(edit,state,mode):
    if mode not in MODES: raise ValueError('Invalid transition setting.')
    shots = rough_cut.shots(edit.parts)
    starts = [s.start for s in shots]
    windows = list(camera_angles.windows(state.data,include_all=True))
    times = [w.start for w in windows]
    points = [(a,r+a-l,s) for (l,a,r),(b,_,s) in zip(edit.ranges,edit.ranges[1:])
              if a==b and r+a-l!=s]
    # Each source endpoint is exclusive. Ignore continuous caption boundaries.
    result = []
    for i,(at,before,after) in enumerate(points):
        left = 0 if not i else points[i-1][0]
        right = points[i+1][0] if i+1<len(points) else shots[-1].end
        span = min(at-left,right-at)
        width = (8 if span>=250 else 4) if mode=='Auto' else (0 if mode=='Off' else int(mode.split()[0]))
        join = Join(at,before,after,min(width//2,span//2))
        j = bisect_right(starts,at)-1
        part = shots[j]
        prev = shots[j-1] if j>0 else None
        if (not prev or part.start!=at or not part.clip or not prev.clip or
                part.clip.track!=prev.clip.track or at-left<400):
            result.append(join)
            continue
        source = times[0]+after
        window = windows[bisect_right(times,source)-1]
        review = state.cache.get(window.start)
        options = []
        for k,c in enumerate(window.clips):
            if c.track==part.clip.track: continue
            score = None
            if review:
                score = review.rows[k].get('score')
                if score is None or score<55: continue
            length = min(part.end-at,right-at,c.end-source,window.end-source)
            hold = min(length,1400)
            if 0<part.end-at-hold<400: hold = part.end-at-400
            if hold<600 or 0<part.end-at-hold<400: continue
            if i+1<len(points) and right-at-hold<400: continue
            delta = at-source
            alt = replace(c,start=c.start+delta,end=c.end+delta)
            options.append(replace(join,clip=alt,hold=hold,score=score))
        result.append(max(options,key=lambda x:(x.score or 0,x.hold),default=join))
    return result


def apply(edit,points,keys):
    """Switch picture only. Keep the unmodified edit for the audio reader."""
    choices = {p.at:p for p in points if p.clip and p.key in keys}
    picture = []
    for shot in rough_cut.shots(edit.parts):
        point = choices.get(shot.start)
        if point:
            stop = point.at+point.hold
            picture.append(rough_cut.Part(point.at,stop,point.clip,'Cutaway'))
            if stop<shot.end: picture.append(replace(shot,start=stop))
        else:
            picture.append(shot)
    fades = [(j.at,j.radius) for j in points if j.radius]
    return replace(edit,parts=picture,audio_parts=edit.parts,fades=fades)


def blend(raw):
    """Mirror each retained edge across the splice, then cosine-crossfade in place."""
    samples = array('h',raw)
    frames = len(samples)//2
    for i in range(frames//2):
        weight = .5-.5*cos(pi*(i+.5)/frames)
        for ch in (0,1):
            l,r = 2*i+ch,2*(frames-1-i)+ch
            diff = round((samples[r]-samples[l])*weight)
            samples[l] += diff
            samples[r] -= diff
    return samples.tobytes()


def smooth(chunks,origin,start,fades):
    """Only buffer a decoder block and the active join. Seek with both edges present."""
    cursor = origin*STRIDE
    skip = (start-origin)*STRIDE
    buf = bytearray()
    iterator = iter(chunks)
    def emit(block):
        nonlocal skip
        n = min(skip,len(block))
        skip -= n
        if n<len(block): yield block[n:]
    for at,radius in fades:
        if at+radius<=start: continue
        left = (at-radius)*STRIDE
        size = 2*radius*STRIDE
        if radius not in range(1,9) or left<cursor: raise ValueError('Invalid crossfade range.')
        while cursor<left:
            if not buf: buf.extend(next(iterator,b''))
            if not buf: raise ValueError('Incomplete audio before join.')
            n = min(left-cursor,len(buf))
            yield from emit(bytes(buf[:n]))
            del buf[:n]
            cursor += n
        while len(buf)<size:
            chunk = next(iterator,None)
            if chunk is None: raise ValueError('Incomplete audio at join.')
            buf.extend(chunk)
        yield from emit(blend(buf[:size]))
        del buf[:size]
        cursor += size
    yield from emit(bytes(buf))
    for chunk in iterator: yield from emit(chunk)
