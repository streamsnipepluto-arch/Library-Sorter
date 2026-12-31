"""Disposable migration exercise. Never execute a transferred project."""
import os
from pathlib import Path
import shutil
import tempfile
import unittest

import migration_execution as repair
import migration_handoff as handoff
import migration_lifecycle as life


DATA = {'app.py': b'print("fixture")\r\n', 'requirements.txt': b'',
        'data/Café 01.txt': b'\x00\xff\r\nfixture', 'notes.txt': b'omitted'}
INCLUDED = {k:v for k,v in DATA.items() if k != 'notes.txt'}


def workspace():
    # Windows discovery excludes AppData, including the usual TEMP folder.
    return tempfile.TemporaryDirectory(prefix='LS verify ',dir=Path.home() if os.name=='nt' else None)


def contents(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}


def send(base):
    src = base/'Demo project'
    (src/'data').mkdir(parents=True)
    for name,data in DATA.items():
        (src/name).write_bytes(data)
    vault = base/'backup'
    vault.mkdir()
    life.start(base,src)
    index = life.backup.create(life.backup.preview(src,vault))
    case = life.protect(base,life.cases(base)[0],index)
    if contents(life.backup.restore(index,base)) != DATA:
        raise ValueError('Independent restore failed.')
    archive = life.package.build(life.package_preview(case,lambda msg:None,None),base,{'notes.txt'})
    case = life.attach(base,case,archive)
    packet = handoff.export(base,case,base)
    if packet.request['files'] != len(INCLUDED) or packet.request['omitted'] != 1:
        raise ValueError('Unexpected transfer counts.')
    return packet


def receive(base,folder,expected):
    packet = handoff.receive(folder/'handoff.json')
    if handoff.fingerprint(packet.request) != expected:
        raise ValueError('Sender fingerprint mismatch.')
    plan = life.importer.preview(packet.archive,base,'Restored Ω')
    root = life.importer.restore(plan)
    report = handoff.verify_copy(base,packet,root)
    if contents(root) != INCLUDED or report.issues or report.matched != len(INCLUDED):
        raise ValueError('Restored fixture differs.')
    return packet,report


class RoundTrip(unittest.TestCase):
    def setUp(self):
        tmp = workspace()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.sender = self.base/'sender'
        self.receiver = self.base/'receiver'
        self.sender.mkdir()
        self.receiver.mkdir()
        self.sent = send(self.sender)
        self.folder = shutil.copytree(self.sent.record.parent,self.receiver/'delivery')
        self.expected = handoff.fingerprint(self.sent.request)

    def test_repair_rollback_repair_and_signoff(self):
        offline = self.sender.rename(self.base/'offline')
        packet,report = receive(self.receiver,self.folder,self.expected)
        root = report.root
        names = ('app.py','data/Café 01.txt')
        (root/names[0]).write_bytes(b'changed')
        (root/names[1]).unlink()
        with self.assertRaises(ValueError):
            handoff.complete(self.receiver,packet,report,self.receiver,approved=True)
        self.assertFalse(list(self.receiver.glob('Completion-*')))
        damaged = contents(root)
        def validate():
            return handoff.verify_copy(self.receiver,packet,root)
        fixed = repair.execute(repair.preview(validate()),names)
        self.assertEqual(contents(root),INCLUDED)
        repair.execute(repair.rollback_preview(validate(),fixed.receipt),names)
        self.assertEqual(contents(root),damaged)
        repair.execute(repair.preview(validate()),names)
        self.assertEqual(contents(root),INCLUDED)
        receipt = handoff.complete(self.receiver,packet,validate(),self.receiver,approved=True)
        returned = self.base/'receipt.json'
        shutil.copyfile(receipt.path,returned)
        self.receiver.rename(self.base/'disconnected')
        offline.rename(self.sender)
        case, = life.cases(self.sender)
        evidence = handoff.inspect(self.sender,case,returned)
        self.assertEqual(evidence.fingerprint,receipt.fingerprint)
        saved = handoff.accept(self.sender,case,evidence,approved=True)
        self.assertEqual(life.cases(self.sender),(saved,))
        self.assertTrue(saved.closed)
        stages = life.review(self.sender,saved).stages
        self.assertEqual([s.state for s in stages],['Verified']*3+['Reported']*4+['Verified'])
        self.assertEqual(contents(saved.source),DATA)

    def test_late_case_collision(self):
        plan = life.importer.preview(self.folder/'project.zip',self.receiver,'Restore Here')
        existing = self.receiver/'restore here'
        existing.mkdir()
        with self.assertRaises(ValueError):
            life.importer.restore(plan)
        self.assertEqual(list(existing.iterdir()),[])
        self.assertFalse(list(self.receiver.glob('.import-*')))

    def test_reject_wrong_fingerprint_before_restore(self):
        with self.assertRaisesRegex(ValueError,'fingerprint mismatch'):
            receive(self.receiver,self.folder,'0'*64)
        self.assertEqual(list(self.receiver.iterdir()),[self.folder])


@unittest.skipUnless(os.name=='nt','Requires native Windows file handling')
class WindowsFiles(unittest.TestCase):
    setUp = RoundTrip.setUp

    def test_exclusive_zip_lock_then_retry(self):
        import ctypes
        from ctypes import wintypes as wt
        api = ctypes.WinDLL('kernel32',use_last_error=True)
        create = api.CreateFileW
        create.argtypes = (wt.LPCWSTR,wt.DWORD,wt.DWORD,wt.LPVOID,wt.DWORD,wt.DWORD,wt.HANDLE)
        create.restype = wt.HANDLE
        api.CloseHandle.argtypes = (wt.HANDLE,)
        # GENERIC_READ, no sharing, OPEN_EXISTING.
        handle = create(str(self.folder/'project.zip'),0x80000000,0,None,3,0,None)
        if handle == wt.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            with self.assertRaises((OSError,ValueError)):
                receive(self.receiver,self.folder,self.expected)
            self.assertEqual(list(self.receiver.iterdir()),[self.folder])
        finally:
            api.CloseHandle(handle)
        receive(self.receiver,self.folder,self.expected)


def exchange(mode,folder,expected=None):
    """CI exchanges only a synthetic ZIP and JSON. Never import into the artifact directory."""
    with workspace() as tmp:
        base = Path(tmp).resolve()
        if mode=='send':
            packet = send(base)
            folder.mkdir()
            for item in (packet.record,packet.archive):
                shutil.copyfile(item,folder/item.name)
            return handoff.fingerprint(packet.request)
        if mode!='receive' or not expected:
            raise ValueError('Expected a sender fingerprint.')
        packet,report = receive(base,folder,expected)
        receipt = handoff.complete(base,packet,report,base,approved=True)
        if handoff.read(receipt.path,'completion')['request']!=expected:
            raise ValueError('Completion evidence does not match this transfer.')
        return receipt.fingerprint
