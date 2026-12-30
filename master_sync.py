"""Match independent shot windows. Positive ppm increases master delay over cut time."""
from contextlib import ExitStack
from statistics import median
import audio_review
import audio_sync
import duplicates

LIMIT = 500


def windows(rows):
    # Spread the decode budget over eligible footage, skipping picture gaps.
    counts = [(r,(r['end']-r['start'])//2200) for r in rows if r['item']]
    total = sum(n for _,n in counts)
    picks = {round(i*(total-1)/max(1,min(13,total)-1)) for i in range(min(13,total))}
    first = 0
    for r,n in counts:
        for i in sorted(picks):
            if first<=i<first+n:
                mid = r['start']+round((i-first+.5)*(r['end']-r['start'])/n)
                yield r,mid-1100
        first += n


def fit(points,duration):
    """Estimate delay(t) from (cut ms, observed delay ms, correlation)."""
    if not points: raise ValueError('No clear audio match. Check the WAV and approximate offset.')
    points = sorted(points)
    span = points[-1][0]-points[0][0]
    offset = median(d for t,d,s in points)
    ppm = 0
    if len(points)>=4 and span>=30000 and span>=duration*.5:
        slope = median((b[1]-a[1])/(b[0]-a[0]) for i,a in enumerate(points)
                       for b in points[i+1:] if b[0]-a[0]>=span/4)
        intercept = median(d-t*slope for t,d,s in points)
        good = [(t,d) for t,d,s in points if abs(d-t*slope-intercept)<=2]
        if len(good)>=4 and len(good)>=len(points)*.8 and good[-1][0]-good[0][0]>=max(30000,duration*.5):
            x = sum(t for t,d in good)/len(good)
            y = sum(d for t,d in good)/len(good)
            k = sum((t-x)*(d-y) for t,d in good)/sum((t-x)**2 for t,d in good)
            if abs(k)*span>=3:
                ppm = round(k*1e6,3)
                offset = y-x*ppm/1e6
    if abs(ppm)>LIMIT: raise ValueError('Clock difference exceeds the supported range. Check the recordings.')
    offset = round(offset)
    kept = [(t,s) for t,d,s in points if abs(d-offset-t*ppm/1e6)<=2]
    if len(kept)<len(points)*.8 or (len(points)==1 and (duration>6000 or points[0][2]<.65)):
        raise ValueError('Insufficient consistent matches. Check camera timing or set the offset manually.')
    return dict(offset=offset,ppm=ppm,matches=len(kept),span=kept[-1][0]-kept[0][0],
                score=round(median(s for t,s in kept),3))


def signal(reader,start,end):
    import numpy as np
    if not reader.audio: raise ValueError('No camera audio.')
    layout = reader.audio[0].layout
    if not 1<=len(layout.channels)<=8: raise ValueError('Unsupported channel count.')
    chunks = audio_review.pcm(reader,start,end,audio_sync.RATE,layout.name)
    samples = np.frombuffer(b''.join(chunks),dtype=np.int16).reshape(-1,len(layout.channels))
    reader.verify()
    channel = samples[:,samples.std(axis=0).argmax()].astype(float)
    # Reduce phase cancellation from drift within a short window.
    return np.convolve(channel,[.25,.5,.25],mode='same')


def analyze(rows,settings,progress,cancel):
    from cut_playback import open_source
    batch = list(windows(rows))
    if not batch: raise ValueError('Need a camera shot lasting at least 2.2 seconds.')
    points = []
    with ExitStack() as stack:
        master = open_source(settings['item'],stack)
        for i,(row,t) in enumerate(batch,1):
            if cancel.is_set(): raise duplicates.Cancelled()
            progress(f'Matching camera and WAV · {i} / {len(batch)}')
            predicted = t-settings['offset']-round(t*settings.get('ppm',0)/1e6)
            start = max(0,predicted-20000)
            end = min(round(master.duration*1000),predicted+22200)
            if end-start<2000: continue
            try:
                with ExitStack() as camera:
                    ref = open_source(row['item'],camera)
                    if ref.sig[:2]==master.sig[:2]: continue
                    at = row['trim']+t-row['start']
                    a = signal(ref,at,at+2200)
            except (OSError,ValueError,StopIteration): continue
            b = signal(master,start,end)
            try: match = audio_sync.estimate(a,b,precise=True)
            except ValueError: continue
            points.append((t+1100,t-start-match['offset'],match['score']))
        master.verify()
    return dict(fit(points,rows[-1]['end']),tested=len(batch))


def corrected(reader,start,end,length,delay,ppm):
    """Windowed sinc resampling anchored to absolute cut samples, even on seek."""
    import numpy as np
    from audio_review import pcm
    taps = np.arange(-11,13)
    delta = np.arange(1024)[:,None]/1024-taps
    weights = np.sinc(delta)*np.sinc(delta/12)
    weights /= weights.sum(axis=1)[:,None]
    ratio = 1-ppm/1e6
    for boundary in range(start//1000*1000,end,1000):
        t = max(start,boundary)
        stop = min(boundary+1000,end)
        position = np.arange(t*48,stop*48)*ratio-delay*48
        left = max(0,int((boundary*ratio-delay-2)//1000)*1000)
        right = min(length,int(position[-1]//48)+3)
        if left>=right:
            yield bytes((stop-t)*192)
            continue
        data = b''.join(pcm(reader,left,right,48000,'stereo'))
        reader.verify()
        audio = np.frombuffer(data,dtype=np.int16).reshape(-1,2)
        padded = np.pad(audio,((12,12),(0,0)))
        for pos in np.array_split(position,10):
            base,phase = np.divmod(np.rint((pos-left*48)*1024).astype(np.int64),1024)
            valid = (pos>=0)&(pos<length*48)
            out = np.zeros((len(pos),2),dtype=np.int16)
            frames = padded[base[valid,None]+12+taps]
            values = np.einsum('ij,ijk->ik',weights[phase[valid]],frames)
            out[valid] = np.clip(np.rint(values),-32768,32767)
            yield out.tobytes()
