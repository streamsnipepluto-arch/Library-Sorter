"""Read-only rough cut transport and isolated video / PCM decoders."""
from bisect import bisect_right
from contextlib import ExitStack
import json
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import audio_review
import rough_cut


class Sequence:
    def __init__(self,bundle,parts,*,keep_cuts=False):
        self.rows = []
        self.starts = []
        self.origin = parts[0].start
        self.duration = parts[-1].end-self.origin
        sources = {c.path:(g,c) for g in bundle.groups for c in g.clips}
        for p in (parts if keep_cuts else rough_cut.shots(parts)):
            row = dict(start=p.start-self.origin,end=p.end-self.origin,item=None,label=p.reason)
            if p.clip:
                g,c = sources[p.clip.path]
                item = dict(uid=g.uid,rel=str(c.path.relative_to(c.path.anchor)),
                            signature=json.dumps(c.sig),root=str(g.root.relative_to(g.root.anchor)),
                            identity=list(g.identity))
                row.update(item=item,label=g.camera,name=c.path.name,trim=p.start-p.clip.start)
            self.starts.append(row['start'])
            self.rows.append(row)

    def locate(self,ms):
        at = max(0,min(self.duration-1,ms))
        i = bisect_right(self.starts,at)-1
        row = self.rows[i]
        return i,row,row.get('trim',0)+at-row['start']


def open_source(item,stack,*,accelerate=False):
    from footage_worker import Reader
    import sorter
    reader = Reader(item,stack,accelerate=accelerate) if accelerate else Reader(item,stack)
    root = Path(reader.path.anchor)/item['root']
    if not reader.path.is_relative_to(root) or sorter.folder_id(root)!=tuple(item['identity']):
        raise ValueError('Source folder changed')
    return reader


def soundtrack(rows,start,warning):
    """Every millisecond has exactly 48 stereo frames, including holes."""
    stride = audio_review.RATE*4//1000
    for row in rows:
        at = max(start,row['start'])
        if at>=row['end']: continue
        remaining = (row['end']-at)*stride
        if row['item']:
            try:
                with ExitStack() as stack:
                    reader = open_source(row['item'],stack)
                    if reader.audio:
                        begin = row['trim']+at-row['start']
                        for block in audio_review.pcm(reader,begin,begin+row['end']-at,audio_review.RATE,'stereo'):
                            reader.verify()
                            chunk = block[:remaining]
                            remaining -= len(chunk)
                            if chunk: yield chunk
                            if not remaining: break
                    if remaining: warning(row['start'])
            except Exception:
                warning(row['start'])
        while remaining:
            n = min(remaining,100*stride)
            yield bytes(n)
            remaining -= n


def respond(**data):
    print(json.dumps(data,allow_nan=False),flush=True)


def envelope(chunks,duration):
    """Bounded stereo peak overview for 48 kHz signed 16-bit PCM."""
    frames = duration*48
    width = max(1,(frames+1599)//1600)
    peaks = [0]*((frames+width-1)//width)
    cursor = 0
    for chunk in chunks:
        if len(chunk)%4: raise ValueError('Incomplete stereo frame')
        samples = memoryview(chunk).cast('h')
        i = 0
        while i<len(samples):
            bucket,offset = divmod(cursor,width)
            n = min(width-offset,(len(samples)-i)//2)
            block = samples[i:i+2*n]
            peaks[bucket] = max(peaks[bucket],max(block),-min(block))
            cursor += n
            i += 2*n
    if cursor!=frames: raise ValueError('Incomplete audio')
    return peaks,width


def serve():
    current = None
    with ExitStack() as stack:
        for line in sys.stdin.buffer:
            req = json.loads(line)
            if 'rows' in req:
                rows = req['rows']
                if req.get('waveform'):
                    import cut_mix
                    missing = set()
                    chunks = cut_mix.render(rows,0,req.get('mix'),missing.add,lambda:None)
                    peaks,width = envelope(chunks,rows[-1]['end'])
                    respond(peaks=peaks,width=width,missing=len(missing))
                    return
                warn = lambda at:respond(silent=at)
                import cut_mix
                chunks = cut_mix.render(rows,req["start"],req.get("mix"),warn,
                                        lambda:respond(peak=True),req.get("fades",()))
                if req.get('music'):
                    import short_music
                    chunks = short_music.mix(chunks,req['music'],req['start'],lambda:respond(peak=True))
                audio_review.play(chunks,req['start'],rows[-1]['end'],lambda ms:respond(position=ms))
                respond(done=True)
                return
            try:
                if current!=req['item']:
                    stack.close()
                    reader = open_source(req['item'],stack)
                    current = req['item']
                if reader.duration and req['ms']>=round(reader.duration*1000):
                    raise ValueError('Outside source duration')
                frame = reader.render(req['ms']/1000,960)
                respond(jpeg=frame['jpeg'],at=round(frame['at']*1000))
            except Exception:
                current = None
                stack.close()
                respond(unavailable=True)


if __name__=='__main__':
    try: serve()
    except Exception:
        respond(error='Playback unavailable. Check the master file, offset and audio device.')
