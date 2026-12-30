"""Explainable short-form editing suggestions over intact dialogue groups."""
from dataclasses import dataclass,replace
import re

import cut_shorts
import cut_story as story


@dataclass(frozen=True)
class Beat:
    lines: tuple
    text: str
    role: str
    hook: str
    duration: int
    words: int
    reason: str
    priority: int


def analyze(record,draft):
    chosen = set(draft.lines)
    groups = [s for s in story.propose(record,chronological=True) if chosen.intersection(s.lines)]
    if tuple(i for s in groups for i in s.lines)!=draft.lines:
        raise ValueError('Rebuild shorts to keep linked captions together.')
    beats = []
    seen = []
    for i,s in enumerate(groups):
        text = ' '.join(record.cues[j][2].strip() for j in s.lines)
        hook,strength = cut_shorts.opening(s,record.cues[s.lines[0]][2].strip())
        tokens = story.normalize(text).split()
        words = len(tokens)
        terms = {t for t in tokens if len(t)>3 and t not in story.STOP}
        voice = tuple(record.speakers[j] for j in s.lines)
        sensitive = bool(re.search(r"\d|\b(no|not|never|without|except|avoid|must|warning|only|don.t|can.t|won.t)\b",text,re.I))
        repeated = not sensitive and len(terms)>=3 and any(
            voice==speaker and len(terms&old)>=.75*len(terms|old) for old,speaker in seen)
        if not sensitive: seen.append((terms,voice))
        priority = 0
        reason = 'Context'
        if s.role==story.QA: reason = 'Question and reply'
        elif s.role==story.RESULT: reason = 'Payoff'
        elif i==len(groups)-1: reason = 'Ending'
        elif i==0 and strength>=8: reason = 'Strong opening'
        elif not sensitive and s.role==story.OPEN and re.match(r'^(hello|hey|welcome|in this video)',text,re.I):
            reason,priority = 'Intro before action',3
        elif i==0: reason = 'Check the opening'
        elif s.role in (story.DEMO,story.EXPLAIN): reason = 'Step or explanation'
        elif repeated: reason,priority = 'Similar wording',2
        elif not sensitive and s.role==story.OTHER and s.duration>=3000 and words*60000<95*s.duration:
            reason,priority = 'Slow passage',1
        if words*60000>225*s.duration: reason += ' · fast'
        beats.append(Beat(s.lines,text,s.role,hook,s.duration,words,reason,priority))
    return beats


def suggest(beats,tight=False):
    keep = set(range(len(beats)))
    total = sum(b.duration for b in beats)
    floor = max(3000,total*(.55 if tight else .7))
    for i in sorted(keep,key=lambda j:-beats[j].priority):
        b = beats[i]
        if b.priority<(1 if tight else 2) or total-b.duration<floor: continue
        trial = sorted(keep-{i})
        first = beats[trial[0]]
        if first.lines[0]!=beats[0].lines[0] and (
            first.role in (story.RESULT,story.EXPLAIN) or
            re.match(r'^(then|and|because|so|next|but|after that)\b',first.text,re.I)):
            continue
        keep.remove(i)
        total -= b.duration
    return keep


def summary(beats,keep):
    elapsed = words = 0
    hook = payoff = None
    for i,b in enumerate(beats):
        if i not in keep: continue
        if hook is None and b.hook in ('Question','Reveal','Challenge','How-to'): hook = elapsed
        if payoff is None and b.role==story.RESULT: payoff = elapsed
        words += b.words
        elapsed += b.duration
    return elapsed,round(words*60000/elapsed) if elapsed else 0,hook,payoff


def revised(draft,beats,keep):
    duration = summary(beats,keep)[0]
    if duration<3000: raise ValueError('Keep at least three seconds.')
    first = beats[min(keep)]
    return replace(draft,lines=tuple(j for i,b in enumerate(beats) if i in keep for j in b.lines),
                   title=' '.join(first.text.split())[:68],hook=first.hook,duration=duration)
