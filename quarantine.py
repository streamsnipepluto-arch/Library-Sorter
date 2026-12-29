"""Explicit, receipt-scoped retirement of reviewed duplicates. No directory sweeps."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
import hashlib
import json
import os
import re
import stat

import cleanup_activity
import dependency_guard
import duplicate_cleanup
import duplicates
import manual_bin
import receipts
import transfer_recovery
import universal_duplicates
import volumes


@dataclass(frozen=True)
class Candidate:
    key: int
    source: Path
    target: Path
    keeper: Path
    signature: tuple
    retained: tuple
    digest: str


@dataclass(frozen=True)
class Preview:
    batch: str
    ready: tuple
    blocked: tuple

    @property
    def phrase(self):
        return f'PURGE {len(self.ready)}'


def check(db, batch, key, fs):
    match = re.fullmatch(r'(\d{8})-\d{6}-manual-bin-duplicates-review-(\d{4}-\d\d-\d\d)-[a-f0-9]{8}', batch)
    if not match:
        raise ValueError('Only reviewed duplicate batches qualify.')
    due = date.fromisoformat(match[2])
    if (due-datetime.strptime(match[1],'%Y%m%d').date()).days not in (7,30,90) or date.today()<due:
        raise ValueError(f'Protected until review on {due}.')
    row = db.execute("""SELECT e.*,src_vol,dst_vol FROM entries e JOIN locations ON entry=e.id
        WHERE e.id=? AND batch=? AND kind='bin' AND state='done'""",(key,batch)).fetchone()
    if not row or not row['src_vol'] or row['src_vol']!=row['dst_vol']:
        raise ValueError('No completed same-drive bin record.')
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='cleanup_kept'").fetchone():
        raise ValueError('No keeper recorded.')
    saved = db.execute('SELECT keeper FROM cleanup_kept WHERE batch=? AND source=?',(batch,row['source'])).fetchone()
    if not saved or not saved[0]:
        raise ValueError('No keeper recorded.')
    current = volumes.remap(db,row,volumes.online())
    src,binfile,keep = map(Path,(current['source'],current['target'],saved[0]))
    if (str(src)!=row['source'] or str(binfile)!=row['target'] or
            binfile.parent!=Path.home()/manual_bin.BIN or not re.fullmatch('[0-9a-f]{32}',binfile.name)
            or not manual_bin.personal(src.parent) or src.is_relative_to(fs.HERE)
            or any(fs.blocked(s) or ':' in s or s.endswith((' ','.')) or s.startswith('~')
                   for s in src.relative_to(Path.home()).parts)):
        raise ValueError('Unexpected location.')
    fs.ensure(binfile.parent)
    sig = fs.stamp(binfile)
    if getattr(binfile.lstat(),'st_file_attributes',0) & stat.FILE_ATTRIBUTE_READONLY:
        raise ValueError('Read-only bin file. Restore or inspect manually.')
    if not sig[1] or sig!=tuple(json.loads(row['signature'])):
        raise ValueError('Bin file changed.')
    fs.ensure(src.parent)
    try:
        src.lstat()
    except FileNotFoundError:
        pass
    else:
        raise ValueError('Original path occupied.')
    fs.check_project(src.parent)
    reason = (dependency_guard.automatic_reason(src) or dependency_guard.live_reason(src.parent)
              or universal_duplicates.protection(src.relative_to(Path.home()),False))
    if reason or duplicates.image_roles([src,keep]):
        raise ValueError(reason or 'Shared image paths.')
    item = manual_bin.validate(keep,row['src_vol'],fs)
    duplicate_cleanup.check(item,fs)
    if item.signature[:2]==sig[:2] or item.signature[2]!=sig[2]:
        raise ValueError('No independent matching copy.')
    return Candidate(key,src,binfile,keep,sig,item.signature,row['sha256'])


def preview(directory,batch,items,fs,progress):
    ready,blocked = [],[]
    if not items or len(items)>100 or len({i.key for i in items})!=len(items):
        raise ValueError('Select distinct entries on one page.')
    with closing(receipts.connect(directory)) as db:
        for n,item in enumerate(items,1):
            progress(f'Checking duplicate {n} of {len(items)}')
            try:
                c = check(db,batch,item.key,fs)
                if (str(c.source),str(c.target),str(c.keeper))!=(item.source,item.target,item.keeper):
                    raise ValueError('Receipt changed. Refresh Cleanup.')
                for path in (c.keeper,c.target):
                    if fs.digest(path).hex()!=c.digest:
                        raise ValueError('Contents no longer match.')
                ready.append(c)
            except (OSError,ValueError,TypeError) as ex:
                blocked.append((item.source,str(ex)))
    return Preview(batch,tuple(ready),tuple(blocked))


@contextmanager
def locked(path,signature,digest,delete=False):
    """Deny concurrent writes and renames. Mark only the verified handle for deletion."""
    if os.name!='nt':
        raise ValueError('Permanent purge requires Windows.')
    import ctypes as ct
    from ctypes import wintypes as w
    import msvcrt
    api = ct.WinDLL('kernel32',use_last_error=True)
    create = api.CreateFileW
    create.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]
    create.restype = w.HANDLE
    # OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, FILE_SHARE_READ
    h = create(str(path),0x80000000 | (0x10000 if delete else 0),1,None,3,0x200000,None)
    if h==ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(h,os.O_RDONLY | os.O_BINARY)
    except BaseException:
        api.CloseHandle(w.HANDLE(h))
        raise
    with os.fdopen(fd,'rb') as stream:
        def verify_handle():
            st = os.fstat(fd)
            if st.st_nlink!=1 or (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=signature:
                raise ValueError('File identity changed.')
            if not delete:
                return
            # FileStreamInfo must contain only the default unnamed data stream.
            info = ct.create_string_buffer(4096)
            if not api.GetFileInformationByHandleEx(w.HANDLE(h),7,info,len(info)):
                raise ct.WinError(ct.get_last_error())
            if (int.from_bytes(info.raw[:4],'little') or int.from_bytes(info.raw[4:8],'little')!=14
                    or info.raw[24:38]!='::$DATA'.encode('utf-16-le')):
                raise ValueError('Extra data streams or unsupported filesystem.')
        verify_handle()
        sha = hashlib.sha256()
        for block in iter(lambda:stream.read(1048576),b''):
            sha.update(block)
        if sha.hexdigest()!=digest:
            raise ValueError('Content changed after preview.')
        used = False
        def dispose():
            nonlocal used
            if not delete or stream.closed or used:
                raise ValueError('Invalid or expired deletion handle.')
            used = True
            # Streams can be added separately from the unnamed data stream.
            verify_handle()
            flag = ct.c_ubyte(1)  # FILE_DISPOSITION_INFO.DeleteFile is BOOLEAN.
            if not api.SetFileInformationByHandle(w.HANDLE(h),4,ct.byref(flag),ct.sizeof(flag)):
                raise ct.WinError(ct.get_last_error())
        yield dispose


def execute(directory,plan,phrase,fs,progress):
    if not plan.ready or phrase!=plan.phrase:
        raise ValueError('Confirmation did not match.')
    completed = []
    total = 0
    holding = Path.home()/manual_bin.BIN
    with transfer_recovery.exclusive(directory), closing(receipts.connect(directory)) as db:
        before = cleanup_activity.free_bytes(holding)
        for n,c in enumerate(plan.ready,1):
            progress(f'Verifying for purge {n} of {len(plan.ready)}')
            pending = False
            try:
                if check(db,plan.batch,c.key,fs)!=c:
                    raise ValueError('Selection changed.')
                with locked(c.keeper,c.retained,c.digest), locked(c.target,c.signature,c.digest,True) as dispose:
                    if check(db,plan.batch,c.key,fs)!=c:
                        raise ValueError('Selection changed.')
                    with db:
                        if not db.execute("""UPDATE entries SET state='purging',detail='Purge interrupted or unconfirmed. Inspect bin.'
                              WHERE id=? AND batch=? AND kind='bin' AND state='done'""",(c.key,plan.batch)).rowcount:
                            raise ValueError('Receipt changed.')
                    pending = True
                    dispose()
                fs.ensure(holding)
                try:
                    c.target.lstat()
                except FileNotFoundError:
                    pass
                else:
                    raise ValueError('Deletion unconfirmed. Refresh Cleanup.')
                with db:
                    db.execute("UPDATE entries SET state='purged',detail=? WHERE id=?",
                               (f'Permanently purged {datetime.now():%Y-%m-%d %H:%M:%S}. Cannot undo.',c.key))
                completed.append(c.key)
                total += c.signature[2]
            except (OSError,ValueError,TypeError) as ex:
                with db:
                    db.execute("UPDATE entries SET detail=? WHERE id=? AND batch=? AND state=?",
                               ('Purge needs review · '+str(ex),c.key,plan.batch,'purging' if pending else 'done'))
                if pending:
                    break
        after = cleanup_activity.free_bytes(holding)
        if completed and None not in (before,after):
            measure = (f' Purge run · drive free {before} → {after} bytes across all activity '
                       f'({len(completed)} purged).')
            with db:
                db.executemany("UPDATE entries SET detail=detail || ? WHERE id=? AND state='purged'",
                               ((measure,key) for key in completed))
        receipts.export(db,directory,plan.batch)
    change = 'unavailable' if None in (before,after) else ('+' if after>=before else '−')+duplicates.size_text(abs(after-before))
    return (f'Purged {len(completed)}/{len(plan.ready)} · {duplicates.size_text(total)} logical. Drive free change {change} '
            '(all activity). Refresh the index. Inspect remaining entries for issues.')


def review(app,plan):
    import tkinter as tk
    from tkinter import ttk
    import desktop as ui
    box = tk.Toplevel(app.w)
    box.title('Berserk Studios  /  Review permanent purge')
    box.transient(app.w)
    box.geometry('780x490')
    box.grab_set()
    box.bind('<Escape>',lambda _:box.destroy())
    total = duplicates.size_text(sum(c.signature[2] for c in plan.ready))
    ttk.Label(box,text=f'{len(plan.ready)} eligible · {total} logical · {len(plan.blocked)} blocked    /    {plan.batch}').pack(anchor='w',padx=14,pady=10)
    ttk.Label(box,text='Permanent deletion bypasses the Recycle Bin. No undo. Actual free space may differ.').pack(anchor='w',padx=14)
    import purge_audit
    result = purge_audit.latest(app.fs.logdir())
    advice = 'Review every path.' if result.status=='Passed' else 'Keep files in the bin until the check passes.'
    ttk.Label(box,text=f'{result.message}. {advice}',wraplength=730).pack(anchor='w',padx=14,pady=5)
    bar = ttk.Frame(box)
    bar.pack(side='bottom',fill='x',padx=14,pady=12)
    ttk.Button(bar,text='Cancel',command=box.destroy).pack(side='right')
    area = ttk.Frame(box)
    area.pack(fill='both',expand=True,padx=14,pady=10)
    text = tk.Text(area,wrap='word',bg=ui.PANEL,fg=ui.TEXT,relief='flat',padx=9,pady=6)
    scroll = ttk.Scrollbar(area,command=text.yview)
    scroll.pack(side='right',fill='y')
    text.configure(yscrollcommand=scroll.set)
    text.pack(fill='both',expand=True)
    for c in plan.ready:
        text.insert('end',f'PURGE   {c.source}   ({duplicates.size_text(c.signature[2])})\nBin   {c.target}\nKEEP   {c.keeper}\n\n')
    for source,reason in plan.blocked:
        text.insert('end',f'BLOCKED   {source}\n{reason}\n\n')
    text.configure(state='disabled')
    if not plan.ready:
        return
    ttk.Label(bar,text=f'Type {plan.phrase} to confirm').pack(side='left')
    phrase = tk.StringVar()
    ttk.Entry(bar,textvariable=phrase,width=15).pack(side='left',padx=8)
    def submit():
        if app.busy or app.operations.blocked() or phrase.get()!=plan.phrase:
            return
        confirmation = phrase.get()
        box.destroy()
        directory = app.fs.logdir()
        def task():
            note = execute(directory,plan,confirmation,app.fs,app.progress)
            return note,cleanup_activity.load(directory,app.fs,plan.batch)
        app.work(task,'cleanup-report',name='Permanent quarantine purge')
    button = ttk.Button(bar,text='Permanently delete',command=submit,state='disabled')
    button.pack(side='right',padx=8)
    phrase.trace_add('write',lambda *_:button.configure(state='normal' if phrase.get()==plan.phrase else 'disabled'))
