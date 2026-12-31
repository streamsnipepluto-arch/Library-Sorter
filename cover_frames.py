"""Local cover candidates for the batch encoder's 30 fps portrait MP4s."""
import json
from pathlib import Path
import sys


def measure(picture):
    from PIL import ImageFilter,ImageStat
    small = picture.convert('L').resize((162,288))
    # Keep letterboxing and lower caption graphics from dominating the rank.
    center = small.crop((8,88,154,200))
    stats = ImageStat.Stat(center)
    edges = center.filter(ImageFilter.FIND_EDGES).crop((2,2,144,110))
    sharp = ImageStat.Stat(edges).mean[0]
    light = max(0,1-abs(stats.mean[0]-128)/115)
    contrast = min(1,stats.stddev[0]/58)
    score = light*(.25+.45*min(1,sharp/32)+.30*contrast)
    return score,small.resize((12,20)).tobytes()


def shortlist(samples):
    candidates = []
    for frame,quality,key in sorted(samples,key=lambda item:-item[1]):
        if candidates and quality<.05: continue
        if any(abs(frame-n)<12 or sum(abs(x-y) for x,y in zip(key,prior))<len(key)*7
               for n,_,prior in candidates): continue
        candidates.append((frame,quality,key))
        if len(candidates)==6: break
    return [n for n,_,_ in candidates]


def scan(path,folder,progress,manual=None):
    import av
    with av.open(str(path)) as video:
        stream = video.streams.video[0]
        count = stream.frames
        if (not 0<count<=2700 or stream.average_rate!=30 or
                (stream.width,stream.height)!=(1080,1920)):
            raise ValueError('Choose a Library Sorter vertical batch export up to 90 seconds.')
        if manual is not None and not 0<=manual<count: raise ValueError('Frame outside video.')
        def decode():
            for index,frame in enumerate(video.decode(stream)):
                if index>=count: break
                if frame.width!=1080 or frame.height!=1920: raise ValueError('Video dimensions changed.')
                yield index,frame
        if manual is None:
            samples = []
            step = max(1,(count+59)//60)
            for n,frame in decode():
                if n%step==step//2 or n==count-1:
                    samples.append((n,*measure(frame.to_image())))
                    progress(70*(n+1)//count)
            chosen = shortlist(samples)
            video.seek(0,stream=stream)
        else:
            chosen = [manual]
        written = set()
        for n,frame in decode():
            if n in chosen:
                frame.to_image().save(folder/f'{n}.png')
                written.add(n)
                if len(written)==len(chosen): break
            if n%30==0: progress(70+30*n//count if manual is None else 100*n//count)
        if not chosen or len(written)!=len(chosen): raise ValueError('Could not decode the selected frames.')
        progress(100)
        return dict(frames=chosen,count=count)


if __name__=='__main__':
    try:
        request = json.loads(sys.stdin.buffer.readline())
        result = scan(Path(request['path']),Path(request['folder']),
                      lambda percent:print(json.dumps(dict(percent=percent)),flush=True),request['manual'])
        print(json.dumps(dict(done=True,**result)))
    except Exception as exc:
        print(json.dumps(dict(error=str(exc) or 'Could not read this video.')))
