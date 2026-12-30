"""Transient, shot-local subject paths in normalized display coordinates."""
from bisect import bisect_right
from contextlib import ExitStack
from math import dist

TRACK = '9:16 follow subject'


def motion(previous,gray):
    import cv2
    import numpy as np
    h,w = gray.shape
    delta = cv2.absdiff(previous,gray)
    mask = (delta>25).astype('uint8')
    if mask.mean()>.32: return [],True
    # A wide pan or uniform brightness change is poor evidence of a subject.
    if mask.mean()>.18: return [],False
    blobs = cv2.dilate(mask,np.ones((9,9),'uint8'),iterations=2)
    _,_,stats,centers = cv2.connectedComponentsWithStats(blobs)
    candidates = []
    for (_,_,_,_,area),(x,y) in zip(stats[1:],centers[1:]):
        if .006<area/(w*h)<.42:
            candidates.append((float(x/w),float(y/h),float(area/(w*h))))
    return candidates,False


def detect(gray):
    from portrait import cascade
    import cv2
    h,w = gray.shape
    faces = cascade('frontalface_default').detectMultiScale(
        cv2.equalizeHist(gray),1.1,6,minSize=(28,28))
    return [((x+a*.5)/w,(y+b*.5)/h,float(a*b)/(w*h)) for x,y,a,b in faces]


def follow(samples):
    # Reset on scene changes. Prefer a nearby candidate over a competing face.
    points = []
    last = None
    seen = -1000
    for ms,faces,moving,cut in samples:
        if cut: last = None
        pool = faces or moving
        mode = 'Face' if faces else 'Motion'
        if last and ms-seen<=600:
            pool = [p for p in pool if dist(p[:2],last)<.32]
        if pool:
            anchor = last or (.5,.5)
            winner = max(pool,key=lambda p:p[2]**.5-.7*dist(p[:2],anchor))
            target = winner[:2]
            if len(pool)>1: mode += ' · multiple'
            seen = ms
        elif last and ms-seen<=600:
            target,mode = last,'Hold'
        else:
            target,mode = (.5,.5),'Center'
        if last is None or (pool and seen==ms and len(points)==1 and points[0][3]=='Center'):
            last = target
        else:
            last = tuple(a+max(-.10,min(.10,(b-a)*.68)) if abs(b-a)>.015 else a
                         for a,b in zip(last,target))
        points.append([ms,float(last[0]),float(last[1]),mode,cut])
    # Start on the first moving subject when the first pair reveals it.
    if len(points)>1 and points[0][3]=='Center' and points[1][3].startswith('Motion') and not points[1][4]:
        points[0][1:4] = points[1][1:4]
    return points


def at(points,ms):
    i = max(0,bisect_right(points,ms,key=lambda p:p[0])-1)
    t,x,y,mode,_ = points[i]
    if i+1<len(points) and not points[i+1][4]:
        end,u,v = points[i+1][:3]
        f = max(0,min(1,(ms-t)/(end-t)))
        x,y = x+(u-x)*f,y+(v-y)*f
    return x,y,mode


def box(w,h,point):
    width,height = min(w,h*9/16),min(h,w*16/9)
    x = min(w-width,max(0,w*point[0]-width/2))
    y = min(h-height,max(0,h*point[1]-height/2))
    return x,y,x+width,y+height


def analyze(rows,progress):
    import cut_playback
    import cv2
    import numpy as np
    from short_render import oriented
    cv2.setNumThreads(1)
    duration = rows[-1]['end']
    if not 0<duration<=90000: raise ValueError('Choose up to 90 seconds.')
    paths = []
    for r in rows:
        if not r['item']: raise ValueError('Resolve picture gaps before tracking.')
        with ExitStack() as stack:
            reader = cut_playback.open_source(r['item'],stack)
            if reader.mic or r['trim']+r['end']-r['start']>round(reader.duration*1000):
                raise ValueError('Picture outside recording.')
            previous = None
            samples = []
            for ms in range(r['start'],r['end'],200):
                frame = reader.frame_at((r['trim']+ms-r['start'])/1000)
                image = oriented(frame)
                image.thumbnail((480,480))
                gray = cv2.GaussianBlur(np.asarray(image.convert('L')),(5,5),0)
                moves,cut = (motion(previous,gray) if previous is not None and previous.shape==gray.shape
                             else ([],True))
                samples.append((ms,detect(gray),moves,cut))
                previous = gray
                progress(100*ms//duration)
            reader.verify()
            paths.append(follow(samples))
    return paths
