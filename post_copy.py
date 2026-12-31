"""Offline editorial suggestions from the selected delivery's own words."""
from dataclasses import dataclass
from html import unescape
import json
from pathlib import Path
import re

from content_calendar import signature

TOPICS = (
    (r'\b(?:helmet|helmets)\b','HelmetBuild'),
    (r'\b(?:molds?|moulds?|silicone|molding|moulding)\b','MoldMaking'),
    (r'\b(?:resin|castings?|cast)\b','Casting'),
    (r'\b(?:armou?r|cosplay)\b','Cosplay'),
    (r'\b(?:props?|prop making)\b','PropMaking'),
    (r'\b(?:paint(?:ing|ed)?|airbrush\w*)\b','Painting'),
    (r'\bweathering\b','Weathering'),
    (r'\b(?:3d print\w*|filament|slicer)\b','3DPrinting'),
    (r'\b(?:sculpt\w*|clay)\b','Sculpting'),
    (r'\b(?:blender|cycles|eevee)\b','Blender'),
    (r'\b(?:vfx|compositing|visual effects)\b','VFX'),
    (r'\b(?:photography|photoshoot|portraits?)\b','Photography'),
    (r'\b(?:filmmaking|short film|cinematography)\b','Filmmaking'),
    (r'\b(?:behind the scenes|workshop)\b','BehindTheScenes'),
)
TIMING = re.compile(r'\d{2,}:\d\d:\d\d[.,]\d{3}\s+-->\s+\d{2,}:\d\d:\d\d[.,]\d{3}')


def subtitles(post):
    """Read a single unchanged, small local sidecar. Never concatenate platform copies."""
    for asset in json.loads(post['assets']):
        for name,expected in asset['files'].items():
            if not re.fullmatch(r'[\w-]+\.(?:srt|vtt)',name): continue
            path = Path(post['batch'])/name
            if not expected or expected[0]>512000 or signature(path)!=expected: continue
            try:
                with path.open('rb') as f: raw = f.read(512001).decode('utf-8-sig')
            except (OSError,UnicodeError): continue
            if signature(path)!=expected: continue
            lines = []
            for block in re.split(r'\n\s*\n',raw.replace('\r','')):
                rows = block.splitlines()
                for i,line in enumerate(rows):
                    if TIMING.fullmatch(line.strip()):
                        text = unescape(' '.join(rows[i+1:])).strip()
                        if text and (not lines or lines[-1]!=text): lines.append(text)
                        break
            if lines: return ' '.join(lines),name
    return '',''


@dataclass(frozen=True)
class Copy:
    angle: str
    title: str
    description: str
    tags: str


def compact(text,limit):
    if len(text)<=limit: return text
    return (text[:limit-1].rsplit(' ',1)[0] or text[:limit-1]).rstrip('.,')+'…'


def suggestions(subject,notes,kit=None):
    import brand_kit
    kit = kit or brand_kit.DEFAULT
    subject = ' '.join(subject.split()).strip()
    if not subject: raise ValueError('Enter the subject of this short.')
    text = ' '.join(notes.split())
    material = subject+' '+text
    tags = [tag for pattern,tag in TOPICS if re.search(pattern,material,re.I)]
    hashtags = combine('',kit.tag+' '+' '.join('#'+t for t in tags[:4]))
    lines = [s for s in re.split(r'(?<=[.!?])\s+',text)
             if 8<=len(s)<=220 and not re.match(r'^(?:welcome back|thanks for watching|like and subscribe)\b',s,re.I)]
    def rank(line):
        return (int(bool(re.search(r'\b(?:mistake|secret|trick|why|how|first|final|finished|problem)\b',line,re.I))),
                sum(bool(re.search(pattern,line,re.I)) for pattern,_ in TOPICS),int(len(line)<=75))
    hook = max(lines,key=rank,default='')
    question = next((s for s in lines if s.endswith('?') and len(s)<=85),'')
    prompt = question or 'Which detail caught your eye?'
    extra = next((s for s in lines if s.casefold() not in (hook.casefold(),subject.casefold(),prompt.casefold())), '')
    def body(*items):
        return '\n\n'.join(dict.fromkeys(item for item in (*items,kit.footer) if item))
    title = subject.rstrip('.')
    feature = hook if hook and hook!=question and hook.casefold()!=title.casefold() else title
    return [
        Copy('Highlight',compact(feature,85),body(subject,extra or prompt),hashtags),
        Copy('Studio',compact(kit.prefix+' | '+title,85),body(hook or subject,extra or 'What would you like to see next?'),hashtags),
        Copy('Question',question if question and question!=title else ('What stands out in this short?' if title.endswith('?') else compact(title,55)+' — What stands out?'),body(hook if hook and hook!=question else subject,
             extra or 'Share your take in the comments.'),hashtags)]


def combine(description,tags,original=''):
    body = '\n\n'.join(dict.fromkeys(t.strip() for t in (description,original) if t.strip()))
    seen = {s.casefold() for s in re.findall(r'#\w+',body)}
    unique = []
    for token in tags.split():
        tag = '#'+token.lstrip('#')
        if not re.fullmatch(r'#\w+',tag): raise ValueError('Separate hashtags with spaces. Use letters, numbers or underscores.')
        if tag.casefold() not in seen:
            unique.append(tag)
            seen.add(tag.casefold())
    return '\n\n'.join(s for s in (body,' '.join(unique)) if s)
