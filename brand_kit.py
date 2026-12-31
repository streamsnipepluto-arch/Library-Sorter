"""Immutable local styling presets shared by content tools."""
from contextlib import closing
from dataclasses import asdict,dataclass,replace
import json
from pathlib import Path
import re
import sqlite3
import dynamic_captions as captions

FONTS = ('Arial','Impact','Georgia','Verdana','Consolas')
SHAPES = ('9:16 portrait','1:1 square')
HEADLINES = ('Lower','Middle','Upper')


@dataclass(frozen=True)
class Kit:
    name: str = 'Berserk Studios'
    font: str = 'Arial'
    shape: str = SHAPES[0]
    headline: str = 'Lower'
    uppercase: bool = False
    logo: bool = True
    image: str = ''
    style: str = 'Off'
    position: str = 'Lower'
    tag: str = '#BerserkStudios'
    footer: str = ''
    prefix: str = 'Berserk Studios'


DEFAULT = Kit()
PRESETS = {k.name:k for k in (
    DEFAULT,
    Kit('Workshop build',style='Highlight',headline='Upper',tag='#BerserkStudios #BehindTheScenes'),
    Kit('Product reveal',font='Impact',uppercase=True,style='One word',position='Upper'),
    Kit('Interview',font='Georgia',style='Subtitles',headline='Middle'))}


def recommend(text):
    for pattern,name in [(r'\b(interview|conversation|podcast|q&a)\b','Interview'),
                         (r'\b(reveal|finished|showcase|360|turntable)\b','Product reveal'),
                         (r'\b(build|making|mold|paint|casting|workshop|sculpt)\b','Workshop build')]:
        if re.search(pattern,text,re.I): return name
    return DEFAULT.name


def validate(k):
    if not k.name.strip() or not k.name.isprintable() or len(k.name)>48:
        raise ValueError('Choose a template name of 1–48 characters.')
    if k.font not in FONTS or k.shape not in SHAPES or k.headline not in HEADLINES or (
            k.style not in captions.STYLES or k.position not in captions.POSITIONS):
        raise ValueError('Unsupported template option.')
    if not k.prefix.strip() or len(k.prefix)>48 or len(k.footer)>1000 or len(k.image)>500000:
        raise ValueError('Check the studio name, footer length and logo size.')
    if len(k.tag)>200 or any(not re.fullmatch(r'#\w+',tag) for tag in k.tag.split()):
        raise ValueError('Enter space-separated hashtags starting with #.')
    return k


def connect(directory):
    db = sqlite3.connect(Path(directory)/'brand-kit.sqlite3')
    db.execute('CREATE TABLE IF NOT EXISTS kits(name TEXT PRIMARY KEY, data TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS active(id INTEGER PRIMARY KEY, name TEXT NOT NULL)')
    return db


def library(directory):
    kits = dict(PRESETS)
    if not (Path(directory)/'brand-kit.sqlite3').exists(): return kits,DEFAULT
    with closing(connect(directory)) as db:
        for name,data in db.execute('SELECT name,data FROM kits ORDER BY name'):
            kits[name] = validate(Kit(**json.loads(data)))
        row = db.execute('SELECT name FROM active WHERE id=1').fetchone()
        return kits,kits.get(row[0],DEFAULT) if row else DEFAULT


def active(directory):
    return library(directory)[1]


def activate(directory,k):
    k = validate(replace(k,name=k.name.strip()))
    with closing(connect(directory)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        known = dict(PRESETS)
        for name,data in db.execute('SELECT name,data FROM kits'):
            known[name] = Kit(**json.loads(data))
        if k not in known.values():
            if any(name.casefold()==k.name.casefold() for name in known):
                raise ValueError('Use a new name to keep the previous template.')
            db.execute('INSERT INTO kits VALUES(?,?)',(k.name,json.dumps(asdict(k))))
        db.execute('INSERT OR REPLACE INTO active VALUES(1,?)',(k.name,))
    return k


def remove(directory,name):
    if name in PRESETS: raise ValueError('Built-in templates are permanent.')
    with closing(connect(directory)) as db,db:
        db.execute('DELETE FROM kits WHERE name=?',(name,))
        db.execute('DELETE FROM active WHERE name=?',(name,))
