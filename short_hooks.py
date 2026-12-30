"""Rank alternative cold opens using only the selected short's recorded material."""
from dataclasses import dataclass
import re

import cut_story
import short_pacing


@dataclass(frozen=True)
class Opening:
    kind: str
    text: str
    duration: int
    lines: tuple
    note: str

    @property
    def name(self):
        return ('Short · '+self.kind+' · '+' '.join(self.text.split()))[:100]


def propose(record,draft):
    beats = short_pacing.analyze(record,draft)
    if not beats: raise ValueError('Choose a short with dialogue.')
    def variant(beat,kind,note):
        tail = tuple(i for i in draft.lines if i not in beat.lines)
        return Opening(kind,beat.text,beat.duration,beat.lines+tail,note)
    original = variant(beats[0],'Current','Keeps the current draft order, including pacing edits.')
    seen = {cut_story.normalize(beats[0].text)}
    ranked = []
    for beat in beats[1:]:
        key = cut_story.normalize(beat.text)
        if not key or key in seen or beat.role in (cut_story.OPEN,cut_story.CLOSE): continue
        if re.match(r'^(and|then|so|because|but|next|after that|which|also|that is why|step \d+)\b',key):
            continue
        if not beat.text.rstrip().endswith(('.','!','?','。','！','？')): continue
        if beat.role==cut_story.QA:
            kind,weight,note = 'Question',10,'Keeps the recorded reply with the question.'
        elif beat.role==cut_story.RESULT:
            kind,weight,note = 'Reveal',9,'Shows the outcome first. Check whether the new ending still works.'
        elif beat.hook=='Challenge' or re.search(r'\b(fail|broke|crack|ruined|risk|costly|impossible)\b',key):
            kind,weight,note = 'Challenge',9,'Leads with a problem. Check that the solution still follows.'
        elif beat.role==cut_story.DEMO:
            kind,weight,note = 'Action',8,'Starts with a demonstration. Check the order of the steps.'
        elif beat.role==cut_story.SETUP:
            kind,weight,note = 'Goal',6,'States the goal first. Check that the setup makes sense.'
        elif beat.role==cut_story.EXPLAIN:
            kind,weight,note = 'Insight',5,'Starts with an explanation. Listen for missing context.'
        else:
            kind,weight,note = 'Statement',3,'Starts with a different line. Check references to earlier dialogue.'
        seen.add(key)
        score = weight + (2 if beat.duration<=3000 else 0) - min(5,beat.duration//5000)
        ranked.append((score,variant(beat,kind,note)))
    ranked.sort(key=lambda pair:-pair[0])
    # Offer different approaches before filling remaining seats with similar ones.
    first = {}
    extras = []
    for _,opening in ranked:
        if opening.kind in first: extras.append(opening)
        else: first[opening.kind] = opening
    return [original]+(list(first.values())+extras)[:5]
