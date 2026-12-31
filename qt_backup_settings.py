"""Local picker hints and historical observations. Never used to authorize recovery."""
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import QSettings

import launcher


def settings():
    return QSettings(str(launcher.marker().parent/'backup-dashboard.ini'), QSettings.IniFormat)


def remember(key, path):
    store = settings()
    store.setValue(key, str(path))
    store.sync()
    return store.status() == QSettings.NoError


def initial(key):
    return settings().value(key, '', type=str)


def history_key(index):
    return 'checks/'+sha256(str(index).encode('utf-8', 'surrogatepass')).hexdigest()


def record(report, store):
    stamp = report.observed.strftime('%Y-%m-%d %H:%M:%S UTC')
    for snapshot in report.snapshots:
        if snapshot.integrity == 'Unchecked':
            continue
        key = history_key(snapshot.index)
        entry = f'{stamp} · {snapshot.integrity}'
        prior = store.value(key, [], type=list)
        if prior[:1] != [entry]:
            store.setValue(key, [entry, *prior[:4]])
    store.sync()
    return store.status() == QSettings.NoError
