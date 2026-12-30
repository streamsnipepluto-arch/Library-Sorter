"""Local rough-cut speech recognition, timestamped review and subtitle interchange."""
from html import escape
import json
import os
from pathlib import Path
import sys
import textwrap

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

VERSION = '1.2.1'
MODEL = 'Systran/faster-whisper-base'
FILES = ('config.json','model.bin','tokenizer.json','vocabulary.txt')


def ready(folder):
    return all((folder/name).is_file() and (folder/name).stat().st_size for name in FILES)


def download(folder):
    from huggingface_hub import snapshot_download
    snapshot_download(repo_id=MODEL,local_dir=str(folder),token=False,
                      allow_patterns=[*FILES,'preprocessor_config.json','vocabulary.json'])
    if not ready(folder): raise ValueError('Speech model incomplete.')


def stamp(ms,decimal='.'):
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}{decimal}{ms%1000:03}'


def export(path,cues):
    import sorter
    vtt = path.suffix.lower()=='.vtt'
    if not cues or (not vtt and path.suffix.lower()!='.srt'):
        raise ValueError('Select a subtitle format and transcribe the cut first.')
    lines = ['WEBVTT',''] if vtt else []
    decimal = '.' if vtt else ','
    for i,(start,end,text) in enumerate(cues,1):
        if not vtt: lines.append(str(i))
        lines.append(f'{stamp(start,decimal)} --> {stamp(end,decimal)}')
        lines.extend(escape(line,quote=False) for line in textwrap.wrap(' '.join(text.split()),42))
        lines.append('')
    sorter.ensure(path.parent)
    with path.open('x',encoding='utf-8',newline='\n') as out:
        out.write('\n'.join(lines)+'\n')


def windows(chunks):
    """24 s core with 2 s context on each side. Never load the full cut."""
    stride = 192
    buf = bytearray()
    base = core = 0
    for block in chunks:
        buf.extend(block)
        while len(buf)>=(core+26000-base)*stride:
            yield base,core,core+24000,bytes(buf[:(core+26000-base)*stride])
            core += 24000
            del buf[:(core-2000-base)*stride]
            base = core-2000
    end = base+len(buf)//stride
    if end>core: yield base,core,end,bytes(buf)


def mono16(raw):
    import numpy as np
    x = np.frombuffer(raw,dtype='<i2').reshape(-1,2).astype('float32')/32768
    # Keep dialogue audible when a recorder stores opposite-polarity channels.
    y = x.mean(axis=1)
    if y.std()<.25*x.std(): y = x[:,int(x.std(axis=0).argmax())]
    kernel = np.sinc(np.arange(-30,31)*.30)*np.hamming(61)
    return np.convolve(y,kernel/kernel.sum(),'full')[30:30+len(y):3].astype('float32')


def captions(words):
    group = []
    for start,end,word in words:
        if group and (start-group[-1][1]>650 or end-group[0][0]>5500 or
                      sum(len(w) for _,_,w in group)+len(word)>78):
            yield group[0][0],group[-1][1],''.join(w for _,_,w in group).strip()
            group = []
        group.append((start,end,word))
        if word.rstrip().endswith(('.','?','!','。','？','！')):
            yield group[0][0],end,''.join(w for _,_,w in group).strip()
            group = []
    if group: yield group[0][0],group[-1][1],''.join(w for _,_,w in group).strip()


def recognize(model,chunks,duration,language,progress,timing=None):
    if timing is not None:
        from dialogue_cleanup import measure
        timing['quiet'] = []
        chunks = measure(chunks,timing['quiet'])
    last = 0
    words = []
    end = 0
    for base,lo,end,raw in windows(chunks):
        progress(lo,duration)
        audio = mono16(raw)
        if abs(audio).max()<.0001: continue
        segments,_ = model.transcribe(audio,language=language,beam_size=3,word_timestamps=True,
                                      condition_on_previous_text=False,vad_filter=True,temperature=0.0)
        for segment in segments:
            for word in segment.words or ():
                a = base+round(word.start*1000)
                b = min(duration,base+round(word.end*1000))
                if not lo<=(a+b)/2<end or not word.word.strip(): continue
                a,b = max(last,a),min(duration,b)
                if b<=a: continue
                words.append((a,b,word.word))
                last = b
    if end!=duration: raise ValueError('Incomplete cut audio.')
    if timing is not None: timing['words'] = words
    return list(captions(words))


def run(req,report):
    folder = Path(req['folder'])
    if req.get('voices'):
        import speaker_groups
    if req.get('download'):
        if req.get('voices'): speaker_groups.download(folder)
        else: download(folder)
        return dict(ready=True)
    os.environ['HF_HUB_OFFLINE'] = '1'
    import cut_mix,cut_playback
    rows = req['rows']
    missing = set()
    if req['mix']:
        audio = cut_mix.mix(rows,0,req['mix'],missing.add,lambda:None)
    else:
        audio = cut_playback.soundtrack(rows,0,missing.add)
    if req.get('voices'):
        result = speaker_groups.run(folder,audio,req['times'],report)
        result["missing"] = len(missing)
        return result
    if not ready(folder): raise ValueError('Missing local speech model.')
    from faster_whisper import WhisperModel
    model = WhisperModel(str(folder),device="cpu",compute_type="int8",local_files_only=True)
    timing = {}
    cues = recognize(model,audio,rows[-1]['end'],req['language'],report,timing)
    if not req['mix'] or req['mix']['master']==-61:
        # Camera holes are synthetic zeroes, not measured room tone.
        holes = [(r['start'],r['end']) for r in rows if not r['item']]
        if holes:
            i = 0
            intervals = []
            for a,b in timing['quiet']:
                while i<len(holes) and holes[i][1]<=a: i += 1
                if i==len(holes) or holes[i][0]>=b: intervals.append([a,b])
            timing['quiet'] = intervals
    return dict(cues=cues,missing=len(missing),timing=timing)


if __name__=='__main__':
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN'] = '1'
    def progress(at,total):
        print(json.dumps(dict(at=at,total=total)),flush=True)
    request = json.loads(sys.stdin.buffer.readline())
    try:
        print(json.dumps(run(request,progress)),flush=True)
    except Exception as exc:
        print(json.dumps(dict(error=type(exc).__name__)),flush=True)
