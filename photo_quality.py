"""Heuristics for comparing similar thumbnails. No access to originals or ratings stores."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Quality:
    sharpness: int | None
    brightness: int
    highlights: float
    shadows: float
    directional: bool

    @property
    def exposure(self):
        if self.brightness<45: return 'Dark'
        if self.brightness>210: return 'Bright'
        return 'Midrange'

    def summary(self):
        edge = 'Detail uncertain' if self.sharpness is None else f'Sharpness {self.sharpness}/100'
        blur = ' · Possible motion blur' if self.directional else ''
        return (f'{edge} · {self.exposure} {self.brightness}/255{blur}\n'
                f'Near-white {self.highlights:.1%} · Near-black {self.shadows:.1%}')

    @property
    def score(self):
        if self.sharpness is None: return None
        return (self.sharpness - 65*self.highlights - 35*self.shadows
                - (10 if self.directional else 0) - (6 if self.exposure!='Midrange' else 0))


def measure(gray,width,height):
    """Estimate edge definition from changes at one and three pixels along each axis."""
    if min(width,height)<24 or len(gray)!=width*height: return None
    n = len(gray)
    brightness = round(sum(gray)/n)
    highlights = sum(p>=250 for p in gray)/n
    shadows = sum(p<=5 for p in gray)/n
    fine_x = coarse_x = fine_y = coarse_y = 0
    for y in range(1,height-2):
        for i in range(y*width+1,(y+1)*width-2):
            fine_x += (gray[i]-gray[i+1])**2
            coarse_x += (gray[i-1]-gray[i+2])**2
            fine_y += (gray[i]-gray[i+width])**2
            coarse_y += (gray[i-width]-gray[i+2*width])**2

    # A smooth ramp has a ratio near 1/9, a clean step near 1/3.
    # Weak axes provide too little evidence for a directional comparison.
    def definition(fine,coarse):
        if coarse<36*n: return None
        return round(max(0,min(100,(fine/coarse-1/9)*450)))
    # Noise and repeating one-pixel patterns can swamp the edge measurement.
    if fine_x+fine_y > .78*(coarse_x+coarse_y):
        return Quality(None,brightness,highlights,shadows,False)
    axes = [v for v in (definition(fine_x,coarse_x),definition(fine_y,coarse_y)) if v is not None]
    directional = len(axes)==2 and min(axes)<25 and max(axes)-min(axes)>=35
    return Quality(round(sum(axes)/len(axes)) if axes else None,brightness,highlights,shadows,directional)


def recommend(items):
    """Return a viewing suggestion, never a new flag or a change of reference."""
    eligible = [(i,item.get('quality')) for i,item in enumerate(items) if item.get('flag')!='Reject']
    if len(eligible)<2:
        return None,'Need two non-rejected photos to compare.'
    if any(q is None or q.score is None for _,q in eligible):
        return None,'Insufficient detail for a reliable comparison.'
    ranked = sorted(eligible,key=lambda pair:pair[1].score,reverse=True)
    (index,best),(_,runner) = ranked[:2]
    if best.sharpness<20 or best.highlights+best.shadows>.6:
        return None,'Check the originals for softness or clipping.'
    if best.score-runner.score<6:
        return None,'Too close to call from the previews.'
    reasons = []
    if best.sharpness>runner.sharpness: reasons.append('sharper edges')
    if best.highlights<runner.highlights: reasons.append('fewer near-white pixels')
    if best.shadows<runner.shadows: reasons.append('fewer near-black pixels')
    if runner.directional and not best.directional: reasons.append('less directional softness')
    if best.exposure=='Midrange' and runner.exposure!='Midrange': reasons.append('more moderate brightness')
    return index,', '.join(reasons) or 'stronger overall detail and exposure'
