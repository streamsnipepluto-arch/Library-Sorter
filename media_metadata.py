"""Read a bounded subset of embedded media metadata without decoding media."""
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import json
import re

import creative
import duplicates
import volumes

VERSION=1
TIFF={'tif','tiff','nef','nrw','arw','dng','cr2','pef','srw'}
MOVIE={'mp4','mov','m4v','m4a'}
HEIF={'heif','heic','avif'}
SUPPORTED=TIFF|MOVIE|HEIF|{'jpg','jpeg','jpe','webp','png','cr3','wav','wave'}


@dataclass(frozen=True)
class Capture:
    date: str=''
    source: str=''
    make: str=''
    model: str=''
    status: str='Missing'
    alternative: str=''

    @property
    def camera(self):
        if self.model.casefold().startswith(self.make.casefold()):
            return self.model
        return ' '.join(filter(None,(self.make,self.model)))

    @property
    def label(self):
        return ' · '.join(filter(None,(self.date,self.camera,self.source,self.status,self.alternative)))


def clean(raw):
    return ' '.join(raw.split(b'\0',1)[0].decode('utf8','replace').split())[:128]


def number(b):
    return int.from_bytes(b,'big')


def parse_time(raw):
    match=re.fullmatch(r'(\d{4})[:-](\d\d)[:-](\d\d)[T ](\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:?\d\d)?',raw)
    if not match:
        raise ValueError('Missing or invalid capture time')
    y,m,d,t,fraction,zone=match.groups()
    if zone and zone!='Z':
        if int(zone[-2:])>=60 or int(zone[1:3])>14 or (zone[1:3]=='14' and zone[-2:]!='00'):
            raise ValueError('Invalid offset')
        zone=zone[:3]+':'+zone[-2:]
    digits='.'+fraction[:6].ljust(6,'0') if fraction else ''
    return datetime.fromisoformat(f'{y}-{m}-{d}T{t}'+digits+('+00:00' if zone=='Z' else zone or ''))


class Reader:
    def __init__(self,stream,size):
        self.stream,self.size=stream,size
        self.remaining=2*1024*1024
        self.calls=8192
        self.make=self.model=''
        self.times=[]
        self.invalid=False

    def read(self,pos,count,end=None):
        self.calls-=1
        self.remaining-=count
        if (pos<0 or count<0 or self.remaining<0 or self.calls<0 or
                pos+count>self.size or (end is not None and pos+count>end)):
            raise ValueError('Metadata exceeds bounds')
        self.stream.seek(pos)
        data=self.stream.read(count)
        if len(data)!=count:
            raise ValueError('Truncated media')
        return data

    def timestamp(self,text,source,estimate=False):
        try:
            self.times.append((parse_time(text),source,estimate))
        except ValueError:
            self.invalid=True

    def finish(self):
        if not self.times:
            return Capture(make=self.make,model=self.model,status='Invalid' if self.invalid else 'Missing')
        ordered=sorted(self.times,key=lambda v:(v[2],v[0].tzinfo is None))
        dt,source,estimate=ordered[0]
        status='Estimate' if estimate else 'Local time' if dt.tzinfo is None else 'Capture'
        alternative=''
        for other,_,weak in ordered[1:]:
            if weak!=estimate:
                continue
            if dt.tzinfo and other.tzinfo:
                different=abs((dt-other).total_seconds())>=1
            else:
                different=dt.replace(tzinfo=None,microsecond=0)!=other.replace(tzinfo=None,microsecond=0)
            if different:
                status='Conflict'
                alternative='Also recorded '+other.isoformat(' ')
                break
        if self.invalid and status!='Conflict':
            status='Invalid'
        return Capture(dt.isoformat(' '),source,self.make,self.model,status,alternative)

    def tiff(self,base,end):
        header=self.read(base,8,end)
        if header[:4] not in (b'II*\0',b'MM\0*'):
            raise ValueError('Invalid TIFF')
        def integer(b):
            return int.from_bytes(b,'little' if header[:2]==b'II' else 'big')
        tags={}
        offset=integer(header[4:])
        for level in range(2):
            start=base+offset
            count=integer(self.read(start,2,end))
            if count>4096:
                raise ValueError('Too many TIFF entries')
            entries=self.read(start+2,12*count,end)
            offset=0
            for i in range(0,len(entries),12):
                item=entries[i:i+12]
                key,kind,n=integer(item[:2]),integer(item[2:4]),integer(item[4:8])
                if key==0x8769 and kind==4 and n==1:
                    offset=integer(item[8:])
                if key in (271,272,0x9003,0x9011,0x9291) and kind==2 and 0<n<=512:
                    data=item[8:8+n] if n<=4 else self.read(base+integer(item[8:]),n,end)
                    tags[key]=clean(data)
            if not offset:
                break
        self.make=tags.get(271) or self.make
        self.model=tags.get(272) or self.model
        if 0x9003 in tags:
            frac=tags.get(0x9291)
            self.timestamp(tags[0x9003]+('.'+frac if frac else '')+tags.get(0x9011,''),'EXIF original')

    def jpeg(self):
        if self.read(0,2)!=b'\xff\xd8':
            raise ValueError('Invalid JPEG')
        pos=2
        while pos<self.size:
            if self.read(pos,1)!=b'\xff':
                raise ValueError('Invalid marker')
            pos+=1
            while self.read(pos,1)==b'\xff':
                pos+=1
            tag=self.read(pos,1)[0]
            pos+=1
            if tag in (0xda,0xd9):
                break
            n=number(self.read(pos,2))
            if n<2 or pos+n>self.size:
                raise ValueError('Invalid segment')
            if tag==0xe1 and n>=8 and self.read(pos+2,6)==b'Exif\0\0':
                self.tiff(pos+8,pos+n)
            pos+=n

    def chunks(self,ext):
        png=ext=='png'
        if png:
            if self.read(0,8)!=b'\x89PNG\r\n\x1a\n':
                raise ValueError('Invalid PNG')
            pos=8
        else:
            header=self.read(0,12)
            if header[:4]!=b'RIFF' or header[8:]!=(b'WEBP' if ext=='webp' else b'WAVE'):
                raise ValueError('Invalid RIFF')
            pos=12
        while pos<self.size:
            header=self.read(pos,8)
            key,n=(header[4:],number(header[:4])) if png else (header[:4],int.from_bytes(header[4:],'little'))
            pos+=8
            end=pos+n
            if end>self.size:
                raise ValueError('Invalid chunk')
            if key in (b'eXIf',b'EXIF'):
                base=pos+6 if self.read(pos,6,end)==b'Exif\0\0' else pos
                self.tiff(base,end)
            elif key==b'bext' and ext in ('wav','wave'):
                self.timestamp(clean(self.read(pos+320,10,end))+' '+clean(self.read(pos+330,8,end)),'BWF origination',True)
            pos=end+(4 if png else n%2)

    def boxes(self,pos,end):
        while pos+8<=end:
            header=self.read(pos,8,end)
            size=number(header[:4]) or end-pos
            start=pos+8
            if size==1:
                size=number(self.read(start,8,end))
                start+=8
            if pos+size<start or pos+size>end:
                raise ValueError('Invalid box')
            yield header[4:],start,pos+size
            pos+=size

    def metadata(self,start,end,ext):
        # QuickTime meta can omit the ISO version/flags word.
        pos=start if self.read(start+4,4,end) in (b'hdlr',b'keys',b'ilst') else start+4
        parts=list(self.boxes(pos,end))
        keys={}
        exif_ids=set()
        for tag,a,b in parts:
            if tag==b'keys':
                for i,(_,k,e) in enumerate(self.boxes(a+8,b),1):
                    if e-k<=128:
                        keys[i]=clean(self.read(k,e-k,e)).removeprefix('com.apple.quicktime.')
            elif tag==b'iinf' and ext in HEIF:
                version=self.read(a,1,b)[0]
                for typ,k,e in self.boxes(a+(8 if version else 6),b):
                    if typ!=b'infe' or self.read(k,1,e)[0] not in (2,3):
                        continue
                    width=2 if self.read(k,1,e)[0]==2 else 4
                    if self.read(k+6+width,4,e)==b'Exif':
                        exif_ids.add(number(self.read(k+4,width,e)))
        for tag,a,b in parts:
            if tag==b'iloc' and exif_ids:
                self.locations(a,b,exif_ids)
            if tag==b'ilst':
                for code,k,e in self.boxes(a,b):
                    name=keys.get(number(code))
                    if name in ('creationdate','make','model'):
                        for typ,x,y in self.boxes(k,e):
                            if typ==b'data' and 8<=y-x<=520:
                                value=clean(self.read(x+8,y-x-8,y))
                                if name=='creationdate':
                                    self.timestamp(value,'QuickTime creation date')
                                else:
                                    setattr(self,name,value)

    def locations(self,a,b,ids):
        # HEIF single-extent, self-contained Exif items with file offsets.
        def take(n):
            nonlocal a
            if n>8:
                raise ValueError('Invalid field width')
            value=number(self.read(a,n,b))
            a+=n
            return value
        version=take(4)>>24
        if version>2:
            raise ValueError('Unsupported location version')
        sizes,base=take(1),take(1)
        width=4 if version==2 else 2
        for _ in range(take(width)):
            ident=take(width)
            method=take(2)&15 if version else 0
            ref=take(2)
            offset=take(base>>4)
            count=take(2)
            for _ in range(count):
                if version and base&15:
                    take(base&15)
                start=offset+take(sizes>>4)
                length=take(sizes&15)
                if ident in ids and count==1 and not method and not ref and length>=12:
                    end=start+length
                    self.tiff(start+4+number(self.read(start,4,end)),end)

    def movie(self,ext,start,end,depth=0):
        if depth>5:
            raise ValueError('Deep nesting')
        for tag,a,b in self.boxes(start,end):
            if tag in (b'moov',b'udta'):
                self.movie(ext,a,b,depth+1)
            elif tag==b'meta':
                self.metadata(a,b,ext)
            elif tag==b'uuid' and ext=='cr3' and self.read(a,16,b).hex()=='85c0b687820f11e08111f4ce462b6a48':
                self.movie(ext,a+16,b,depth+1)
            elif tag in (b'CMT1',b'CMT2') and ext=='cr3':
                self.tiff(a,b)
            elif tag==b'mvhd' and ext in MOVIE:
                version=self.read(a,1,b)[0]
                if version in (0,1):
                    seconds=number(self.read(a+4,8 if version else 4,b))
                    if seconds:
                        dt=datetime(1904,1,1)+timedelta(seconds=seconds)
                        self.times.append((dt,'Movie header · zone unknown',True))
            elif tag in (b'\xa9mak',b'\xa9mod',b'\xa9day') and ext in MOVIE and 4<=b-a<=516:
                value=clean(self.read(a+4,b-a-4,b))
                if tag==b'\xa9day':
                    self.timestamp(value,'QuickTime day',True)
                elif tag==b'\xa9mak':
                    self.make=value
                else:
                    self.model=value


def extract(path,size):
    ext=path.suffix[1:].lower()
    if ext not in SUPPORTED:
        return Capture(status='Unsupported')
    try:
        with path.open('rb') as stream:
            reader=Reader(stream,size)
            if ext in TIFF:
                reader.tiff(0,size)
            elif ext in ('jpg','jpeg','jpe'):
                reader.jpeg()
            elif ext in ('png','webp','wav','wave'):
                reader.chunks(ext)
            else:
                reader.movie(ext,0,size)
            return reader.finish()
    except (OverflowError,ValueError):
        return Capture(status='Invalid')
    except OSError:
        return Capture(status='Unavailable')


def enrich(rows,db,fs,progress,cancel=None):
    """Cache by persistent volume, relative path, file signature and reader revision."""
    db.execute('''CREATE TABLE IF NOT EXISTS media_details(
        uid TEXT, rel TEXT, signature TEXT, version INTEGER, details TEXT,
        PRIMARY KEY(uid,rel))''')
    count=0
    pending=[]
    for row in rows:
        duplicates.checkpoint(cancel)
        ext=row.src.suffix.lower()[1:]
        if ext not in SUPPORTED:
            if creative.MEDIA.get(ext,'').startswith(('05_Media/01_', '05_Media/02_', '05_Media/05_')):
                row.media=Capture(status='Unsupported')
            continue
        count+=1
        if count==1 or count%100==0:
            progress(f'Reading media details · {count:,}')
        rel=str(row.src.relative_to(row.src.anchor))
        key=(row.volume,rel,json.dumps(row.sig),VERSION)
        cached=db.execute('SELECT details FROM media_details WHERE uid=? AND rel=? AND signature=? AND version=?',key).fetchone()
        if cached:
            try:
                row.media=Capture(**json.loads(cached[0]))
                continue
            except (TypeError,ValueError):
                pass
        def current():
            return volumes.key(row.src)[0]==row.volume and fs.existing_signature(row.src)==row.sig
        try:
            if not current():
                raise ValueError('Changed before reading')
            row.media=extract(row.src,row.sig[2])
            if not current():
                raise ValueError('Changed during read')
        except (ValueError,OSError):
            row.media=Capture(status='Unavailable')
        if row.media.status!='Unavailable':
            pending.append((*key,json.dumps(asdict(row.media))))
    duplicates.checkpoint(cancel)
    with db:
        db.executemany('INSERT OR REPLACE INTO media_details VALUES(?,?,?,?,?)',pending)
