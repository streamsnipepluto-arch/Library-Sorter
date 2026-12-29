"""Local, advisory Windows test results. No cleanup authority or receipt access."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid

from berserk_brand import VERSION

SUMMARY = 'last-purge-audit.json'
EXPECTED = 14
ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Result:
    status: str
    message: str
    report: str = ''
    token: str = ''


def write(directory,token,report=None,result=None):
    data = dict(token=token,version=VERSION,python=sys.version.split()[0],
                platform=sys.platform,when=datetime.now().strftime('%Y-%m-%d %H:%M'))
    if result is not None:
        data.update(name=report.name,digest=hashlib.sha256(report.read_bytes()).hexdigest(),
                    tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),
                    skipped=len(result.skipped),ok=result.wasSuccessful())
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=directory,delete=False) as tmp:
        json.dump(data,tmp)
    try:
        os.replace(tmp.name,directory/SUMMARY)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def latest(directory):
    try:
        data = json.loads((directory/SUMMARY).read_text(encoding='utf8'))
    except FileNotFoundError:
        return Result('Unknown','No local purge check recorded')
    except (OSError,ValueError):
        return Result('Incomplete','Unreadable purge check · run again')
    try:
        token = data['token']
        if 'name' not in data:
            return Result('Incomplete','Purge check unfinished · run again',token=token)
        name = data['name']
        if not re.fullmatch(r'audit-[a-zA-Z0-9_-]+\.txt',name):
            raise ValueError()
        path = directory/name
        if path.is_symlink() or path.stat().st_size>1_000_000:
            raise ValueError()
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=data['digest']:
            raise ValueError()
        counts = [data[k] for k in ('tests','failures','errors','skipped')]
        if not all(type(n) is int and n>=0 for n in counts):
            raise ValueError()
        total,failed,errors,skipped = counts
        if (data['version'],data['python'],data['platform'])!=(VERSION,sys.version.split()[0],sys.platform):
            status,line = 'Outdated','App or Python changed · run again'
        elif failed or errors or data['ok'] is not True:
            status,line = 'Failed',f'{failed} failures · {errors} errors · keep files in bin'
        elif skipped or total!=EXPECTED or sys.platform!='win32':
            status,line = 'Incomplete',f'{total} tests · {skipped} skipped · run again'
        else:
            status,line = 'Passed',f'{total} Windows checks passed'
        return Result(status,line+' · '+data['when'],raw.decode('utf8'),token)
    except (KeyError,TypeError,ValueError,OSError):
        return Result('Incomplete','Missing or changed purge report · run again')


def run(directory):
    if sys.platform!='win32':
        return Result('Incomplete','This check requires Windows.')
    token = uuid.uuid4().hex
    # Never run tests inside the GUI. The harness redirects the profile and temporary files.
    try:
        write(directory,token)
        proc = subprocess.run([sys.executable,'-I','-B','-X','utf8',str(ROOT/'audit.py'),
                               '--windows-purge',token],cwd=ROOT,timeout=180,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except (OSError,subprocess.TimeoutExpired):
        return Result('Incomplete','Check could not finish · try Purge-Audit.cmd')
    result = latest(directory)
    if result.token!=token or (result.status=='Passed' and proc.returncode!=0):
        return Result('Incomplete','No matching result · try Purge-Audit.cmd')
    return result


def display(app,result):
    import tkinter as tk
    from tkinter import ttk
    import desktop as ui
    box = tk.Toplevel(app.w)
    box.title('Berserk Studios  /  Windows purge check')
    box.transient(app.w)
    box.geometry('760x460')
    box.bind('<Escape>',lambda _:box.destroy())
    ttk.Label(box,text=result.message).pack(anchor='w',padx=14,pady=12)
    ttk.Label(box,text='Disposable test files only. This check does not approve real files for deletion.').pack(anchor='w',padx=14)
    ttk.Button(box,text='Close',command=box.destroy).pack(side='bottom',anchor='e',padx=14,pady=10)
    body = ttk.Frame(box)
    body.pack(fill='both',expand=True,padx=14,pady=10)
    text = tk.Text(body,wrap='word',bg=ui.PANEL,fg=ui.TEXT,relief='flat',padx=8,pady=6)
    scroll = ttk.Scrollbar(body,command=text.yview)
    scroll.pack(side='right',fill='y')
    text.configure(yscrollcommand=scroll.set)
    text.pack(fill='both',expand=True)
    text.insert('end',result.report or 'Run the Windows check again to generate a report.')
    text.configure(state='disabled')
    box.grab_set()
