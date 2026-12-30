"""Rank distinct short, source-ordered excerpts of a saved transcript."""
from bisect import bisect_right
from dataclasses import dataclass
import re

import cut_story as story


@dataclass(frozen=True)
class Draft:
    lines: tuple
    title: str
    hook: str
    duration: int
    score: int


def opening(section,text):
    if section.role==story.QA: return 'Question',10
    if section.role==story.RESULT: return 'Reveal',9
    if re.search(r'\b(mistake|failed|never|secret|trick|surpris\w*|wrong|hardest|problem)\b',text,re.I):
        return 'Challenge',9
    if section.role==story.DEMO: return 'How-to',8
    if section.role==story.EXPLAIN: return 'Insight',6
    if section.role==story.SETUP: return 'Goal',5
    if text.endswith('?'): return 'Question',6
    return 'Excerpt',2


def propose(record,seconds=30,count=2):
    if seconds not in (15,30,60,90) or type(count)!=int or not 1<=count<=10:
        raise ValueError('Choose 1–10 shorts and a supported duration.')
    budget = seconds*1000
    groups = story.propose(record,chronological=True)
    windows = []
    for i,group in enumerate(groups):
        if not group.include or group.role==story.CLOSE: continue
        first = record.cues[group.lines[0]][2].strip()
        kind,score = opening(group,first)
        if re.match(r'^(and|then|so|but|because|next)\b',first,re.I): score -= 2
        duration = 0
        lines = []
        for j in range(i,min(len(groups),i+32)):
            other = groups[j]
            if not other.include or other.role==story.CLOSE: break
            if j>i:
                prev = record.cues[lines[-1]]
                if (other.role in (story.OPEN,story.QA) or
                        record.cues[other.lines[0]][0]-prev[1]>5000): break
            if duration+other.duration>budget: break
            duration += other.duration
            lines.extend(other.lines)
            if duration>=3000:
                finish = record.cues[lines[-1]][2].rstrip()
                rank = score+round(5*duration/budget)+int(finish.endswith(('.','!','。','！')))
                if other.role==story.RESULT and j>i: rank += 5
                if j>i and other.role in (story.EXPLAIN,story.DEMO): rank += 2
                if group.role==story.OPEN and i==j: continue
                title = ' '.join(first.split())[:68]
                windows.append(Draft(tuple(lines),title,kind,duration,rank))
            if other.role==story.RESULT: break
    # Weighted interval scheduling keeps a strong long candidate from crowding
    # out two better, disjoint moments. Distinct lines are never recycled.
    windows.sort(key=lambda d:d.lines[-1])
    ends = [w.lines[-1] for w in windows]
    previous = [bisect_right(ends,w.lines[0]-1) for w in windows]
    best = [(0,())]*(len(windows)+1)
    for _ in range(count):
        layer = [(0,())]
        for index,w in enumerate(windows):
            value,picks = best[previous[index]]
            rating = value+w.score
            layer.append((rating,picks+(index,)) if rating>layer[-1][0] else layer[-1])
        best = layer
    picks = [windows[i] for i in best[-1][1]]
    return sorted(picks,key=lambda d:-d.score)
