"""Caption-level speaker suggestions. Optional voice references stay on this PC."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

REPO = 'Wespeaker/wespeaker-voxceleb-resnet34-LM'
FILE = 'voxceleb_resnet34_LM.onnx'
DIGEST = '7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068'


def ready(folder):
    path = Path(folder)/FILE
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==DIGEST


def download(folder):
    from huggingface_hub import hf_hub_download
    hf_hub_download(repo_id=REPO,filename=FILE,local_dir=str(folder),token=False,force_download=True)
    if not ready(folder): raise ValueError('Voice model verification failed.')


def unit(values):
    import numpy as np
    x = np.asarray(values,dtype='float32')
    length = np.linalg.norm(x)
    if x.ndim!=1 or not np.isfinite(length) or length<1e-8:
        raise ValueError('Invalid voice vector.')
    return x/length


def extractor(folder):
    import numpy as np
    import onnxruntime as ort
    if not ready(folder): raise ValueError('Missing or damaged speaker model.')
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(Path(folder)/FILE),options,providers=['CPUExecutionProvider'])
    # 16 kHz, 25 ms frames, 10 ms step, Kaldi-style log Mel filterbank.
    mel = lambda hz:1127*np.log1p(hz/700)
    freq = mel(np.arange(257)*16000/512)
    edges = np.linspace(mel(20),mel(8000),82)
    filters = np.maximum(0,1-abs(freq[:,None]-edges[None,1:-1])/(edges[1]-edges[0]))
    window = np.hamming(400)
    def embed(samples):
        frames = np.lib.stride_tricks.sliding_window_view(samples*32768,400)[::160].copy()
        frames -= frames.mean(axis=1,keepdims=True)
        frames[:,1:] -= .97*frames[:,:-1]
        frames[:,0] *= .03
        power = abs(np.fft.rfft(frames*window,512))**2
        features = np.log(np.maximum(power@filters,1.1921e-7))
        features -= features.mean(axis=0)
        x = features[None].astype('float32')
        result = session.run(None,{session.get_inputs()[0].name:x})
        return unit(result[-1].ravel())
    return embed


def segments(audio,cues):
    """Pull sequential cut PCM, discarding gaps and capping each excerpt at ten seconds."""
    chunks = iter(audio)
    pending = b''
    pos = 0
    def consume(until,keep):
        nonlocal pos,pending
        data = bytearray()
        while pos<until:
            if not pending: pending = next(chunks,None)
            if not pending: raise ValueError('Cut audio ended early.')
            n = min(until-pos,len(pending))
            if keep: data.extend(pending[:n])
            pending = pending[n:]
            pos += n
        return data
    for a,b in cues:
        if not pos<=a*192<b*192: raise ValueError('Invalid caption order.')
        consume(a*192,False)
        yield consume(min(a+10000,b)*192,True)


def extract(audio,cues,embed,progress):
    import numpy as np
    from cut_speech import mono16
    vectors = []
    for i,raw in enumerate(segments(audio,cues)):
        progress(i+1,len(cues))
        if len(raw)<1200*192:
            vectors.append(None)
            continue
        samples = mono16(raw)
        blocks = samples[:len(samples)//320*320].reshape(-1,320)
        if (blocks.std(axis=1)>.002).sum()<40:
            vectors.append(None)
            continue
        vectors.append(embed(samples))
    return vectors


def closest(vector,centers,threshold):
    scores = sorted(((float(vector@c),k) for k,c in centers.items()),reverse=True)
    if not scores or scores[0][0]<threshold: return None
    if len(scores)>1 and scores[0][0]-scores[1][0]<.08: return None
    return scores[0][1]


def group(vectors):
    """Bounded online centroids, then recheck each line against the final groups."""
    sums,centers = {},{}
    for vector in vectors:
        if vector is None: continue
        k = closest(vector,centers,.47)
        if k is None:
            if len(centers)>=128 or any(vector@v>=.37 for v in centers.values()): continue
            k = len(centers)+1
        sums[k] = sums.get(k,0)+vector
        centers[k] = unit(sums[k])
    labels = [None if v is None else closest(v,centers,.54) for v in vectors]
    return labels


def run(folder,audio,cues,progress):
    vectors = extract(audio,cues,extractor(folder),progress)
    labels = group(vectors)
    return dict(groups=labels,vectors=[None if v is None else v.tolist() for v in vectors])


def reference(vectors):
    if len(vectors)<2: raise ValueError('Select at least two clear examples from one speaker.')
    values = [unit(v) for v in vectors]
    center = unit(sum(values))
    if any(v@center<.78 for v in values): raise ValueError('Examples disagree. Review the selected lines.')
    return center


def database(directory):
    db = sqlite3.connect(Path(directory)/'voice-profiles.sqlite3')
    db.execute('PRAGMA secure_delete=ON')
    db.execute('CREATE TABLE IF NOT EXISTS profiles (name TEXT PRIMARY KEY COLLATE NOCASE,model TEXT,vector TEXT)')
    return db


def profiles(directory):
    if not (Path(directory)/'voice-profiles.sqlite3').exists(): return {}
    with closing(database(directory)) as db:
        return {name:json.loads(v) for name,v in db.execute(
            'SELECT name,vector FROM profiles WHERE model=? ORDER BY name',(DIGEST,))}


def enroll(directory,name,vectors):
    name = name.strip()
    if not name.isprintable() or not 1<=len(name)<=80: raise ValueError('Enter a short profile name.')
    center = reference(vectors)
    with closing(database(directory)) as db,db:
        try: db.execute('INSERT INTO profiles VALUES(?,?,?)',(name,DIGEST,json.dumps(center.tolist())))
        except sqlite3.IntegrityError as exc: raise ValueError('That profile already exists.') from exc


def remove(directory,name):
    with closing(database(directory)) as db,db:
        db.execute('DELETE FROM profiles WHERE name=?',(name,))


def suggest(vectors,stored):
    if len(vectors)<2 or not stored: return None
    try: center = reference(vectors)
    except ValueError: return None
    return closest(center,{name:unit(v) for name,v in stored.items()},.65)
