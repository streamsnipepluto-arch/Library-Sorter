"""Local path and project evidence. Never load or execute a user's assets."""
from pathlib import Path
import re

import creative

# A single match protects the entire duplicate group, regardless of its size.
_TREES = {
    'Audio library': {'image-line','image line','fl studio','fl cloud sounds','presets',
        'plugin database','plugin presets','vstplugins','vst3','sample libraries','sample packs',
        'samples','ableton','native instruments','kontakt','daw projects','soundfonts'},
    'Game data': {'saved games','my games','savegames','steamapps','userdata','kvstore',
        'gamedata','gamesaves','xboxgames','riot games','game saves','minecraft','battle.net'},
    'Application data': {'program files','program files (x86)','programdata','appdata',
        'windows','windowsapps','application support','local storage','indexeddb','plugins',
        'extensions','preferences','app data','configs','plug-ins'},
    'Website assets': {'shopify','themes','website','websites','htdocs','wwwroot','assets',
        'snippets','public_html','web assets','static','wp-content'},
    'Repository': {'.git','.hg','.svn','node_modules','.venv','__pycache__','.idea',
        'site-packages','vendor','github','repositories'},
    'Project resources': (creative.RESOURCES - {'dcim'}) | {'source media','linked assets','project files'},
}
_FOLDERS = {name:reason for reason,names in _TREES.items() for name in names}
_MARKERS = {'.git','.hg','.svn','.gitignore','package.json','pyproject.toml','cargo.toml',
    'go.mod','pom.xml','build.gradle','composer.json','cmakelists.txt','requirements.txt',
    'index.html','index.htm','index.php','theme.liquid','wp-config.php',
    'project.godot','projectsettings','pubspec.yaml','setup.py','package-lock.json'}
_EXTENSIONS = {
    'Audio resource': 'fst flgsynth moe env flp als rpp fxp fxb nki nkm sf2 sfz vstpreset adg adv alc aup3 sesx kontakt',
    'Application resource': 'ini cfg conf config reg dll sys dat db db3 sqlite sqlite3 sav save pak vdf bin manifest lock plist xml json yaml yml toml log lnk pdb asi rpf',
    'Website asset': 'liquid html htm css scss less php jsx tsx vue svelte woff woff2',
    'Source code': 'py pyw js ts cpp c h cs java rs go sh bat ps1 cmd sln csproj',
}
_TYPES = {ext:reason for reason,extensions in _EXTENSIONS.items() for ext in extensions.split()}
_MARKER_TYPES = set('flp als rpp aup3 sesx sln csproj uproject liquid vst3 flgsynth fst sfz'.split())
_PERSONAL = {'documents','desktop','downloads','music','videos','pictures'}
_LOOSE = set(('pdf doc docx odt rtf txt xls xlsx ods ppt pptx odp csv epub '
              'zip rar tar gz bz2 xz 7z tgz tbz2 txz mp3 mp4 mov m4v mkv webm avi '
              'jpg jpeg png gif webp tif tiff bmp heic avif').split())
_MEDIA = set(creative.MEDIA) | {'svg','psd','exr','ico','jfif','jxl'}
_INSTALLERS = {'exe','msi','msix','msixbundle','appx','appxbundle'}


def folder_reason(folder):
    for part in reversed(folder.parts):
        name = part.casefold()
        if name in _FOLDERS:
            return _FOLDERS[name]
        if re.match(r'^battlefield(?:[ _-]|$)',name):
            return 'Game data'
        if 'shopify theme' in name or name.endswith(('.app','.vst3','.bundle')):
            return 'Application or theme'
    return ''


def boundary(entries):
    for entry in entries:
        if entry.name.casefold() in _MARKERS or entry.suffix[1:].casefold() in _MARKER_TYPES:
            return 'Application or project marker'
    return ''


def file_reason(path):
    return folder_reason(path.parent) or _TYPES.get(path.suffix[1:].casefold(),'') or (
        'Project file' if path.suffix[1:].casefold() in creative.PROJECT else '')


def automatic_reason(path):
    """Only known standalone types qualify. Nested media can be linked by relative path."""
    reason = file_reason(path)
    if reason:
        return reason
    ext = path.suffix[1:].casefold()
    if ext in _INSTALLERS and path.parent.name.casefold()=='downloads':
        return ''
    if ext in _MEDIA and path.parent.name.casefold() not in _PERSONAL:
        return 'Nested media'
    if ext not in _LOOSE:
        return 'Unrecognized or dependent file type'
    return ''


def live_reason(folder, cache=None):
    """Call after verifying parent safety. Never reuse a preview cache during execution."""
    reason = folder_reason(folder)
    if reason:
        return reason
    home = Path.home()
    for parent in (folder,*folder.parents):
        if parent==home or parent==Path(parent.anchor):
            break
        if cache is not None and parent in cache:
            reason = cache[parent]
        else:
            reason = boundary(parent.iterdir())
            if cache is not None:
                cache[parent] = reason
        if reason:
            return reason
    return ''
