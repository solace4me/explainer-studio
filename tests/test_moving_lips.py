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

    def test_first_lips_are_used_only_while_they_are_closed(self):
        points = np.zeros((3, 478, 2))
        points[:, 152, 1] = 300  # chin, with the forehead at 0
        points[:, 13, 1] = 200
        points[:, 14, 1] = [200.5, 205, 215]  # closed, almost open, open
        share = moving_lips.closed_share(points)
        self.assertEqual((share[0], share[2]), (1, 0))
        self.assertTrue(0 < share[1] < 1)


if __name__ == "__main__":
    unittest.main()
