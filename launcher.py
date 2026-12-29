"""Per-user Qt bootstrap and optional, clean fast-forward updates."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
ORIGIN = 'https://github.com/streamsnipepluto-arch/Library-Sorter'
QT = '6.10.3'


def marker():
    return Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'LibrarySorter'/'automatic-updates'


def set_updates(on):
    flag = marker()
    flag.parent.mkdir(parents=True,exist_ok=True)
    if on: flag.touch()
    else: flag.unlink(missing_ok=True)


def update(folder):
    def git(*args):
        return subprocess.run(['git',*args],cwd=folder,env=dict(os.environ,GIT_TERMINAL_PROMPT='0',
            GCM_INTERACTIVE='Never'),capture_output=True,text=True,errors='replace',timeout=45,check=True).stdout.strip()
    if not (folder/'.git').is_dir() or git('branch','--show-current')!='main':
        return 'Skipped update. Use a main branch installation.'
    if git('remote','get-url','origin').removesuffix('.git').casefold()!=ORIGIN.casefold():
        return 'Skipped update. Origin does not match Library Sorter.'
    if git('status','--porcelain','--untracked-files=normal'):
        return 'Skipped update. Preserve your local changes.'
    head = git('rev-parse','HEAD')
    git('fetch','--no-tags','--no-write-fetch-head','--refmap=','origin',
        'refs/heads/main:refs/remotes/origin/main')
    revision = git('rev-parse','refs/remotes/origin/main')
    if head==revision: return 'Up to date.'
    git('merge-base','--is-ancestor',head,revision)
    if git('rev-parse','HEAD')!=head or git('branch','--show-current')!='main' or git('status','--porcelain'):
        return 'Skipped update. Installation changed during download.'
    git('-c','merge.autoStash=false','merge','--ff-only','--no-edit',revision)
    return 'Updated to '+revision[:9]


RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_NAME = 'BerserkStudios.LibrarySorter'


def startup_command():
    python = Path(sys.base_prefix)/'pythonw.exe'
    return subprocess.list2cmdline([str(python),'-I','-B',str(ROOT/'launcher.py'),'--tray'])


def startup_value():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY) as key:
            return winreg.QueryValueEx(key,RUN_NAME)[0]
    except FileNotFoundError:
        return None


def set_startup(enabled):
    import winreg
    current = startup_value()
    command = startup_command()
    if current is not None and current!=command:
        raise ValueError('Another installation owns this sign-in entry. Disable it there first.')
    if enabled:
        if not (Path(sys.base_prefix)/'pythonw.exe').is_file() or len(command)>259:
            raise ValueError('Sign-in needs pythonw.exe and a shorter installation path.')
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,RUN_KEY) as key:
            winreg.SetValueEx(key,RUN_NAME,0,winreg.REG_SZ,command)
    elif current:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key,RUN_NAME)


def main():
    if sys.version_info<(3,10):
        raise SystemExit('Python 3.10 or newer with Tk is required.')
    if '--classic' in sys.argv:
        return subprocess.call([sys.executable,'-I','-B',str(ROOT/'sorter.py')])
    env = ROOT/'.venv'/('studio-'+QT)
    python = env/'Scripts'/'python.exe'
    tray = '--tray' in sys.argv
    if tray:
        # Sign-in never installs packages, runs Git or falls back to Classic.
        python = python.with_name('pythonw.exe')
        if not python.is_file(): return 1
    elif '--desktop' not in sys.argv and '--launch' not in sys.argv and python.is_file() and os.name=='nt':
        # Let Start.cmd exit without leaving a console attached to the tray.
        subprocess.Popen([sys.executable,'-I','-B',str(ROOT/'launcher.py'),'--desktop'],
                         creationflags=subprocess.CREATE_NO_WINDOW)
        return 0
    if '--launch' not in sys.argv:
        marker().parent.mkdir(parents=True,exist_ok=True)
        import msvcrt
        with (marker().parent/'desktop.lock').open('a+b') as lock:
            lock.seek(0)
            try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:
                if not tray: (marker().parent/'show-window').touch()
                return 0
            (marker().parent/'show-window').unlink(missing_ok=True)
            if tray:
                return subprocess.call([str(python),'-I','-B',str(ROOT/'qt_desktop.py'),'--tray'])
            if marker().exists():
                try: print(update(ROOT),flush=True)
                except (OSError,subprocess.SubprocessError) as error:
                    print('Update unavailable. Check Git and GitHub sign-in.',error,flush=True)
            # Reload the launcher after a successful Git update.
            return subprocess.call([sys.executable,'-I','-B',str(ROOT/'launcher.py'),'--launch'])
    check = [str(python),'-I','-c',f'import tkinter,PySide6; assert PySide6.__version__=="{QT}"']
    if not python.exists() or subprocess.call(check)!=0:
        from tkinter import messagebox
        if not messagebox.askyesno('Install the Qt desktop?',
                f'Download PySide6 Essentials {QT} and its dependencies from PyPI into a private environment? '
                'Choose No to open Classic instead.',default='no'):
            return subprocess.call([sys.executable,'-I','-B',str(ROOT/'sorter.py')])
        subprocess.check_call([sys.executable,'-I','-m','venv',str(env)])
        subprocess.check_call([str(python),'-I','-m','pip','install','--only-binary=:all:',
                               'PySide6-Essentials=='+QT])
        subprocess.check_call(check)
    return subprocess.call([str(python),'-I','-B',str(ROOT/'qt_desktop.py')])


if __name__=='__main__':
    if '--desktop' in sys.argv:
        try: result = main()
        except (OSError,subprocess.SubprocessError): result = 1
        if result:
            from tkinter import messagebox
            messagebox.showerror('Library Sorter','Qt could not start or closed unexpectedly. Run launcher.py --desktop from a terminal for details.')
        sys.exit(result)
    sys.exit(main())
