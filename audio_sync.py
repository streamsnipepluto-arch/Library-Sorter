"""Estimate B time minus A time from bounded local PCM previews."""
RATE = 4000
MAX_MS = 120000


def signal(reader,duration):
    import numpy as np
    from audio_review import pcm
    if not reader.audio: raise ValueError('Both sources need audio.')
    stream = reader.audio[0]
    channels = len(stream.layout.channels)
    if not 1<=channels<=8: raise ValueError('Sync supports up to eight channels.')
    blocks = pcm(reader,0,min(MAX_MS,duration),RATE,stream.layout.name)
    samples = np.frombuffer(b''.join(blocks),dtype=np.int16).reshape(-1,channels)
    # Preserve polarity and avoid cancelling microphones wired in opposition.
    return samples[:,samples.astype(float).std(axis=0).argmax()].astype(float)


def estimate(a,b,*,precise=False):
    """FFT cross-correlation with overlap-specific Pearson normalization."""
    import numpy as np
    n,m = len(a),len(b)
    required = max(2*RATE,round(.35*min(n,m)))
    if min(n,m)<required: raise ValueError('Need at least two seconds of shared audio.')
    lags = np.arange(max(required-n,-60*RATE),min(m-required,60*RATE)+1)
    left = np.maximum(0,-lags)
    right = np.minimum(n,m-lags)
    length = right-left
    def stats(samples,start,end):
        def sums(x):
            cumulative = np.empty(len(x)+1)
            cumulative[0] = 0
            np.cumsum(x,out=cumulative[1:])
            return cumulative[end]-cumulative[start]
        total = sums(samples)
        return total,np.maximum(0,sums(samples*samples)-total**2/length)
    sa,ea = stats(a,left,right)
    sb,eb = stats(b,left+lags,right+lags)
    size = 1<<(n+m-2).bit_length()
    cross = np.fft.irfft(np.fft.rfft(a[::-1],size)*np.fft.rfft(b,size),size)[n-1+lags]
    scores = abs(cross-sa*sb/length)/np.sqrt(np.maximum(1,ea*eb))
    scores[np.minimum(ea,eb)<length*32**2] = 0
    best = int(scores.argmax())
    score = float(scores[best])
    if score<.32: raise ValueError('Weak or silent match. Set B manually.')
    scores[abs(lags-lags[best])<=RATE//50] = 0
    if scores.max()>score*.8: raise ValueError('Repeated sound. Set B manually.')
    offset = int(lags[best])*1000/RATE
    return dict(offset=offset if precise else round(offset),score=round(score,3),
                overlap=round(int(length[best])/RATE,2))


def match(a,b,durations):
    if a.sig[:2]==b.sig[:2]: raise ValueError('Choose two different recordings.')
    result = estimate(signal(a,durations[0]),signal(b,durations[1]))
    a.verify()
    b.verify()
    return result
