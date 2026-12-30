"""Session-only task monitor. Tk state is owned exclusively by the main thread."""
from collections import deque
from dataclasses import dataclass, field
import threading
import time
import tkinter as tk
from tkinter import ttk


class ScanControl:
    """Event-compatible cancellation with a cooperative pause at scan checkpoints."""
    def __init__(self):
        self.stop = threading.Event()
        self.pause_generation = 0
        self.go = threading.Event()
        self.go.set()
        self.waiting = threading.Event()
        self.pacer = None
        self.gate = None

    def set(self):
        self.stop.set()
        self.go.set()

    def is_set(self):
        while not self.stop.is_set():
            if not self.go.is_set():
                self.waiting.set()
                self.go.wait()
                self.waiting.clear()
                continue
            if self.gate:
                self.gate.check(self.interrupted,self.stop.wait)
                if not self.go.is_set(): continue
            break
        if self.pacer and not self.stop.is_set(): self.pacer.step()
        return self.stop.is_set()

    def interrupted(self):
        return self.stop.is_set() or not self.go.is_set()

    def toggle(self):
        if not self.stop.is_set():
            if self.go.is_set():
                self.pause_generation += 1
                self.go.clear()
            else:
                self.go.set()


@dataclass
class Job:
    name: str
    cancel: object = None
    pause: object = None
    control: object = None
    detail: str = 'Preparing…'
    started: float = field(default_factory=time.monotonic)
    stopping: bool = False

    def state(self):
        if self.stopping:
            return 'Stopping'
        if self.control and not self.control.go.is_set():
            if getattr(self.control, 'waiting', None) and self.control.waiting.is_set():
                return 'Paused'
            return 'Pause requested'
        return 'Running'

    def elapsed(self):
        seconds = int(time.monotonic() - self.started)
        return f'{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}'


class Manager:
    def __init__(self, app, head):
        self.app = app
        self.jobs = {}
        self.history = deque(maxlen=8)
        self.hidden = None
        self.window = None
        self.button = ttk.Button(head, text='Operations', command=self.open)
        self.button.pack(side='right', padx=6)
        app.w.bind('<Control-j>', lambda _: self.open(), add='+')

    def start(self, key, name, **options):
        if key in self.jobs:
            raise RuntimeError('Operation already running')
        self.jobs[key] = Job(name, **options)
        self.render()

    def progress(self, key, text):
        if key in self.jobs:
            self.jobs[key].detail = str(text)

    def finish(self, key, outcome, detail=''):
        job = self.jobs.pop(key, None)
        if job:
            self.history.appendleft((job.name, outcome, job.elapsed(), str(detail)))
            self.render()

    def blocked(self):
        if 'analysis' not in self.jobs:
            return False
        self.app.status.set('Finish or cancel the background analysis in Operations before changing files or rebuilding the index.')
        return True

    def hide_review(self, view):
        view.w.grab_release()
        view.w.withdraw()
        if getattr(view, 'parent', None):
            view.parent.withdraw()
        self.hidden = view
        self.render()

    def restore(self):
        if self.app.busy:
            self.app.status.set('Wait for the workspace operation to finish before reopening the review.')
            return
        if not self.hidden or self.app.w.grab_current() is not None:
            return
        view, self.hidden = self.hidden, None
        self.close()
        if getattr(view, 'parent', None):
            view.parent.deiconify()
        view.w.deiconify()
        view.w.lift()
        view.w.grab_set()
        self.render()

    def review(self, factory):
        if self.hidden:
            self.restore()
        elif 'analysis' not in self.jobs:
            factory()

    def close(self):
        if self.window:
            self.window.destroy()
            self.window = None

    def open(self):
        if self.app.w.grab_current() is not None:
            return
        if self.window:
            self.window.lift()
            return
        w = self.window = tk.Toplevel(self.app.w)
        w.title('Berserk Studios  /  Operations')
        w.transient(self.app.w)
        w.geometry('650x500')
        w.minsize(550, 370)
        w.protocol('WM_DELETE_WINDOW', self.close)
        w.bind('<Escape>', lambda _: self.close())
        head = ttk.Frame(w)
        head.pack(fill='x', padx=20, pady=(14, 8))
        ttk.Label(head, text='Operations', font=('Segoe UI', -23, 'bold')).pack(side='left')
        ttk.Button(head, text='Hide', command=self.close).pack(side='right')
        ttk.Label(w, text='Keep Library Sorter open. Hiding this panel leaves jobs running.').pack(anchor='w', padx=20)
        self.body = ttk.Frame(w)
        self.body.pack(fill='x', padx=20, pady=10)
        ttk.Label(w, text='RECENT  /  THIS SESSION', font=('Segoe UI', -11, 'bold')).pack(anchor='w', padx=20)
        recent = ttk.Frame(w)
        recent.pack(fill='both', expand=True, padx=20, pady=(6, 16))
        self.log = tk.Text(recent, height=6, wrap='word', padx=12, pady=8, relief='flat', font=('Segoe UI', -13))
        scroll = ttk.Scrollbar(recent, command=self.log.yview)
        scroll.pack(side='right', fill='y')
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(fill='both', expand=True)
        self.render()

    def render(self):
        self.button.configure(text=f'Operations  ·  {len(self.jobs)} active' if self.jobs else
                              'Operations  ·  Review' if self.hidden else 'Operations')
        self.labels = {}
        if not self.window:
            return
        for child in self.body.winfo_children():
            child.destroy()
        for key, job in self.jobs.items():
            row = ttk.Frame(self.body)
            row.pack(fill='x', pady=(6, 2))
            title = ttk.Label(row, font=('Segoe UI', -14, 'bold'))
            title.pack(side='left')
            def stop(j=job):
                j.stopping = True
                j.cancel()
                self.render()
            def pause(j=job):
                j.pause()
                self.render()
            if job.cancel and not job.stopping:
                ttk.Button(row, text='Stop and save' if key=='main' and job.pause else 'Cancel', command=stop).pack(side='right')
                if job.pause:
                    ttk.Button(row, text='Pause' if job.control.go.is_set() else 'Resume', command=pause).pack(side='right', padx=5)
            detail = ttk.Label(self.body, wraplength=495)
            detail.pack(anchor='w', pady=(0, 6))
            self.labels[key] = title, detail
        if not self.jobs:
            ttk.Label(self.body, text='No active operations').pack(anchor='w', pady=8)
        if self.hidden:
            ttk.Button(self.body, text='Return to scan' if 'analysis' in self.jobs else 'Open review',
                       style='Accent.TButton', command=self.restore).pack(anchor='w', pady=5)
        self.log.configure(state='normal')
        self.log.delete('1.0', 'end')
        for name, outcome, elapsed, detail in self.history:
            self.log.insert('end', f'{name}   /   {outcome}   /   {elapsed}\n{detail[:240]}\n\n')
        if not self.history:
            self.log.insert('end', 'Finished operations will appear here.')
        self.log.configure(state='disabled')
        self.tick()

    def tick(self):
        if 'analysis' in self.jobs and self.hidden:
            job = self.jobs['analysis']
            self.button.configure(text=f'Operations  ·  {job.state()}  {job.elapsed()}')
        if self.window:
            for key, (title, detail) in self.labels.items():
                job = self.jobs[key]
                title.configure(text=f'{job.name}   ·   {job.state()}   ·   {job.elapsed()}')
                detail.configure(text=job.detail[:240])
