"""Controlled local quality comparisons, including abstention and reject protection."""
from dataclasses import replace
import random
import unittest

from photo_quality import measure,recommend


def chart(blur_x=0,blur_y=0):
    def ramp(x,r):
        return sum(1 for i in range(-r,r+1) if (x+i)%24<12)/(2*r+1)
    return bytes(round(30+90*ramp(x,blur_x)+90*ramp(y,blur_y)) for y in range(96) for x in range(96))


class QualityTests(unittest.TestCase):
    def test_focus_and_directional_softness(self):
        sharp = measure(chart(),96,96)
        soft = measure(chart(3,3),96,96)
        motion = measure(chart(3),96,96)
        self.assertGreater(sharp.sharpness,soft.sharpness)
        self.assertFalse(sharp.directional)
        self.assertFalse(soft.directional)
        self.assertTrue(motion.directional)
        self.assertIn('Possible motion blur',motion.summary())
        self.assertEqual(recommend([dict(quality=soft),dict(quality=sharp)])[0],1)

    def test_exposure_and_clipping(self):
        dark = measure(bytes([4])*576,24,24)
        bright = measure(bytes([251])*576,24,24)
        self.assertEqual((dark.exposure,dark.shadows,dark.highlights),('Dark',1,0))
        self.assertEqual((bright.exposure,bright.shadows,bright.highlights),('Bright',0,1))
        mixed = measure(bytes([3,75,145,252])*144,24,24)
        self.assertEqual((mixed.shadows,mixed.highlights),(.25,.25))
        sharp = measure(chart(),96,96)
        which,why = recommend([dict(quality=sharp),dict(quality=replace(sharp,highlights=.25))])
        self.assertEqual(which,0)
        self.assertIn('near-white',why)

    def test_unreliable_evidence(self):
        self.assertIsNone(measure(b'',96,96))
        self.assertIsNone(measure(bytes(400),20,20))
        rng = random.Random(42)
        noise = measure(bytes(rng.randrange(30,200) for _ in range(96*96)),96,96)
        blank = measure(bytes([100])*576,24,24)
        sharp = measure(chart(),96,96)
        for weak in (blank,noise,None,sharp,replace(sharp,sharpness=sharp.sharpness-4)):
            self.assertIsNone(recommend([dict(quality=sharp),dict(quality=weak)])[0])

    def test_rejected_frames_never_suggested(self):
        sharp = measure(chart(),96,96)
        entries = [dict(quality=sharp,flag='Reject'),dict(quality=replace(sharp,sharpness=60),flag='Pick')]
        before = [r.copy() for r in entries]
        self.assertIsNone(recommend(entries)[0])
        self.assertEqual(recommend(entries+[dict(quality=replace(sharp,sharpness=33))])[0],1)
        self.assertEqual(entries,before)
