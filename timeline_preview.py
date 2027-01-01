"""Visible clip previews. The isolated worker returns only small images and peaks."""
import base64
from contextlib import ExitStack
import io
import json
from pathlib import Path
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))


def tiles(start,stop,width,video,cell=80):
    """Divide a visible source interval into bounded jobs, aligned to pixel edges."""
    duration = stop-start
    if duration<=0 or width<1: return
    if video:
        count = max(1,(width+cell//2)//cell)
        for i in range(0,count,6):
            j = min(i+6,count)
            yield i*width//count,j*width//count,[start+(2*k+1)*duration//(2*count) for k in range(i,j)],False
    else:
        stride = max(1,min(2048,width*15000//duration))
        for left in range(0,width,stride):
            right = min(width,left+stride)
            a,b = start+left*duration//width,start+right*duration//width
            # At extremely low zoom one pixel may span minutes. Sample its center.
            sampled = b-a>15000
            if sampled: a,b = (a+b)//2-7500,(a+b)//2+7500
            yield left,right,[a,b],sampled


def peaks(blocks,samples,count):
    """Absolute stereo peak per column, without holding a whole recording in RAM."""
    result = []
    cursor = peak = 0
    for block in blocks:
        values = memoryview(block).cast('h')
        pos = 0
        while pos<len(values):
            if len(result)>=count: raise ValueError('Unexpected audio length.')
            boundary = ((len(result)+1)*samples+count-1)//count
            take = min(len(values)-pos,2*(boundary-cursor))
            if take:
                section = values[pos:pos+take]
                peak = max(peak,max(section),-min(section))
                cursor += take//2
                pos += take
            if cursor==boundary:
                result.append(peak)
                peak = 0
    if cursor!=samples or len(result)!=count: raise ValueError('Incomplete audio.')
    return result


def recording(item,fraction):
    import cut_playback,short_render
    from PIL import ImageOps
    with ExitStack() as stack:
        reader = cut_playback.open_source(item,stack)
        duration = round(reader.duration*1000)
        if duration<=0: raise ValueError('Missing duration.')
        ms = round((duration-1)*fraction)
        image = None
        if not reader.mic:
            frame = reader.frame_at(ms/1000)
            tile = ImageOps.pad(short_render.oriented(frame).convert('RGB'),(160,90),color='#101010')
            buf = io.BytesIO()
            tile.save(buf,'PNG')
            image = base64.b64encode(buf.getvalue()).decode('ascii')
        reader.verify()
        return duration,image,ms


def render(job):
    if 'recording' in job: return recording(job['recording'],job['fraction'])
    import cut_playback,layer_render,short_render
    c,times = job['clip'],job['times']
    if job['video']:
        from PIL import Image,ImageOps
        strip = Image.new('RGB',(160*len(times),90))
        with ExitStack() as stack:
            reader = cut_playback.open_source(c['item'],stack)
            for i,ms in enumerate(times):
                frame = reader.frame_at((c['trim']+ms)/1000)
                tile = ImageOps.pad(short_render.oriented(frame).convert('RGB'),(160,90),color='#101010')
                reader.verify()
                strip.paste(tile,(160*i,0))
        buf = io.BytesIO()
        strip.save(buf,'PNG')
        return base64.b64encode(buf.getvalue()).decode('ascii')
    a,b = times
    clip = dict(c,start=0)
    blocks = layer_render.lane({'mix':job['mix']},[clip],a,b,lambda:None)
    return peaks(blocks,(b-a)*48,job['width'])


if __name__=='__main__':
    for line in sys.stdin.buffer:
        try:
            reply = render(json.loads(line))
        except Exception:
            reply = None
        print(json.dumps(reply),flush=True)
