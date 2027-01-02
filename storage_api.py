"""Berserk Storage API v1. Trusted local Python callers, no desktop or global profile."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4
import json
import os
import re
import shutil
import sqlite3
import stat
import time

from storage_files import Root, StorageError, profile_identity, local, relative, stamp

ASSET_SCHEMA = 'berserk.library-sorter.asset/v1'
REF_SCHEMA = 'berserk.hub.reference/v1'
_CATALOG = 'storage-api-v1.sqlite3'


def _token(value):
    if type(value) is not str or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,95}', value):
        raise StorageError('invalid identifier')
    return value


@dataclass(frozen=True)
class AssetRef:
    namespace: str
    stable_id: str
    revision: str

    def __post_init__(self):
        _token(self.stable_id)
        _token(self.revision)
        if (type(self.namespace) is not str or len(self.namespace) != 36
                or str(UUID(self.namespace, version=4)) != self.namespace):
            raise StorageError('invalid namespace')

    def to_dict(self):
        return dict(schema=REF_SCHEMA, owner='library-sorter', record_type='asset',
                    namespace=self.namespace, stable_id=self.stable_id, revision=self.revision)

    @classmethod
    def from_dict(cls, obj):
        if type(obj) is not dict:
            raise StorageError('invalid reference')
        try:
            ref = cls(obj['namespace'], obj['stable_id'], obj['revision'])
        except (KeyError, ValueError):
            raise StorageError('invalid reference') from None
        if ref.to_dict() != obj:
            raise StorageError('invalid reference')
        return ref


_SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory(singleton INTEGER PRIMARY KEY CHECK(singleton=1), namespace TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assets(
    id TEXT PRIMARY KEY, revision TEXT NOT NULL, owner TEXT NOT NULL, role TEXT NOT NULL,
    root TEXT NOT NULL, volume TEXT NOT NULL, folder TEXT NOT NULL, directory_id TEXT NOT NULL,
    name TEXT NOT NULL, pathkey TEXT NOT NULL, file_id TEXT NOT NULL, size INTEGER NOT NULL,
    modified INTEGER NOT NULL, digest TEXT NOT NULL,
    UNIQUE(owner, role, root, pathkey));
CREATE INDEX IF NOT EXISTS by_file ON assets(volume, file_id);
CREATE TABLE IF NOT EXISTS dependencies(
    asset TEXT NOT NULL, client TEXT NOT NULL, label TEXT NOT NULL,
    PRIMARY KEY(asset, client, label));
CREATE TABLE IF NOT EXISTS receipts(
    number INTEGER PRIMARY KEY, asset TEXT NOT NULL, revision TEXT NOT NULL,
    client TEXT NOT NULL, action TEXT NOT NULL, recorded_ns INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS by_asset ON receipts(asset, number);
"""


class StorageAPI:
    """Bind one trusted client to an explicit operator-managed profile and folder map.

    authorize(client, operation, pin_or_none) must return exactly True on every check.
    This is a local integration boundary, not a sandbox for untrusted Python code.
    """

    def __init__(self, profile, *, client, authorize, roots, protected_roots):
        self._client = _token(client)
        if not callable(authorize) or not roots or protected_roots is None:
            raise StorageError('missing owner policy')
        self._authorize = authorize
        self._roots = {_token(key): local(p) for key, p in roots.items()}
        self._profile = local(profile)
        self._protected = (self._profile, *(local(p) for p in protected_roots))
        self._path = self._profile / _CATALOG
        self._profile_id = profile_identity(self._profile, (*self._roots.values(), *self._protected[1:]))
        with self._db(create=True) as db:
            db.executescript(_SCHEMA)
            db.execute('INSERT OR IGNORE INTO inventory VALUES(1,?)', (str(uuid4()),))
            self.namespace = db.execute('SELECT namespace FROM inventory').fetchone()[0]

    @contextmanager
    def _db(self, create=False):
        # Never silently initialize a replacement catalog after a disconnect.
        if profile_identity(self._profile, ()) != self._profile_id:
            raise StorageError('profile changed')
        for suffix in ('', '-journal', '-shm', '-wal'):
            candidate = self._path.with_name(self._path.name + suffix)
            try:
                info = candidate.lstat()
            except FileNotFoundError:
                if not suffix and not create:
                    raise StorageError('profile missing') from None
                continue
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or getattr(info, 'st_file_attributes', 0) & 0x445400):
                raise StorageError('unsafe catalog')
        mode = 'rwc' if create else 'rw'
        with closing(sqlite3.connect(self._path.as_uri() + '?mode=' + mode, uri=True)) as db, db:
            db.row_factory = sqlite3.Row
            if not create:
                current = db.execute('SELECT namespace FROM inventory').fetchone()
                if current is None or current[0] != self.namespace:
                    raise StorageError('profile changed')
            yield db

    def _allow(self, action, ref=None):
        if ref is not None and (type(ref) is not AssetRef or ref.namespace != self.namespace):
            raise StorageError('unrelated')
        try:
            permitted = self._authorize(self._client, action, ref)
        except Exception:
            permitted = False
        if permitted is not True:
            raise PermissionError('access denied')

    def _root(self, key):
        path = self._roots.get(_token(key))
        if path is None:
            raise StorageError('offline')
        return Root.inspect(path, self._protected)

    def _source(self, row):
        root = self._root(row['root'])
        if root.volume != row['volume']:
            raise StorageError('offline')
        if root.key != (row['volume'], row['folder'], row['directory_id']):
            raise StorageError('changed')
        return root

    def _lookup(self, db, ref, action, *, exact=True):
        if type(ref) is not AssetRef:
            raise StorageError('invalid reference')
        self._allow(action, ref)
        row = db.execute('SELECT * FROM assets WHERE id=?', (ref.stable_id,)).fetchone()
        if row is None:
            raise StorageError('missing')
        if exact and row['revision'] != ref.revision:
            raise StorageError('stale')
        return row

    @staticmethod
    def _signature(row):
        return row['file_id'], row['size'], row['modified']

    def _receipt(self, db, ref, action):
        db.execute('INSERT INTO receipts(asset,revision,client,action,recorded_ns) VALUES(?,?,?,?,?)',
                   (ref.stable_id, ref.revision, self._client, action, time.time_ns()))

    def register_asset(self, root, name, *, role, previous=None):
        """Register a selected existing file. Replacing a revision requires its current pin."""
        return self._register(root, name, _token(role), previous, False)

    def relink_asset(self, ref, root, name):
        """Rebind after a verified relocation. No file copy or implicit search."""
        if type(ref) is not AssetRef:
            raise StorageError('invalid reference')
        return self._register(root, name, None, ref, True)

    def _register(self, root, name, role, previous, relink):
        action = 'relink_asset' if relink else 'register_asset'
        self._allow(action, previous)
        if previous is not None:
            with self._db() as db:
                prior = self._lookup(db, previous, action)
                if prior['owner'] != self._client:
                    raise PermissionError('access denied')
        key = os.path.normcase(str(relative(name)))
        folder = self._root(root)
        signature, digest = folder.digest(name)
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            self._allow(action, previous)
            if folder != self._root(root) or stamp(folder.inspect_file(name)) != signature:
                raise StorageError('changed')
            if previous is not None:
                old = self._lookup(db, previous, action)
                if old != prior:
                    raise StorageError('changed')
                if relink:
                    role = old['role']
                    if old['digest'] != digest:
                        raise StorageError('integrity mismatch')
                elif (old['root'], old['pathkey'], old['role']) != (root, key, role):
                    raise StorageError('unrelated')
            else:
                old = db.execute('''SELECT * FROM assets WHERE owner=? AND role=?
                                    AND root=? AND pathkey=?''',
                                 (self._client, role, root, key)).fetchone()
            if old is not None:
                current = AssetRef(self.namespace, old['id'], old['revision'])
                self._allow(action, current)
                if previous is not None and not relink and self._source(old) != folder:
                    raise StorageError('changed')
                if ((old['root'], old['pathkey'], old['volume'], old['folder'], old['directory_id'])
                        == (root, key, *folder.key) and self._signature(old) == signature
                        and old['digest'] == digest):
                    return current
                if previous is None:
                    raise StorageError('revision required')
            ref = previous if relink else AssetRef(
                self.namespace, old['id'] if old else uuid4().hex, uuid4().hex)
            try:
                db.execute('''INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,
                    root=excluded.root, volume=excluded.volume, folder=excluded.folder,
                    directory_id=excluded.directory_id, name=excluded.name, pathkey=excluded.pathkey,
                    file_id=excluded.file_id, size=excluded.size, modified=excluded.modified,
                    digest=excluded.digest''',
                    (ref.stable_id, ref.revision, self._client, role, root, *folder.key,
                     name, key, *signature, digest))
            except sqlite3.IntegrityError:
                raise StorageError('location conflict') from None
            self._receipt(db, ref, action)
            return ref

    def _availability(self, ref):
        current = ref
        with self._db() as db:
            try:
                row = self._lookup(db, ref, 'resolve_asset', exact=False)
                current = AssetRef(self.namespace, row['id'], row['revision'])
                self._allow('resolve_asset', current)
                root = self._source(row)
                status = ('available' if stamp(root.inspect_file(row['name'])) == self._signature(row)
                          else 'changed')
            except StorageError as error:
                status = str(error)
                if status not in ('protected', 'changed', 'missing', 'offline'):
                    raise
            if status != 'available':
                self._allow('resolve_asset', ref)
                return ref, status
            self._fresh(db, current, row, 'resolve_asset')
            return current, status

    def resolve_asset(self, ref):
        """Fresh metadata check. Use verify_integrity for a content check."""
        current, status = self._availability(ref)
        return 'stale' if current != ref else status

    def read_asset(self, ref):
        """Closed, path-free availability reply. Changed bytes never imply a new pin."""
        current, status = self._availability(ref)
        if status == 'changed':
            raise StorageError('changed')
        return json.dumps(dict(schema=ASSET_SCHEMA, asset=current.to_dict(), status=status),
                          separators=(',', ':')).encode('utf-8')

    def _fresh(self, db, ref, row, action):
        # A verified relink can change the location without advancing the revision.
        if self._lookup(db, ref, action) != row:
            raise StorageError('changed')

    def _verified(self, db, ref, action):
        row = self._lookup(db, ref, action)
        root = self._source(row)
        _, digest = root.digest(row['name'], self._signature(row))
        if digest != row['digest']:
            raise StorageError('integrity mismatch')
        self._fresh(db, ref, row, action)
        return row

    def verify_integrity(self, ref):
        """Return True on a verified match. Any incomplete check raises."""
        with self._db() as db:
            self._verified(db, ref, 'verify_integrity')
            return True

    def check_duplicate(self, first, second):
        """Compare two authorized pins only. Equality carries no cleanup authority."""
        with self._db() as db:
            a = self._verified(db, first, 'check_duplicate')
            b = self._verified(db, second, 'check_duplicate')
            self._fresh(db, first, a, 'check_duplicate')
            if stamp(self._source(a).inspect_file(a['name'])) != self._signature(a):
                raise StorageError('changed')
            return a['digest'] == b['digest']

    def register_dependency(self, ref, label):
        return self._dependency(ref, label, True)

    def release_dependency(self, ref, label):
        return self._dependency(ref, label, False)

    def _dependency(self, ref, label, add):
        action = 'register_dependency' if add else 'release_dependency'
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._lookup(db, ref, action)
            self._source(row)
            sql = ('INSERT OR IGNORE INTO dependencies VALUES(?,?,?)' if add else
                   'DELETE FROM dependencies WHERE asset=? AND client=? AND label=?')
            changed = db.execute(sql, (ref.stable_id, self._client, _token(label))).rowcount
            if changed:
                self._receipt(db, ref, action)
            return bool(changed)

    def get_operation_history(self, ref, *, limit=50):
        """Newest metadata changes for this client only. No file paths or client names."""
        if type(limit) is not int or not 1 <= limit <= 200:
            raise StorageError('invalid limit')
        with self._db() as db:
            self._lookup(db, ref, 'get_operation_history')
            return [dict(r) for r in db.execute('''SELECT number,revision,action,recorded_ns
                FROM receipts WHERE asset=? AND client=? ORDER BY number DESC LIMIT ?''',
                (ref.stable_id, self._client, limit))]

    def _capacity(self, root, required, reserve):
        if any(type(n) is not int or n < 0 for n in (required, reserve)):
            raise StorageError('invalid byte count')
        folder = self._root(root)
        try:
            space = shutil.disk_usage(folder.path)
        except OSError:
            raise StorageError('unavailable') from None
        if self._root(root) != folder:
            raise StorageError('changed')
        return dict(root=root, total=space.total, free=space.free, required=required,
                    reserve=reserve, fits=required + reserve <= space.free)

    def get_storage_status(self, root):
        self._allow('get_storage_status')
        space = self._capacity(root, 0, 0)
        self._allow('get_storage_status')
        return dict(root=root, total=space['total'], free=space['free'])

    def request_storage(self, root, required, *, reserve=0):
        """Advisory check only. Does not reserve disk space."""
        self._allow('request_storage')
        result = self._capacity(root, required, reserve)
        self._allow('request_storage')
        return result

    def request_archive(self, ref, archive_root, *, reserve=0):
        return self._preview(ref, archive_root, reserve, False)

    def request_restore(self, ref, archive_root, *, reserve=0):
        return self._preview(ref, archive_root, reserve, True)

    def _preview(self, ref, archive_root, reserve, restore):
        """Preview a mirror copy. Never enqueue, create, replace, move or delete a file."""
        action = 'request_restore' if restore else 'request_archive'
        with self._db() as db:
            row = self._lookup(db, ref, action)
            home = self._source(row)
            archive = self._root(archive_root)
            target = home if restore else archive
            name = row['name']
            if restore:
                archive_stamp, digest = archive.digest(name)
                if digest != row['digest']:
                    raise StorageError('integrity mismatch')
            else:
                self._verified(db, ref, action)
            capacity = self._capacity(row['root'] if restore else archive_root, row['size'], reserve)
            if self._source(row) != home or self._root(archive_root) != archive:
                raise StorageError('changed')
            if restore:
                if stamp(archive.inspect_file(name)) != archive_stamp:
                    raise StorageError('changed')
            else:
                if stamp(home.inspect_file(name)) != self._signature(row):
                    raise StorageError('changed')
                held = db.execute('''SELECT 1 FROM dependencies d JOIN assets a ON a.id=d.asset
                    WHERE a.id=? OR (a.volume=? AND a.file_id=?) LIMIT 1''',
                                  (ref.stable_id, row['volume'], row['file_id'])).fetchone()
                if held:
                    raise StorageError('dependency')
            try:
                target.inspect_file(name)
            except StorageError as error:
                if str(error) != 'missing':
                    raise
            else:
                raise StorageError('destination exists')
            self._fresh(db, ref, row, action)
            return dict(operation=action, asset=ref.to_dict(), archive_root=archive_root,
                        status='review_required' if capacity['fits'] else 'insufficient_space',
                        capacity=capacity)
