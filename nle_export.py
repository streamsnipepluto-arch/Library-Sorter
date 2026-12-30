"""Read-only production group to editable stacked XML timelines."""
from dataclasses import dataclass
from fractions import Fraction as F
from pathlib import Path
import xml.etree.ElementTree as ET

import archive_index
import edit_proxies
import sorter as fs

RATES = {'23.976':F(24000,1001),'24':F(24),'25':F(25),'29.97':F(30000,1001),
         '30':F(30),'48':F(48),'50':F(50),'59.94':F(60000,1001),'60':F(60)}


@dataclass
class Clip:
    path: Path
    label: str
    start: int
    length: int
    source_frames: int
    rate: F
    info: dict
    marks: list
    proxy: Path | None = None
    source_in: int = 0
    source_out: int | None = None


def frames(ms,rate):
    return int(F(ms,1000)*rate+F(1,2))


def plan(state,descriptions,rate):
    rows = state['groups'][state['group']]
    origin = min(start for _,start in rows)
    clips = []
    for i,start in rows:
        item = state['items'][i]
        path = archive_index.locate(item,fs)
        info = descriptions[i]
        if not info['streams'] and info.get('skipped_audio'):
            raise ValueError(f'{path.name} has no readable audio mix. Check the original in your editor.')
        if info['streams']>1 or (info['streams'] and not (info['channels'] and info['hz'])):
            raise ValueError(f'{path.name} needs a single readable audio stream or no audio.')
        if 'width' in info and not info['rate']:
            raise ValueError('Unknown camera frame rate for '+path.name)
        native = F(info['rate']) if 'width' in info else rate
        if not 0<native<=1000: raise ValueError('Invalid source rate.')
        duration = state['durations'][i]
        length = max(1,frames(duration,rate))
        source = max(1,frames(duration,native))
        marks = []
        for a,b in state['favorites'][i]:
            first = min(length-1,frames(a,rate))
            marks.append((first,min(length,max(first+1,frames(b,rate)))))
        proxy = edit_proxies.resolve(item,state['proxies'][i]) if 'proxies' in state else None
        clips.append(Clip(path,state['labels'][i],frames(start-origin,rate),length,source,native,info,marks,proxy))
    return clips


def dimensions(info):
    w,h = info.get('width',1920),info.get('height',1080)
    return (h,w) if info.get('rotation',0)%180 else (w,h)


def node(parent,tag,content=None,**attrs):
    child = ET.SubElement(parent,tag,{k:str(v) for k,v in attrs.items()})
    if content is not None: child.text = str(content)
    return child


def seconds(n,rate):
    return str(F(n)/rate)+'s'


def modern(clips,title,rate,width,height,total,serial=False):
    root = ET.Element('fcpxml',version='1.10')
    resources = node(root,'resources')
    node(resources,'format',id='timeline',width=width,height=height,frameDuration=seconds(1,rate))
    project = node(root,'project',name=title)
    seq = node(project,'sequence',format='timeline',duration=seconds(total,rate),
               tcStart='0s',tcFormat='NDF',audioLayout='stereo',audioRate='48k')
    spine = node(seq,'spine')
    if not serial:
        gap = node(spine,'gap',name='Timeline',start='0s',offset='0s',duration=seconds(total,rate))
    cursor = 0
    def space(end):
        if end>cursor:
            node(spine,'gap',name='Gap',offset=seconds(cursor,rate),start='0s',duration=seconds(end-cursor,rate))
    for j,c in enumerate(clips,1):
        info = c.info
        video = 'width' in info
        attrs = {}
        if video:
            node(resources,'format',id=f'f{j}',width=info['width'],height=info['height'],
                 frameDuration=seconds(1,c.rate))
            attrs.update(hasVideo=1,format=f'f{j}',videoSources=1)
        if info['channels']:
            attrs.update(hasAudio=1,audioSources=1,audioChannels=info['channels'],audioRate=info['hz'])
        asset = node(resources,'asset',id=f'r{j}',name=c.path.name,start='0s',
                     duration=seconds(c.source_frames,c.rate),**attrs)
        node(asset,'media-rep',kind='original-media',src=c.path.as_uri())
        if c.proxy:
            node(asset,'media-rep',kind='proxy-media',src=c.proxy.as_uri())
        if serial:
            space(c.start)
            cursor = c.start+c.length
        lane = {} if serial else dict(lane=j if video else -j)
        connected = node(spine if serial else gap,'asset-clip',ref=f'r{j}',name=c.label,
                         offset=seconds(c.start,rate),start=seconds(c.source_in,c.rate),
                         duration=seconds(c.length,rate),**lane)
        for k,(a,b) in enumerate(c.marks,1):
            node(connected,'marker',start=seconds(a,rate),duration=seconds(b-a,rate),value=f'Favorite {k}')
    if serial: space(total)
    return root


def legacy_rate(parent,rate):
    nominal = round(rate)
    ntsc = rate!=nominal
    if not nominal or (ntsc and rate!=F(nominal*1000,1001)):
        raise ValueError(f'Legacy XML cannot describe source rate {float(rate):.5f}. Use constant-rate media or FCPXML.')
    elem = node(parent,'rate')
    node(elem,'timebase',nominal)
    node(elem,'ntsc','TRUE' if ntsc else 'FALSE')


def video_format(parent,rate,w,h):
    sample = node(parent,'samplecharacteristics')
    legacy_rate(sample,rate)
    node(sample,'width',w)
    node(sample,'height',h)
    node(sample,'pixelaspectratio','square')
    node(sample,'fielddominance','none')


def legacy(clips,title,rate,width,height,total,serial=False):
    root = ET.Element('xmeml',version='5')
    seq = node(root,'sequence',id='sequence-1')
    node(seq,'name',title)
    node(seq,'duration',total)
    legacy_rate(seq,rate)
    tc = node(seq,'timecode')
    legacy_rate(tc,rate)
    node(tc,'frame',0)
    node(tc,'displayformat','NDF')
    media = node(seq,'media')
    video = node(media,'video')
    video_format(node(video,'format'),rate,width,height)
    audio = node(media,'audio')
    sample = node(node(audio,'format'),'samplecharacteristics')
    node(sample,'samplerate',48000)
    counts = {'video':0,'audio':0}
    tracks = {}
    for j,c in enumerate(clips,1):
        info = c.info
        components = []
        if 'width' in info: components.append(('video',video,1))
        components.extend(('audio',audio,i+1) for i in range(info['channels']))
        links = []
        for k,(kind,parent,index) in enumerate(components):
            counts[kind] += 1
            ident = f'clip-{j}-{k}'
            number = index if serial else counts[kind]
            key = kind,number
            if key not in tracks: tracks[key] = node(parent,'track')
            track = tracks[key]
            clip = node(track,'clipitem',id=ident)
            links.append((clip,ident,kind,number,len(track)))
            node(clip,'name',c.label)
            node(clip,'duration',c.source_frames)
            legacy_rate(clip,c.rate)
            node(clip,'start',c.start)
            node(clip,'end',c.start+c.length)
            node(clip,'in',c.source_in)
            node(clip,'out',c.source_out if c.source_out is not None else c.source_frames)
            asset = node(clip,'file',id=f'file-{j}')
            if k==0:
                node(asset,'name',c.path.name)
                node(asset,'pathurl',c.path.as_uri())
                legacy_rate(asset,c.rate)
                node(asset,'duration',c.source_frames)
                streams = node(asset,'media')
                if 'width' in info:
                    video_format(node(streams,'video'),c.rate,info['width'],info['height'])
                if info['channels']:
                    sound = node(streams,'audio')
                    node(node(sound,'samplecharacteristics'),'samplerate',info['hz'])
                    node(sound,'channelcount',info['channels'])
            source = node(clip,'sourcetrack')
            node(source,'mediatype',kind)
            node(source,'trackindex',index)
        for clip,*_ in links:
            for _,ident,kind,track,index in links:
                link = node(clip,'link')
                node(link,'linkclipref',ident)
                node(link,'mediatype',kind)
                node(link,'trackindex',track)
                node(link,'clipindex',index)
        for k,(a,b) in enumerate(c.marks,1):
            mark = node(seq,'marker')
            node(mark,'name',f'{c.label} · Favorite {k}')
            node(mark,'in',c.start+a)
            node(mark,'out',c.start+b)
    return root


def render(clips,title,rate,suffix,*,sequence_length=None):
    first = next((c.info for c in clips if 'width' in c.info),{})
    w,h = dimensions(first)
    total = sequence_length if sequence_length is not None else max(c.start+c.length for c in clips)
    build = {'.xml':legacy,'.fcpxml':modern}[suffix]
    root = build(clips,title,rate,w,h,total,sequence_length is not None)
    ET.indent(root)
    data = (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE {root.tag}>\n'.encode()
            + ET.tostring(root,encoding='utf-8') + b'\n')
    ET.fromstring(data)
    return data


def write(path,state,descriptions,title,rate):
    clips = plan(state,descriptions,rate)
    data = render(clips,title,rate,path.suffix.lower())
    fs.ensure(path.parent)
    with path.open('xb') as output:
        output.write(data)
