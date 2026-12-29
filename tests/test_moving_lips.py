import unittest

try:
    import numpy as np
    from studio import moving_lips
except ImportError:
    np = None


@unittest.skipIf(np is None, "numpy is only in the presenter environments")
class MovingLipsTests(unittest.TestCase):
    def test_pause_rests_and_speech_stays(self):
        gains = moving_lips.rest_gains([.1] * 20 + [.0002] * 25 + [.1] * 20)
        self.assertTrue((gains[:20] == 1).all() and (gains[45:] == 1).all())
        self.assertEqual(gains[32], 0)
        self.assertLess(abs(np.diff(gains)).max(), 0.35)

    def test_noisy_room_still_finds_the_pause(self):
        gains = moving_lips.rest_gains([.1] * 20 + [.003] * 25 + [.1] * 20)
        self.assertEqual(gains[32], 0)

    def test_short_gap_is_kept(self):
        self.assertTrue((moving_lips.rest_gains([.1] * 20 + [.0002] * 4 + [.1] * 20) == 1).all())

    def test_smoothing_keeps_length_and_steady_values(self):
        self.assertTrue(np.allclose(moving_lips.smooth(np.full((9, 4), 7.0)), 7))


if __name__ == "__main__":
    unittest.main()
