"""Copy-only production packages. Never resolve a path supplied by an archive."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import stat
import tempfile
import uuid

import archive_index
import dependency_map
from duplicates import checkpoint
import production_projects as projects
import sorter as fs
import transfer_recovery
import volumes

MANIFEST = 'production.json'
LIMIT = 64 * 1024**2


def require(condition, message='Invalid production archive'):
    if not condition:
        raise ValueError(message)


def identity(folder):
    return volumes.key(folder)[0], fs.folder_id(folder)


def portable(path):
    for part in path.parts:
        require(part not in ('.','..') and part.rstrip(' .') == part and
                not any(c in '<>:"/\\|?*' or ord(c)<32 for c in part) and
                not PureWindowsPath(part).is_reserved(), 'Unsafe archive name '+str(path))
    return path.as_posix()


def plan(directory, revision, extras, parent, cancel=None):
    name = next(n for k,n,_ in projects.history(directory) if k==revision)
    data = projects.load(directory,revision)
    data.pop('proxies',None)
    tracks = [archive_index.locate(item,fs) for item in data['items']]
    files, folders, warnings = {}, {}, []
    destination = identity(parent)
    for path in dict.fromkeys([*tracks,*extras]):
        checkpoint(cancel)
        fs.ensure(path.parent)
        require(not fs.unsafe(path.lstat()),'Unsafe source '+str(path))
        if path.is_dir():
            require(not parent.is_relative_to(path) and not Path(directory).is_relative_to(path),
                    'Choose a source separate from the destination and Reports.')
            dirs,entries = fs.project_inventory(path,path,None)
            folders.update(dirs)
            files.update((entry.src,entry.sig) for entry in entries)
        else:
            require(not any(fs.blocked(p) for p in path.parts[1:]),'Protected source '+str(path))
            files[path] = fs.stamp(path)
    roots = sorted({Path(p.anchor) for p in files})
    for root in roots:
        checkpoint(cancel)
        inventory = {str(p.relative_to(root)):sig for p,sig in files.items() if p.anchor==root.anchor}
        for node in dependency_map.inspect(root,inventory,fs):
            if node.note:
                warnings.append(f'{node.source} · {node.note}')
            warnings.extend(f'{node.source} · {link.state} · {link.reference}'
                            for link in node.links if link.state!='Included')

    def relative(p):
        root = Path(p.anchor)
        return portable(Path('Media',str(roots.index(root)+1))/p.relative_to(root))

    mapping = {relative(p):(p,sig) for p,sig in files.items()}
    dirs = {relative(p) for p in folders}
    for rel in list(mapping)+list(dirs):
        dirs.update(p.as_posix() for p in Path(rel).parents if p.parts)
    require(len(mapping)==len(files) and len({x.casefold() for x in [*mapping,*dirs]})==len(mapping)+len(dirs),
            'Conflicting archive names')
    meta = dict(format=1,name=name,revision=revision,snapshot=data,tracks=list(map(relative,tracks)),
                folders=sorted(dirs),warnings=warnings,volumes=[volumes.key(r)[0] for r in roots])
    return meta,mapping,folders,destination


def encode(meta):
    return json.dumps(meta,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()


def checksum(meta):
    return hashlib.sha256(encode(meta)).hexdigest()


def read(root):
    fs.ensure(root)
    path = root/MANIFEST
    sig = fs.stamp(path)
    require(sig[2]<=LIMIT)
    with path.open('rb') as stream:
        doc = json.loads(stream.read(LIMIT+1))
    meta = doc['production']
    require(doc['sha256']==checksum(meta) and fs.stamp(path)==sig,'Manifest changed or damaged')
    require(meta['format']==1 and isinstance(meta['name'],str) and meta['name'].isprintable()
            and 0<len(meta['name'])<=100 and type(meta['revision']) is int)
    projects.validate(meta['snapshot'])
    require(len(meta['tracks'])==len(meta['snapshot']['items']))
    for track,item in zip(meta['tracks'],meta['snapshot']['items']):
        index = meta['volumes'].index(item['uid'])+1
        require(track==portable(Path('Media',str(index))/item['rel']) and
                meta['files'][track][0]==json.loads(item['signature'])[2])
    return meta


def inventory(root,meta,cancel):
    # Only paths discovered on disk can become restore inputs or destinations.
    files,dirs,stack = {},[],[root]
    while stack:
        folder = stack.pop()
        fs.ensure(folder)
        for path in folder.iterdir():
            checkpoint(cancel)
            if path.name==MANIFEST and folder==root:
                continue
            rel = portable(path.relative_to(root))
            st = path.lstat()
            require(rel.split('/')[0]=='Media' and not fs.unsafe(st),'Unexpected entry '+rel)
            if stat.S_ISDIR(st.st_mode):
                dirs.append(rel)
                stack.append(path)
            else:
                sig = fs.stamp(path)
                require(rel in meta['files'] and meta['files'][rel][0]==sig[2],'Unexpected or changed file '+rel)
                files[rel] = path,sig
    require(sorted(dirs)==meta['folders'] and set(files)==set(meta['files']),'Missing or unexpected archive entries')
    return files


def transfer(path,sig,target,cancel):
    fs.ensure(path.parent)
    require(fs.stamp(path)==sig,'Source changed '+str(path))
    if target is None:
        digest = fs.digest(path,cancel).hex()
    else:
        fs.ensure(target.parent)
        h = hashlib.sha256()
        with path.open('rb') as src,target.open('xb') as dst:
            while block:=src.read(1024**2):
                checkpoint(cancel)
                h.update(block)
                dst.write(block)
            dst.flush()
            os.fsync(dst.fileno())
        digest = h.hexdigest()
        require(fs.stamp(target)[2]==sig[2],
                'Copy verification failed '+str(target))
    require(fs.stamp(path)==sig,'Source changed '+str(path))
    return [sig[2],digest]


def process(meta,files,progress,cancel,stage=None):
    creating = 'files' not in meta
    if creating:
        meta['files'] = {}
    if stage:
        for folder in meta['folders']:
            checkpoint(cancel)
            fs.ensure((stage/folder).parent)
            (stage/folder).mkdir()
    meter = getattr(progress,'work',None) if not stage and not creating else None
    if meter:
        total = sum(sig[2] for _,sig in files.values())
        checked = 0
        meter.sample('Archive check',0)
    for i,(rel,(path,sig)) in enumerate(files.items(),1):
        checkpoint(cancel)
        phase = 'Copying' if stage else 'Verifying'
        progress(f'{phase} · {i} / {len(files)} · {path.name}')
        record = transfer(path,sig,stage/rel if stage else None,cancel)
        if creating:
            meta['files'][rel] = record
        else:
            require(record==meta['files'][rel],'Checksum mismatch '+rel)
            if meter and total:
                checked += sig[2]
                meter.sample('Archive check',checked/total)


def verify(root,progress=lambda msg:None,cancel=None):
    meta = read(root)
    files = inventory(root,meta,cancel)
    process(meta,files,progress,cancel)
    require(read(root)==meta and inventory(root,meta,cancel)==files,'Archive changed')
    return meta


def publish(parent,dest,meta,files,progress,cancel,recheck,kind):
    require(identity(parent)==dest,'Destination changed')
    require(shutil.disk_usage(parent).free>=sum(sig[2] for _,sig in files.values())+1024**3,
            'Keep at least 1 GiB free after copying.')
    final = parent/f"{kind}-{meta['revision']}-{uuid.uuid4().hex[:10]}"
    stage = Path(tempfile.mkdtemp(prefix='.incomplete-',dir=parent))
    original = identity(stage)
    process(meta,files,progress,cancel,stage)
    raw = encode(dict(production=meta,sha256=checksum(meta)))
    require(len(raw)<=LIMIT,'Manifest exceeds 64 MiB')
    with (stage/MANIFEST).open('xb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    require(read(stage)==meta)
    # Verify the entire staged payload after the last write. Keep the inventory
    # pinned through source revalidation, including signature and link checks.
    staged = inventory(stage,meta,cancel)
    process(meta,staged,progress,cancel)
    recheck()
    require(read(stage)==meta and inventory(stage,meta,cancel)==staged,'Staged archive changed')
    checkpoint(cancel)
    require(identity(parent)==dest and identity(stage)==original,'Destination changed')
    fs.rename_new(stage,final)
    return final


def create(directory,revision,extras,parent,preview,progress=lambda msg:None,cancel=None,*,with_manifest=False):
    with transfer_recovery.exclusive(directory):
        from production_recovery import lookup
        meta,files,_,dest = preview
        output = dict(meta)
        def recheck():
            require(plan(directory,revision,extras,parent,cancel)==preview,'Selection changed. Preview again.')
            if 'files' in output:
                for item,rel in zip(meta['snapshot']['items'],meta['tracks']):
                    digest,_ = lookup(directory,item)
                    require(not digest or output['files'][rel][1]==digest,
                            'Recording differs from saved fingerprint. Run Check and recover.')
        recheck()
        root = publish(parent,dest,output,files,progress,cancel,recheck,'Production')
        return (root,output) if with_manifest else root


def restore(directory,root,parent,expected,progress=lambda msg:None,cancel=None):
    require(not parent.is_relative_to(root),'Choose a destination outside the archive.')
    with transfer_recovery.exclusive(directory):
        meta = read(root)
        require(meta==expected,'Archive changed. Review again.')
        files = inventory(root,meta,cancel)
        def recheck():
            require(read(root)==meta and inventory(root,meta,cancel)==files,'Archive changed')
        final = publish(parent,identity(parent),meta,files,progress,cancel,recheck,'Restored')
    try:
        data = dict(meta['snapshot'],items=[])
        data.pop('proxies',None)
        for rel in meta['tracks']:
            path = final/rel
            fs.ensure(path.parent)
            uid,relative = volumes.key(path)
            data['items'].append(dict(uid=uid,rel=relative,signature=json.dumps(fs.stamp(path))))
        revision = projects.save(directory,('Restored · '+meta['name'])[:100],data)
    except Exception as exc:
        raise ValueError(f'Files restored to {final}. Revision registration failed. {exc}') from exc
    return final,revision
