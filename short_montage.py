"""Generate reversible picture-only cuts from the selected source ranges."""
from math import ceil,isfinite

MODES = ('Original picture','Build · 4 → 2 → 1','Every beat','Every 2 beats','Every 4 beats')


def boundaries(duration,bed,longest):
    period = bed['period']
    if not isfinite(period) or not 299<=period<=1001:
        raise ValueError('Choose music with a steady detected beat for a montage.')
    stop = min(duration,bed['length']-bed['offset'])
    phase = (bed['phase']-bed['offset'])%period
    mode = MODES.index(bed['montage'])
    at = 0
    points = [0]
    while at<stop:
        step = (4,2,1)[min(2,at*3//stop)] if mode==1 else (1,2,4)[mode-2]
        target = at+step*period
        first = ceil((at+240-phase)/period)
        last = int((min(at+longest,stop-240)-phase)//period)
        if first>last: break
        beat = min(last,max(first,round((target-phase)/period)))
        cut = round(phase+beat*period)
        if cut<target-period*.6 and stop-at<=longest and target>=stop-period*.4: break
        points.append(cut)
        at = cut
    if len(points)<2:
        raise ValueError('Too little usable footage or music for this pace. Try Every beat or a longer short.')
    if stop-at>longest:
        raise ValueError('Shots are too short to cover the beat grid. Choose longer footage.')
    points.append(stop)
    return points


def assemble(rows,bed):
    """Keep timestamps on the edit clock. The caller retains the original sound rows."""
    if not bed or bed.get('montage',MODES[0])==MODES[0]: return rows
    if bed['montage'] not in MODES: raise ValueError('Unknown montage pace.')
    duration = rows[-1]['end']
    if not 0<duration<=90000: raise ValueError('Use a short up to 90 seconds.')
    lengths = [r['end']-r['start'] for r in rows]
    if any(not r.get('item') or r['trim']<0 or lengths[i]<=0 or
           r['start']!=(rows[i-1]['end'] if i else 0) for i,r in enumerate(rows)):
        raise ValueError('Resolve picture gaps before assembling a montage.')
    cuts = boundaries(duration,bed,max(lengths))
    variant = int(bed.get('variant',0))
    if variant not in range(3): raise ValueError('Unknown montage take.')
    result = []
    used = [0]*len(rows)
    for n,(a,b) in enumerate(zip(cuts,cuts[1:])):
        width = b-a
        def rank(i):
            same = bool(result and result[-1]['item']==rows[i]['item'])
            return (same,used[i]+width>lengths[i],used[i]/lengths[i],(i-variant)%len(rows))
        index = min((i for i,length in enumerate(lengths) if length>=width),key=rank)
        source = rows[index]
        slack = lengths[index]-width
        # Spread successive visits over the shot. Avoid joining adjacent ranges into a non-cut.
        start = (used[index]+variant*317)%(slack+1)
        if len(rows)==1 and variant==0:
            # A single take can use every frame once by playing its slices in reverse order.
            start = cuts[-1]-b
        if result and result[-1]['item']==source['item']:
            previous = result[-1]
            if previous['trim']+previous['end']-previous['start']==source['trim']+start:
                start = 0 if start>slack//2 else slack
        used[index] += width
        result.append(dict(source,start=a,end=b,trim=source['trim']+start,source_index=index))
    # Resume the exact original edit when the selected music ends.
    stop = cuts[-1]
    for i,r in enumerate(rows):
        if r['end']<=stop: continue
        start = max(stop,r['start'])
        tail = dict(r,start=start,trim=r['trim']+start-r['start'],source_index=i)
        if (r['end']*30+999)//1000<=(start*30+999)//1000:
            raise ValueError('Music ends too close to a cut. Adjust Track start by one frame.')
        result.append(tail)
    return result
