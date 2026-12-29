"""Streaming, advisory video measurements. No audio, paths or persistent state."""
import base64
from io import BytesIO
from math import isfinite
from pathlib import Path
from time import monotonic

INTERVAL = .25
MAX_SCENES = 120
PREVIEW_BYTES = 2*1024*1024


def distance(a,b):
    return sum(abs(x-y) for x,y in zip(a,b))/len(a)


class Sample:
    def __init__(self,pic,at):
        from PIL import ImageStat
        self.at,self.pic = at,pic
        grid = pic.resize((32,18))
        self.rgb = grid.tobytes()
        self.gray = grid.convert('L').tobytes()
        self.level = sum(self.gray)/len(self.gray)
        # Coarse per-channel color distributions help distinguish reframing from cuts.
        hist = grid.histogram()
        self.bins = [sum(hist[i:i+32]) for i in range(0,768,32)]
        luma = pic.convert('L')
        levels = luma.histogram()
        self.black = sum(levels[:6])/sum(levels)
        self.white = sum(levels[250:])/sum(levels)
        self.contrast = ImageStat.Stat(luma).stddev[0]
        self.detail = distance(self.gray[32:],self.gray[:-32])+distance(self.gray[1:],self.gray[:-1])

    def cut(self,other):
        change = distance(self.rgb,other.rgb)
        shift = sum(abs(x-y) for x,y in zip(self.bins,other.bins))/(2*len(self.rgb))
        return (change>=70 and shift>=.16) or (change>=35 and shift>=.42)

    def motion(self,other):
        delta = self.level-other.level
        return sum(abs(a-b-delta) for a,b in zip(self.gray,other.gray))/len(self.gray)


class Scene:
    def __init__(self,first):
        self.start = first.at
        self.count = self.level = self.black = self.white = self.motion = 0
        self.best_score = float('-inf')
        self.add(first,0)

    def add(self,sample,motion):
        self.count += 1
        self.level += sample.level
        self.black += sample.black
        self.white += sample.white
        self.motion += motion
        score = (min(sample.detail,65) - abs(sample.level-125)*.22
                 - 70*(sample.white+sample.black) - .4*motion + min(3,sample.at-self.start))
        if score>self.best_score:
            self.best,self.best_score = sample,score

    def result(self,end):
        n = self.count
        return dict(start=self.start,end=end,at=self.best.at,samples=n,
                    level=round(self.level/n),white=self.white/n,black=self.black/n,
                    motion=round(self.motion/(n-1),1) if n>1 else None)


def summarize(samples,duration):
    scenes = []
    count = total = used = 0
    previous = scene = poster = None
    current = next(samples,None)
    if current is None: raise ValueError('No readable video frames.')
    def finish(end):
        nonlocal count,used,poster
        count += 1
        if poster is None or scene.count>poster.count: poster = scene
        if count>MAX_SCENES: return
        result = scene.result(end)
        if used<PREVIEW_BYTES:
            buf = BytesIO()
            scene.best.pic.save(buf,'JPEG',quality=82)
            data = base64.b64encode(buf.getvalue()).decode('ascii')
            if used+len(data)<=PREVIEW_BYTES:
                result['jpeg'] = data
                used += len(data)
        scenes.append(result)
    while current is not None:
        following = next(samples,None)
        # Ignore a single outlying sample which returns to the previous picture.
        flash = previous and following and current.cut(previous) and not following.cut(previous)
        if not flash:
            if previous is None or current.cut(previous):
                if scene: finish(current.at)
                scene = Scene(current)
            else:
                scene.add(current,current.motion(previous))
            previous = current
            total += 1
        current = following
    end = max(previous.at,duration)
    finish(end)
    best = poster.best
    return dict(scenes=scenes,count=count,samples=total,duration=end,poster=best.at,
                grid=list(best.pic.resize((8,8)).tobytes()),contrast=best.contrast,
                aspect=best.pic.width/best.pic.height)


def analyze(stream,kind,progress):
    import av
    with av.open(stream,mode='r',format=kind,options={'protocol_whitelist':'pipe'}) as container:
        track = next(t for t in container.streams.video if not (t.disposition & av.stream.Disposition.attached_pic))
        if not 0<track.width*track.height<=40000000: raise ValueError('Invalid frame dimensions.')
        track.thread_count = 2
        duration = float(track.duration*track.time_base) if track.duration else (container.duration or 0)/av.time_base
        if not isfinite(duration) or duration<0: duration = 0
        last = [0.]
        def frames():
            start = None
            target = pulse = 0
            for frame in container.decode(track):
                if frame.pts is None: raise ValueError('Missing frame timestamps.')
                if start is None: start = frame.pts
                at = float((frame.pts-start)*track.time_base)
                if at<last[0]: raise ValueError('Unordered timestamps.')
                last[0] = at
                if monotonic()>=pulse:
                    progress(at,duration)
                    pulse = monotonic()+.6
                if at+1e-6<target: continue
                target = (int((at+1e-6)/INTERVAL)+1)*INTERVAL
                if not 0<frame.width*frame.height<=40000000: raise ValueError('Invalid video frame.')
                scale = min(1,480/max(frame.width,frame.height))
                pic = frame.reformat(width=max(1,int(frame.width*scale)),height=max(1,int(frame.height*scale)),
                                     format='rgb24').to_image()
                if frame.rotation in (-90,90,180,-180): pic = pic.rotate(frame.rotation,expand=True)
                yield Sample(pic,at)
        result = summarize(frames(),duration)
        if duration and duration-last[0]>max(1,duration*.02):
            result['warning'] = 'Decoded stream ends early. Check the original.'
        if last[0]>result['duration']:
            result['duration'] = last[0]
            if len(result['scenes'])==result['count']: result['scenes'][-1]['end'] = last[0]
        return result


def relation(a,b):
    from visual_stacks import clock
    left,right = a['item'],b['item']
    if (left['uid']!=right['uid'] or Path(left['rel']).parent!=Path(right['rel']).parent
            or left.get('event')!=right.get('event')): return ''
    if left.get('camera') and right.get('camera') and left['camera']!=right['camera']: return ''
    x,y = clock(left),clock(right)
    if x and y:
        if x.utcoffset()!=y.utcoffset() or abs((x-y).total_seconds())>600: return ''
        if left.get('camera') and left['camera']==right.get('camera'): return 'Same camera · within 10 min'
    if (min(a['contrast'],b['contrast'])>=16 and .95<=a['aspect']/b['aspect']<=1.05
            and distance(a['grid'],b['grid'])<=18):
        return 'Similar representative frames'
    return ''


def groups(results):
    groups = []
    for result in sorted(results,key=lambda r:(r['item'].get('capture') or '',r['item']['rel'])):
        if 'error' in result: continue
        for group in groups:
            reason = relation(group[0][0],result)
            if reason:
                group.append((result,reason))
                break
        else: groups.append([(result,'')])
    return sorted(groups,key=lambda group:-len(group))
