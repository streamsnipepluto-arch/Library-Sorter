"""Transient, local portrait measurements. Only the decoder loads OpenCV."""
from functools import lru_cache
from pathlib import Path

VERSION = '4.13.0.92'


@lru_cache(maxsize=2)
def cascade(name):
    import cv2
    cv2.setNumThreads(1)
    model = cv2.CascadeClassifier(str(Path(cv2.data.haarcascades)/('haarcascade_'+name+'.xml')))
    if model.empty(): raise ValueError('Missing portrait detector.')
    return model


def focus(tile):
    """Relative high-frequency energy in a normalized eye region."""
    import cv2
    import numpy as np
    if min(tile.shape)<12 or tile.std()<9: return None
    patch = cv2.resize(tile,(32,20),interpolation=cv2.INTER_AREA).astype(np.float32)
    gradients = sum((cv2.Sobel(patch,-1,x,1-x)**2).mean() for x in (0,1))
    if gradients<300: return None
    return min(100,round(1000*float((cv2.Laplacian(patch,-1)**2).mean()/gradients)))


def lid(tile):
    # Narrow, dark horizontal band with brighter skin on both sides.
    import cv2
    import numpy as np
    patch = cv2.resize(tile,(40,24),interpolation=cv2.INTER_AREA).astype(np.float32)
    contrast = np.minimum(patch[:-8],patch[8:])-patch[4:-4]
    return bool(((contrast>22).mean(axis=1)>.55).any())


def analyze(image):
    import cv2
    import numpy as np
    gray = np.asarray(image.convert('L'))
    h,w = gray.shape
    if min(h,w)<90: return dict(note="Image too small for eye detail")
    scale = min(1,800/max(h,w))
    small = cv2.resize(gray,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
    faces = cascade('frontalface_default').detectMultiScale(
        cv2.equalizeHist(small),1.1,6,minSize=(48,48))
    if len(faces)!=1:
        return dict(note='Multiple faces · check manually' if len(faces) else 'No clear frontal face')
    x,y,a,b = (round(int(n)/scale) for n in faces[0])
    face = gray[y:y+b,x:x+a]
    if min(face.shape)<90: return dict(note='Face too small for eye detail')
    eyes = cascade('eye_tree_eyeglasses').detectMultiScale(
        face[:int(.62*b)],1.07,4,minSize=(int(.13*a),int(.13*b)),maxSize=(int(.39*a),int(.39*b)))
    centers = sorted(((i+u/2)/a,(j+v/2)/b) for i,j,u,v in eyes
                     if .24<(j+v/2)/b<.54 and .12<(i+u/2)/a<.88)
    def patch(cx,cy):
        return face[round((cy-.076)*b):round((cy+.076)*b),round((cx-.12)*a):round((cx+.12)*a)]
    info = dict(center=[(x+a*.5)/w,(y+b*.4)/h],width=a/w)
    if len(centers)!=2 or not .2<centers[1][0]-centers[0][0]<.59 or abs(centers[0][1]-centers[1][1])>.09:
        bands = not centers and all(lid(patch(cx,.41)) for cx in (.31,.69))
        return dict(info,note='Possible blink · verify eyes' if bands else 'Eye pair uncertain')
    scores = [focus(face[round((cy-.055)*b):round((cy+.055)*b),
                         round((cx-.09)*a):round((cx+.09)*a)]) for cx,cy in centers]
    if None in scores: return dict(info,note='Insufficient eye detail')
    return dict(info,center=[float((x+centers[0][0]*a)/w),float((y+centers[0][1]*b)/h)],
                eyes=[[float((x+cx*a)/w),float((y+cy*b)/h)] for cx,cy in centers],
                score=min(scores),note=f'Eye detail L / R · {scores[0]} / {scores[1]}')


def rank(items):
    """Abstain unless every eligible shot has comparable eye and frame evidence."""
    if len(items)<2: return None,'Need two non-rejected shots.'
    for item in items:
        info = item['portrait']
        if 'score' not in info: return None,info['note']
        q = item.get('quality')
        if not q or q.score is None or q.highlights+q.shadows>.6:
            return None,'Verify frame detail and exposure.'
    first = items[0]['portrait']
    for item in items[1:]:
        other = item['portrait']
        if (not .75<=other['width']/first['width']<=1.33 or
                max(abs(a-b) for a,b in zip(first['center'],other['center']))>.12):
            return None,'Framing changed.'
    ranked = sorted(items,key=lambda i:i['portrait']['score'],reverse=True)
    best,runner = ranked[:2]
    score = best['portrait']['score']
    if score<15 or score-runner['portrait']['score']<6:
        return None,'Eye detail is weak or too close to call.'
    if best['quality'].sharpness<20 or best['quality'].score+12<max(i['quality'].score for i in items):
        return None,'Eye and overall quality disagree.'
    return ranked,f"Stronger eye detail · {score} vs {runner['portrait']['score']}"
