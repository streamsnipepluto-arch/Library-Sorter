"""Local, declarative shoot layouts. Patterns are literal token substitutions."""
from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3

DB = 'production-templates.sqlite3'


@dataclass(frozen=True)
class Template:
    name: str
    project: str
    media: str
    extras: tuple

    def folder(self,shoot):
        return self.project.replace('{shoot}',shoot)

    def route(self,day,kind):
        return self.media.replace('{day}',day).replace('{type}',kind)


DEFAULT = Template('Standard','{shoot}','01_Media/{day}/{type}',('02_Edit','03_Exports'))
PRESETS = (DEFAULT,
    Template('YouTube','YT - {shoot}','01_Source/{type}/{day}',
             ('02_Edit','03_Graphics/Thumbnails','04_Exports/YouTube')),
    Template('Shorts','Short - {shoot}','01_Clips/{day}/{type}',
             ('02_Vertical Edit','03_Captions','04_Exports/9x16')),
    Template('Photography','Photo - {shoot}','01_Originals/{day}/{type}',
             ('02_Catalog','03_Retouch','04_Delivery/Web','04_Delivery/Print')),
    Template('Convention','Event - {shoot}','01_Event/{day}/{type}',
             ('02_Interviews','03_Edit','04_Delivery/Gallery','04_Delivery/Recap')),
    Template('Product','Product - {shoot}','01_Captures/{type}/{day}',
             ('02_Retouch','03_Turntable','04_Delivery/Store','04_Delivery/Social')),
    Template('VFX','VFX - {shoot}','01_Plates/{day}/{type}',
             ('02_Tracking','03_Scenes/Blender','04_Compositing','05_Renders','06_Delivery')))


def validate(t):
    from shoot import valid_name
    if not isinstance(t,Template) or not isinstance(t.extras,tuple) or len(t.extras)>32:
        raise ValueError('Use up to 32 additional folders.')
    if not all(isinstance(s,str) and 0<len(s)<=180 for s in (t.name,t.project,t.media,*t.extras)):
        raise ValueError('Use 1–180 characters per field or folder.')
    if not valid_name(t.name) or t.project.count('{shoot}')!=1 or not valid_name(t.folder('Sample')):
        raise ValueError('Use a valid template name and one {shoot} in the project folder name.')
    if t.media.count('{day}')!=1 or t.media.count('{type}')!=1:
        raise ValueError('Include {day} and {type} once each in the media path.')
    seen = {}
    for path in (t.folder('Sample'),t.route('Undated','Photos'),*t.extras):
        parts = path.split('/')
        if len(parts)>8 or any(not valid_name(s) or '{' in s or '}' in s for s in parts):
            raise ValueError('Use safe relative folders separated by /, up to eight levels deep.')
    root = t.media.split('/')[0]
    if '{' in root:
        raise ValueError('Start the media path with a fixed folder, such as 01_Media.')
    if len(set(t.extras))!=len(t.extras):
        raise ValueError('Remove repeated folders.')
    for path in t.extras:
        parts = path.split('/')
        if parts[0].casefold()==root.casefold():
            raise ValueError('Keep additional folders outside the media folder.')
        for i in range(1,len(parts)+1):
            prefix = '/'.join(parts[:i])
            if seen.setdefault(prefix.casefold(),prefix)!=prefix:
                raise ValueError('Use consistent capitalization for shared folders.')
    return t


def load(directory):
    items = list(PRESETS)
    if (directory/DB).exists():
        with closing(sqlite3.connect(directory/DB,timeout=2)) as db:
            for name,project,media,extras in db.execute('SELECT name,project,media,extras FROM layouts ORDER BY id'):
                items.append(validate(Template(name,project,media,tuple(json.loads(extras)))))
    return items


def change(directory,original,new):
    """Create, replace or remove a custom layout without touching existing projects."""
    if new is not None:
        validate(new)
        if any(t.name.casefold()==new.name.casefold() for t in PRESETS):
            raise ValueError('Choose a different name for your custom template.')
    if original in PRESETS: raise ValueError('Built-in templates are read-only.')
    with closing(sqlite3.connect(directory/DB,timeout=2)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS layouts(id TEXT PRIMARY KEY,name TEXT,project TEXT,media TEXT,extras TEXT)')
        db.execute('BEGIN IMMEDIATE')
        if original is not None:
            result = db.execute('DELETE FROM layouts WHERE id=? AND name=? AND project=? AND media=? AND extras=?',
                                (original.name.casefold(),original.name,original.project,original.media,json.dumps(original.extras)))
            if not result.rowcount: raise ValueError('Template changed. Reopen the shoot planner.')
        if new is not None:
            try:
                db.execute('INSERT INTO layouts VALUES(?,?,?,?,?)',
                           (new.name.casefold(),new.name,new.project,new.media,json.dumps(new.extras)))
            except sqlite3.IntegrityError:
                raise ValueError('That template name is already in use.') from None
