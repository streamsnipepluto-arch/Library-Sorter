"""Continuous, cut-relative WAV master and bounded stereo mixdown."""
from array import array
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
import wave

import audio_review
import duplicates
import dialogue
import sorter
import volumes

STRIDE = audio_review.RATE*4//1000


def source(path):
    uid,rel = volumes.key(path)
    return dict(uid=uid,rel=rel,signature=json.dumps(sorter.stamp(path)),
                root=str(Path(rel).parent),identity=list(sorter.folder_id(path.parent)))


def validate(settings):
    if settings is None: return None
    if settings.get('profile','Off') not in ('Off',*dialogue.PROFILES):
        raise ValueError('Unknown dialogue profile.')
    item = settings['item']
    rel = Path(item['rel'])
    sig = json.loads(item['signature'])
    if (rel.anchor or '..' in rel.parts or rel.suffix.lower()!='.wav'
            or str(rel.parent)!=item['root'] or not isinstance(item['uid'],str)
            or len(sig)!=4 or len(item['identity'])!=2
            or not all(type(v)==int for v in sig+item['identity'])
            or type(settings.get('ppm',0)) not in (int,float) or not -500<=settings.get('ppm',0)<=500
            or type(settings['offset'])!=int or abs(settings['offset'])>86400000
            or any(type(settings[k])!=int or not -61<=settings[k]<=12 for k in ('master','camera'))
            or max(settings['master'],settings['camera'])==-61):
        raise ValueError('Check the WAV source, offset and audio levels.')
    return settings


def zeros(ms):
    while ms>0:
        n = min(ms,50)
        yield bytes(n*STRIDE)
        ms -= n


def bed(settings,start,end):
    from cut_playback import open_source
    with ExitStack() as stack:
        reader = open_source(settings['item'],stack)
        delay = settings['offset']
        length = round(reader.duration*1000)
        if settings.get('ppm'):
            from master_sync import corrected
            if delay>=end*(1-settings['ppm']/1e6) or delay+length<=0:
                raise ValueError('Master is outside the cut. Adjust the offset.')
            yield from corrected(reader,start,end,length,delay,settings['ppm'])
            reader.verify()
            return
        if delay>=end or delay+length<=0:
            raise ValueError('Master is outside the cut. Adjust the offset.')
        yield from zeros(delay-start)
        begin = max(start-delay,0)
        stop = min(length,end-delay)
        if begin<stop:
            for chunk in audio_review.pcm(reader,begin,stop,audio_review.RATE,'stereo'):
                reader.verify()
                yield chunk
        yield from zeros(end-max(start,delay+length))
        reader.verify()


def edited_bed(settings,start,end):
    # Keep delay and drift anchored to the original recording through every splice.
    ranges = settings.get('dialogue_ranges')
    if ranges is None:
        yield from bed(settings,start,end)
        return
    for left,right,source in ranges:
        a,b = max(left,start),min(right,end)
        if a>=b: continue
        first,last = source+a-left,source+b-left
        if settings['offset']>=last*(1-settings.get('ppm',0)/1e6):
            yield from zeros(b-a)
        else:
            yield from bed(settings,first,last)


def blocks(chunks):
    buf = bytearray()
    size = STRIDE*50
    for chunk in chunks:
        buf.extend(chunk)
        while len(buf)>=size:
            yield bytes(buf[:size])
            del buf[:size]
    if buf: yield bytes(buf)


def mix(rows,start,settings,warning,overload):
    from cut_playback import soundtrack
    validate(settings)
    end = rows[-1]['end']
    master = settings['master']
    camera = settings['camera']
    profile = settings.get('profile','Off')
    origin = max(0,(start//500-1)*500) if profile!='Off' else start
    a = edited_bed(settings,origin,end) if master>-61 else zeros(end-origin)
    b = soundtrack(rows,origin,warning) if camera>-61 else zeros(end-origin)
    ga,gb = (0 if n==-61 else 10**(n/20) for n in (master,camera))
    clipped = False
    count = 0
    if profile!='Off':
        for out in dialogue.process(blocks(a),blocks(b),ga,gb,profile,(start-origin)*48):
            count += len(out)
            yield out
        if count!=(end-start)*STRIDE: raise ValueError('Incomplete enhanced mix.')
        return
    from itertools import zip_longest
    for x,y in zip_longest(blocks(a),blocks(b),fillvalue=b''):
        if len(x)!=len(y): raise ValueError('Incomplete mix.')
        if ga==1 and not gb: out = x
        elif gb==1 and not ga: out = y
        else:
            samples = array('h')
            for left,right in zip(memoryview(x).cast('h'),memoryview(y).cast('h')):
                v = round(left*ga+right*gb)
                if v>32767 or v< -32768:
                    if not clipped: overload()
                    clipped = True
                    v = min(32767,max(-32768,v))
                samples.append(v)
            out = samples.tobytes()
        count += len(out)
        yield out
    if count!=(end-start)*STRIDE: raise ValueError('Incomplete mix.')


def render(rows,start,settings,warning,overload,fades=()):
    from cut_playback import soundtrack
    import cut_transitions
    # A seek in the middle of a fade needs its entire left handle.
    origin = next((at-r for at,r in fades if at-r<=start<at+r),start)
    audio = (mix(rows,origin,settings,warning,overload) if settings
             else soundtrack(rows,origin,warning))
    if fades: yield from cut_transitions.smooth(audio,origin,start,fades)
    else: yield from audio


def export(path,rows,settings,progress,cancel,fades=()):
    sorter.ensure(path.parent)
    if path.exists(): raise FileExistsError('Choose a new WAV filename.')
    size = rows[-1]['end']*STRIDE
    if size>2**32-37: raise ValueError('Mix exceeds the WAV size limit.')
    warnings = set()
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staging = Path(tmp)/'mix.wav'
        with wave.open(str(staging),'wb') as f:
            f.setparams((2,2,48000,0,'NONE','NONE'))
            written = 0
            percent = -1
            for chunk in render(rows,0,settings,warnings.add,lambda:warnings.add('peak'),fades):
                if cancel.is_set(): raise duplicates.Cancelled()
                f.writeframesraw(chunk)
                written += len(chunk)
                if written*100//size!=percent:
                    percent = written*100//size
                    progress(f'Mixing audio · {percent}%')
        if cancel.is_set(): raise duplicates.Cancelled()
        if os.name=='nt': os.rename(staging,path)
        else: os.link(staging,path)
    return warnings
