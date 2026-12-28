"""Conservative routing for loose files in a Downloads or Desktop source."""
import re
import time

import phone

MODE='Cleanup'
RES='08_Resources/'
ARCHIVES=set('zip 7z rar tar tgz tbz2 txz gz bz2 xz'.split())
INSTALLERS=set('msi msix msixbundle appx appxbundle exe'.split())
FONTS=set('otf ttf woff woff2'.split())
EXTRA=ARCHIVES|INSTALLERS|FONTS
PARTIAL=('.crdownload','.part','.partial','.download','.tmp')
QUIET_SECONDS=300


def individual(row):
    return row.pipeline==MODE and row.src.suffix[1:].lower() in INSTALLERS


def pending(path,sig):
    if time.time_ns()-sig[3]<QUIET_SECONDS*10**9:
        return 'Modified in the last five minutes or future-dated. Run Cleanup later.'
    if any(path.with_name(path.name+suffix).exists() for suffix in PARTIAL):
        return 'Download companion still present. Run Cleanup after it finishes.'
    return ''


def suggest(path,base,fs):
    ext=path.suffix[1:].lower()
    stem=path.stem.casefold()
    if stem.endswith(PARTIAL) or re.search(r'\.(?:exe|msi|scr|bat|cmd|ps1|lnk)$',stem):
        return '', 'Unusual double extension · review manually'
    if re.search(r'\b(?:ssn|pin|secrets?|credentials?|private|payroll|banking|tax(?:es)?|w 9|credit card|account statement)\b',
                 re.sub('[^a-z0-9]+',' ',stem)):
        return '', 'Potentially sensitive name · review manually'
    if ext in INSTALLERS:
        if ext=='exe' and not re.search(r'(?:setup|installer|install)(?:[^a-z]|$)',stem):
            return '', 'Unknown executable · review manually'
        return RES+'10_Software Installers','Possible installer · check individually after verifying its source'
    if ext in ARCHIVES:
        if re.search(r'(?:^|[._ -])part[ _-]?\d+$',stem):
            return '', 'Possible split archive · keep all parts together'
        return RES+'12_Archives','Archive · kept intact'
    if ext in FONTS:
        return RES+'04_Fonts','Font file'
    if ext in fs.DOCS:
        if base[0] or base[1]!='No clear match':
            return base
        if re.search(r'\b(?:homework|assignment|syllabus|quiz|exam|midterm|lecture|lab|hw)\s*\d*\b',
                     re.sub('[^a-z0-9]+',' ',stem)):
            return '', 'Course unclear · assign manually or add a course rule'
        if ext=='epub':
            return RES+'01_Books','E-book'
        if ext in ('xls','xlsx','ods','csv','tsv','numbers'):
            return RES+'14_Spreadsheets','Spreadsheet or table'
        if ext in ('ppt','pptx','odp'):
            return RES+'15_Presentations','Presentation'
        return RES+'13_Documents','General document'
    if phone.category(path)=='Screenshots':
        return '05_Media/03_Screenshots','Screenshot name'
    if phone.category(path)=='Photos' and ext in ('jpg','jpeg','webp','png','gif','avif','bmp'):
        return RES+'09_Reference Images','Loose image'
    if phone.category(path)=='Videos' and re.match(r'screen[ _-]?record(?:ing)?\b',stem.replace('_',' ')):
        return '05_Media/04_Screen Recordings','Screen recording name'
    return base


def route(row,fs):
    try:
        why=pending(row.src,row.sig)
    except OSError:
        why='Cannot verify download state. Check the source and rescan.'
    if why:
        row.hold='Unchecked'
        row.reason=why
        return
    if not row.sig[2]:
        return
    if fs.classify(str(row.src.with_suffix('')))[1].startswith('Sensitive document'):
        row.folder=''
        row.reason='Sensitive filename or folder · review manually'
    elif not row.rule_match:
        row.folder,row.reason=suggest(row.src,(row.folder,row.reason),fs)
    elif individual(row) and row.folder:
        row.reason+=' · verify installer and check individually'
    if row.folder and row.folder not in fs.DIRS:
        row.folder=''
        row.reason='Unknown destination · review manually'


def summary(rows):
    items=[r for r in rows if r.pipeline==MODE]
    if not items:
        return ''
    selected=[r for r in items if r.checked]
    waiting=sum(r.hold=='Unchecked' for r in items)
    return (f'Cleanup · {len(selected)} checked across {len({r.folder for r in selected})} folders'
            f' · {waiting} deferred · {sum(individual(r) and not r.checked for r in items)} installers or apps unchecked')
