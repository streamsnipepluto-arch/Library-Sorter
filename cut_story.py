"""Local, explainable story proposals built only from recorded caption IDs."""
from collections import Counter
from dataclasses import dataclass
import re
import unicodedata

OPEN = 'Opening'
SETUP = 'Setup'
EXPLAIN = 'Explanation'
DEMO = 'Demonstration'
QA = 'Q&A'
RESULT = 'Result'
CLOSE = 'Closing'
OTHER = 'Dialogue'
ORDER = {OPEN:0,SETUP:1,EXPLAIN:2,DEMO:2,QA:2,OTHER:2,RESULT:3,CLOSE:4}

PATTERNS = [
    (CLOSE,r'\b(thanks for (watching|joining)|thank you for (watching|joining)|see you (next time|in the next)|that.s (all for|it for)|like and subscribe|until next time)\b'),
    (OPEN,r'^(hello everyone|hey (everyone|guys|everybody)|welcome (back|to)|today (we|i)|in this video|have you ever wondered)\b'),
    (RESULT,r'\b(final (result|look|reveal|product)|finished (piece|helmet|build|product)|here.s how it turned out|here is how it turned out|end result|it.s done|we.re done|turned out|before and after)\b'),
    (SETUP,r'\b(our goal|the goal|the problem|the challenge|we need to|we wanted to|the plan is|before we (start|begin)|materials we need)\b'),
    (DEMO,r'\b(first step|step (one|two|three|four|[0-9]+)|let.s (start|make|build|try|take|mix)|watch (how|this)|i.ll show|let me show|start by|mix|pour|sand|paint|sculpt|print|cast|assemble|cut out|drill|apply)\b|^(first|next|then|now we|after that|finally)\b'),
    (EXPLAIN,r'\b(because|the reason|which means|this means|that.s why|so that|works by|we use|this is how)\b')
]
RULES = [(role,re.compile(expr)) for role,expr in PATTERNS]
SLATE = re.compile(r'(?:cut|rolling|action|camera rolling|sound speed|mark it|take (?:one|two|three|four|five|\d+)|mic check|testing (?:one two|1 2)(?: three| 3)?|um+|uh+|erm+)')
STOP = set('into from about there what where when your have this that with these those just some them then they were going today will here would like really which first'.split())


@dataclass(frozen=True)
class Section:
    lines: tuple
    role: str
    duration: int
    reason: str
    include: bool


def normalize(text):
    return ' '.join(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',text).casefold()))


def role_for(text):
    text = text.strip().casefold()
    for role,pattern in RULES:
        if pattern.search(text): return role
    return OTHER


def groups(record):
    """Keep nearby sentence continuations and a direct reply together."""
    cues = record.cues
    def sentence(i):
        start = i
        while i+1<len(cues):
            a,b,text = cues[i]
            next_a,next_b,following = cues[i+1]
            if (text.rstrip().endswith(('.','!','?','。','！','？')) or next_a-b>900
                    or next_b-cues[start][0]>15000 or record.speakers[i]!=record.speakers[i+1]
                    or SLATE.fullmatch(normalize(text)) or SLATE.fullmatch(normalize(following))):
                break
            i += 1
        return i
    i = 0
    while i<len(cues):
        end = sentence(i)
        question = cues[end][2].rstrip().endswith(('?','？'))
        paired = False
        if question and end+1<len(cues):
            a,_,reply = cues[end+1]
            if (a-cues[end][1]<=3500 and not reply.rstrip().endswith(('?','？'))
                    and not SLATE.fullmatch(normalize(reply))
                    and role_for(reply) not in (OPEN,CLOSE)):
                end = sentence(end+1)
                paired = True
        yield tuple(range(i,end+1)),paired
        i = end+1


def propose(record,limit=0,chronological=False):
    """Limit is in seconds of edited dialogue. Zero keeps all eligible sections."""
    if type(limit)!=int or limit<0: raise ValueError('Use a nonnegative time limit.')
    seen = set()
    frequency = Counter()
    rows = []
    for lines,paired in groups(record):
        text = ' '.join(record.cues[i][2] for i in lines)
        duration = sum(record.cues[i][1]-record.cues[i][0] for i in lines)
        key = normalize(text)
        tokens = {word for word in key.split() if len(word)>3 and word not in STOP}
        voice = tuple(record.speakers[i] for i in lines)
        role = QA if paired else role_for(text)
        reason = ''
        if SLATE.fullmatch(key): reason = 'Possible slate or filler'
        elif len(key.split())>=4 and (voice,key) in seen: reason = 'Repeated wording'
        elif text.rstrip().endswith(('?','？')) and role!=OPEN: reason = 'Check for a reply'
        if not reason: frequency.update(tokens)
        seen.add((voice,key))
        rows.append((lines,role,duration,tokens,reason))
    def score(row):
        lines,role,duration,tokens,_ = row
        relevance = sum(min(4,frequency[t]-1) for t in tokens)
        return (min(12,relevance)+min(6,len(tokens)), -lines[0])
    # Prioritize an opening, substantive material and a payoff before filling gaps.
    ranked = sorted((r for r in rows if not r[-1]),key=score,reverse=True)
    selected = set()
    remaining = limit*1000
    def add(row):
        nonlocal remaining
        if row[0] in selected or (limit and row[2]>remaining): return False
        selected.add(row[0])
        remaining -= row[2]
        return True
    if limit:
        for roles in ((DEMO,EXPLAIN,QA),(OPEN,),(RESULT,),(CLOSE,),(SETUP,),(DEMO,),(EXPLAIN,QA)):
            for row in ranked:
                if row[1] in roles and add(row): break
    for row in ranked: add(row)
    if not chronological: rows.sort(key=lambda r:ORDER[r[1]])
    return [Section(lines,role,duration,reason or ('Over limit' if lines not in selected else
                    'Question and reply' if role==QA else 'Linked captions' if len(lines)>1 else
                    'Source order' if role==OTHER else 'Wording'),lines in selected)
            for lines,role,duration,_,reason in rows]


def flatten(sections,chosen):
    return [line for section in sections if section.lines in chosen for line in section.lines]
