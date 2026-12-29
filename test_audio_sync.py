"""Known recording start differences and ambiguous audio."""
import unittest
import numpy as np
from audio_sync import estimate,RATE


class SyncTests(unittest.TestCase):
    def test_signed_lags_gain_polarity_and_noise(self):
        rng = np.random.default_rng(431)
        a = rng.normal(0,4000,5*RATE)
        b = -.5*a[1500:]+rng.normal(0,600,len(a)-1500)
        self.assertEqual(estimate(a,b)['offset'],-375)
        self.assertEqual(estimate(b,a)['offset'],375)
        self.assertEqual(estimate(a,a)['offset'],0)

    def test_ambiguous(self):
        rng = np.random.default_rng(31)
        a = rng.normal(0,4000,4*RATE)
        repeated = np.tile(a[:RATE],4)
        for pair in [(a,np.zeros_like(a)),(a,a[::-1]),(repeated,repeated),(a,a[:RATE])]:
            with self.assertRaises(ValueError):
                estimate(*pair)
