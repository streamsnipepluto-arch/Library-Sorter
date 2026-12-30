"""Local stereo dialogue processing. All positions refer to unshifted 48 kHz PCM."""
from itertools import zip_longest

# High-pass corner, noise reduction strength, maximum level boost in dB.
PROFILES = {'Natural':(75,.45,6),'Dialogue':(95,.75,10),'Wind reduction':(150,.85,9)}
HOP = 480
CORE = 50
MARGIN = 45
CEILING = 29203  # -1 dBFS sample peak


def enhance(samples,profile):
    """Linked-channel spectral gain and voice-band level control, 10 ms hops."""
    import numpy as np
    cutoff,strength,boost = PROFILES[profile]
    n = 4*HOP
    window = np.hanning(n+1)[:-1]**.5
    frames = np.lib.stride_tricks.sliding_window_view(samples,n,axis=0)[::HOP]
    spectrum = np.fft.rfft(frames*window,axis=2)
    freq = np.fft.rfftfreq(n,1/48000)
    spectrum *= (freq**3/np.sqrt(freq**6+float(cutoff)**6))
    power = (abs(spectrum)**2).mean(axis=1)
    # Estimate persistent noise separately in each band. Cap attenuation on
    # narrow tonal peaks to avoid removing sustained voiced sounds.
    smooth = (power+np.roll(power,1,axis=1)+np.roll(power,-1,axis=1))/3
    local = np.lib.stride_tricks.sliding_window_view(smooth,21,axis=0)
    floor = np.pad(np.partition(local,4,axis=-1)[:,:,4],((10,10),(0,0)),mode='edge')
    bands = smooth[:,5:161]
    flatness = np.exp(np.log(1+bands).mean(axis=1))/(1+bands.mean(axis=1))
    reduction = np.minimum(1,1.6*floor/(smooth+1))
    reduction *= np.clip(flatness[:,None]*2,.25,1)
    gain = 1-strength*reduction
    gain[1:-1] = (gain[:-2]+2*gain[1:-1]+gain[2:])/4
    spectrum *= gain[:,None,:]

    # RMS estimate in the dialogue band. Avoid raising noise in pauses.
    energy = (power[:,5:161]*gain[:,5:161]**2).sum(axis=1)*4/n**2
    db = 10*np.log10((energy+1)/32768**2)
    weight = np.clip((db+52)/12,0,1)*np.clip((.75-flatness)/.5,0,1)
    kernel = np.hanning(31)
    average = np.convolve(db*weight,kernel,'same')/np.maximum(.001,np.convolve(weight,kernel,'same'))
    adjustment = np.clip(-20-average,-12,boost)
    adjustment *= np.clip(np.convolve(weight,kernel,'same')/5,0,1)
    frames = np.fft.irfft(spectrum,axis=2)*window*.5*10**(adjustment[:,None,None]/20)
    out = np.zeros_like(samples)
    for i,frame in enumerate(frames):
        out[i*HOP:i*HOP+n] += frame.T
    # Keep complete 10 ms sections of digital silence quiet at WAV boundaries.
    quiet = ~np.any(samples.reshape(-1,HOP,2),axis=(1,2))
    out.reshape(-1,HOP,2)[quiet] = 0
    return out


def limit(samples):
    """Linked stereo peak envelope with 10 ms lookahead and 100 ms release."""
    import numpy as np
    peak = abs(samples).reshape(-1,HOP,2).max(axis=(1,2))
    gain = np.minimum(1,CEILING/np.maximum(peak,1))
    for k in range(1,11):
        gain[k:] = np.minimum(gain[k:],1-(1-np.minimum(1,CEILING/np.maximum(peak[:-k],1)))*(1-k/11))
    edge = np.minimum(gain,np.roll(gain,1))
    ramp = np.interp(np.arange(len(samples)),np.arange(len(edge))*HOP,edge)
    return np.rint(samples*ramp[:,None]).clip(-CEILING,CEILING).astype('int16')


def process(a,b,ga,gb,profile,skip):
    """Stream overlapping windows and emit only the central half second."""
    import numpy as np
    cache = np.zeros(((CORE+2*MARGIN)*HOP,4))
    cursor = MARGIN*HOP
    def render(n):
        nonlocal skip
        mix = enhance(cache[:,:2],profile)*ga + cache[:,2:]*gb
        data = limit(mix)[MARGIN*HOP:MARGIN*HOP+n]
        data = data[skip:]
        skip = max(0,skip-n)
        for i in range(0,len(data),5*HOP):
            yield data[i:i+5*HOP].tobytes()
    for x,y in zip_longest(a,b,fillvalue=b''):
        if len(x)!=len(y): raise ValueError('Incomplete mix.')
        size = len(x)//4
        for col,raw in ((0,x),(2,y)):
            cache[cursor:cursor+size,col:col+2] = np.frombuffer(raw,dtype='int16').reshape(-1,2)
        cursor += size
        if cursor==len(cache):
            yield from render(CORE*HOP)
            cache[:2*MARGIN*HOP] = cache[CORE*HOP:].copy()
            cursor -= CORE*HOP
    while cursor>MARGIN*HOP:
        cache[cursor:] = 0
        yield from render(min(CORE*HOP,cursor-MARGIN*HOP))
        cache[:2*MARGIN*HOP] = cache[CORE*HOP:].copy()
        cursor -= CORE*HOP
