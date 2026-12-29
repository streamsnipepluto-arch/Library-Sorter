"""Read-only editor handoff plans. No executable paths, scripts or file transfers."""
from collections import defaultdict
from contextlib import closing
import sqlite3
from dataclasses import dataclass
import json
from pathlib import Path

import dependency_map
import media_ratings
from production_templates import Template
import raw_engine
import sorter as fs
import volumes


@dataclass(frozen=True)
class Profile:
    formats: frozenset
    guide: str
    layout: Template


STILLS = frozenset('jpg jpeg jpe png tif tiff heic heif psd psb'.split()) | {e[1:] for e in raw_engine.EXTENSIONS}
PROFILES = {
    'Lightroom Classic': Profile(STILLS,
        'Import into your catalog. Review the source and use Add when available to leave photos in place.',
        Template('Lightroom Classic','LR - {shoot}','01_Originals/{day}/{type}',
                 ('02_Catalog','03_Selects','04_Delivery/Web','04_Delivery/Print'))),
    'Photoshop': Profile(STILLS | {'webp','bmp','exr','gif','avif'},
        'Open the selected images or place assets in a document. Save edits as a new file. Check linked layers.',
        Template('Photoshop','PS - {shoot}','01_Source/{day}/{type}',
                 ('02_Linked Assets','03_Working PSD','04_Proofs','05_Delivery'))),
    'DaVinci Resolve': Profile(frozenset(('mp4 mov m4v avi mkv mxf mts m2ts r3d braw wav wave aif aiff mp3 flac '
                                         'm4a jpg jpeg png tif tiff exr dpx dng').split()),
        'Drag clips into the Media Pool. Verify audio, proxies and image sequences before editing.',
        Template('DaVinci Resolve','Resolve - {shoot}','01_Media/{type}/{day}',
                 ('02_Proxies','03_Project Exports','04_Graphics','05_Renders'))),
    'Blender': Profile(frozenset('blend obj fbx glb gltf stl ply abc usd usda usdc usdz exr png jpg jpeg tif tiff hdr'.split()),
        'Open a trusted scene or import assets by format. Keep automatic script execution disabled. Check external resources.',
        Template('Blender','Blender - {shoot}','01_Plates/{day}/{type}',
                 ('02_Scenes','03_Assets/Textures','03_Assets/Models','04_Cache','05_Renders')))
}


@dataclass(frozen=True)
class Source:
    uid: str
    rel: str
    sig: tuple
    reject: bool = False

    @classmethod
    def catalog(cls,item):
        return cls(item['uid'],item['rel'],tuple(json.loads(item['signature'])),item.get('flag')=='Reject')

    @classmethod
    def file(cls,path):
        return cls(*volumes.key(path),fs.existing_signature(path))


@dataclass(frozen=True)
class Plan:
    profile: str
    paths: tuple
    related: tuple
    notes: tuple


def rejected(directory,rows):
    # Drag starts on the UI thread. Query only the selected keys, even in a large catalog.
    store = directory/media_ratings.DB
    if not store.exists(): return False
    with closing(sqlite3.connect(store.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
        return any(db.execute("SELECT 1 FROM ratings WHERE uid=? AND path=? AND sig=? AND flag='Reject'",
                              media_ratings.key(row)).fetchone() for row in rows)


def inspect(directory,profile,sources):
    if not sources: raise ValueError('Add files first.')
    spec = PROFILES[profile]
    mounts = volumes.online()
    rows = []
    folders = defaultdict(set)
    notes = []
    related = {}
    for item in sources:
        path = volumes.resolve(item.uid,item.rel,mounts)
        if item.reject: raise ValueError('Remove rejected files before handoff.')
        ext = path.suffix[1:].lower()
        if ext not in spec.formats or any(ord(c)<32 for c in str(path)):
            raise ValueError(f'{path.name} is outside the {profile} profile. Remove it or change editors.')
        if volumes.key(path)[0]!=item.uid or fs.existing_signature(path)!=item.sig:
            raise ValueError(f'{path.name} changed. Reselect the file or reindex.')
        rows.append(fs.Row(path,path.parent,item.sig,'','Editor',volume=item.uid))
        folders[path.parent].add(path.stem.casefold())
        if ext in ('psd','psb','fbx','glb','abc','usd','usda','usdc','usdz'):
            notes.append(f'{path.name} · Check linked assets in the editor.')
        if ext in dependency_map.FORMATS:
            node, = dependency_map.inspect(path.parent,{path.name:item.sig},fs)
            if node.note: notes.append(f'{path.name} · {node.note}')
            for link in node.links:
                if link.state=='Missing':
                    if not link.target.is_relative_to(path.parent) or any(':' in part for part in link.target.relative_to(path.parent).parts):
                        raise ValueError('Unsafe project reference.')
                    try: related[link.target] = fs.existing_signature(link.target)
                    except (ValueError,OSError):
                        raise ValueError(f'{path.name} · Missing or unsafe link · {link.reference}') from None
                elif link.state!='Included':
                    notes.append(f'{path.name} · {link.state} · {link.reference}')
    paths = tuple(row.src for row in rows)
    if len(set(paths))!=len(paths): raise ValueError('Remove repeated files.')
    if rejected(directory,rows):
        raise ValueError('A selected file is marked Reject. Review the selection.')
    selected = set(paths)
    for folder,stems in folders.items():
        for peer in folder.iterdir():
            if peer in selected or peer.stem.casefold() not in stems: continue
            if peer.suffix.lower() in ('.xmp','.aae','.dop','.pp3','.thm','.lrv','.srt','.mtl',
                                       '.jpg','.jpeg','.mov','.wav','.xml') or peer.suffix.lower() in raw_engine.EXTENSIONS:
                related[peer] = fs.existing_signature(peer)
    return Plan(profile,paths,tuple(sorted(related.items())),tuple(notes))


def verify(directory,plan,sources):
    if inspect(directory,plan.profile,sources)!=plan:
        raise ValueError('Paths or companion files changed. Review the handoff again.')
    return plan.paths
