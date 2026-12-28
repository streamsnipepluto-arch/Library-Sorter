"""Local drive identities and paths relative to their volume roots."""
from pathlib import Path
import ctypes
import os
import time


def identify(root):
    if os.name != 'nt':
        return 'dev-'+str(root.stat().st_dev)
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    name = ctypes.create_unicode_buffer(128)
    serial = ctypes.c_uint32()
    mount = str(root)
    if (api.GetDriveTypeW(mount) not in (2, 3)
            or not api.GetVolumeNameForVolumeMountPointW(mount, name, len(name))
            or not api.GetVolumeInformationW(mount, None, 0, ctypes.byref(serial),
                                             None, None, None, 0)):
        raise ValueError('Cannot identify local volume '+mount)
    return name.value.casefold() + f'#{serial.value:08x}'


def key(path):
    if not path.is_absolute():
        raise ValueError('Absolute local path required')
    root = Path(path.anchor)
    return identify(root), str(path.relative_to(root))


def online():
    if os.name != 'nt':
        return {identify(Path('/')): Path('/')}
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    roots = {}
    for i in range(26):
        if mask & (1 << i):
            root = Path(chr(65+i)+':/')
            try:
                uid = identify(root)
            except (ValueError, OSError):
                continue
            # An ambiguous mapping must never be used for an automatic write.
            roots[uid] = None if uid in roots else root
    return {uid:path for uid,path in roots.items() if path is not None}


def schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS volumes(uid TEXT PRIMARY KEY, mount TEXT, seen INTEGER);
        CREATE TABLE IF NOT EXISTS locations(
            entry INTEGER PRIMARY KEY, src_vol TEXT, src_rel TEXT, dst_vol TEXT,
            dst_rel TEXT, original TEXT, recovery_rel TEXT);
        CREATE INDEX IF NOT EXISTS src_lookup ON locations(src_vol,src_rel);
        CREATE TABLE IF NOT EXISTS scan_rules(uid TEXT, rel TEXT, enabled INTEGER, PRIMARY KEY(uid,rel));
        CREATE TABLE IF NOT EXISTS sources(uid TEXT, rel TEXT, PRIMARY KEY(uid,rel));
        CREATE TABLE IF NOT EXISTS destinations(
            uid TEXT, source TEXT, kind TEXT, phrase TEXT, target TEXT, identity TEXT,
            PRIMARY KEY(uid,source,kind,phrase));
        CREATE TABLE IF NOT EXISTS move_sources(uid TEXT, rel TEXT, PRIMARY KEY(uid,rel));
        CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS scans(uid TEXT, rel TEXT, sig TEXT, rules TEXT,
            folder TEXT, reason TEXT, PRIMARY KEY(uid,rel));
    """)


def remember(db, mounts):
    with db:
        db.executemany('INSERT OR REPLACE INTO volumes VALUES(?,?,?)',
                       [(uid,str(root),int(time.time())) for uid,root in mounts.items()])


def register(db, entry, source, target, original, recovery):
    dst, rel = key(target)
    src, path = key(source) if source else (None, None)
    hold = None
    if recovery:
        drive, hold = key(Path(recovery))
        if drive != dst:
            raise ValueError('Recovery must be on destination volume')
    db.execute('INSERT INTO locations VALUES(?,?,?,?,?,?,?)',
               (entry,src,path,dst,rel,original,hold))
    for uid,p in ((src,source),(dst,target)):
        if uid:
            db.execute('INSERT OR REPLACE INTO volumes VALUES(?,?,?)',
                       (uid,p.anchor,int(time.time())))


def resolve(uid, rel, mounts):
    root = mounts.get(uid)
    if not root:
        raise ValueError('Volume offline or ambiguous')
    suffix = Path(rel)
    if suffix.anchor or '..' in suffix.parts:
        raise ValueError('Invalid relative path')
    return root/suffix


def remap(db, entry, mounts):
    loc = db.execute('SELECT * FROM locations WHERE entry=?',(entry['id'],)).fetchone()
    if not loc:
        return entry  # Historical receipts still use their recorded paths and stamps.
    result = dict(entry)
    for field,uid,rel in [('target','dst_vol','dst_rel'),('source','src_vol','src_rel'),
                          ('recovery','dst_vol','recovery_rel')]:
        if loc[rel] is not None:
            p = resolve(loc[uid],loc[rel],mounts)
            if key(p)[0] != loc[uid]:
                raise ValueError('Drive changed while restoring')
            result[field] = str(p)
    return result
