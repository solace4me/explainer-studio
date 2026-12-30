import random
import unittest

from studio import blinks

try:
    import numpy as np
except ImportError:
    np = None


def tool_schedule(frames, blink, waits):
    """The talking photo tool's own rule for a list of waits."""
    index, limit, at, turn = [0] * frames, frames - max(waits[-1], blink), waits[0], 1
    while at < limit:
        index[at:at + blink] = range(blink)
        at += blink + waits[turn % len(waits)]
        turn += 1
    return index


class BlinkTests(unittest.TestCase):
    @unittest.skipIf(np is None, "numpy is only in the presenter environments")
    def test_the_tool_plays_the_eyelids_from_the_first_frame(self):
        shape = np.outer([0, 0, 0, 0, 0, .19, .99, 1, .63, .33, .2, .14, .1, .1, .07], np.ones(63))
        for frames in range(60, 900, 21):
            levels = [random.Random(frames * 1000 + i).random() for i in range(frames)]
            found = blinks.starts(levels)
            lids = blinks.track(found, frames, shape)
            index = tool_schedule(frames, len(lids), [0])
            self.assertEqual(index, [*range(len(lids)), *[0] * (frames - len(lids))])
            for start in found:
                self.assertGreater(lids[start + blinks.CLOSED, 0], 0.9)
                self.assertEqual((lids[start, 0], lids[start + 2 * blinks.LENGTH - 5, 0]), (0, 0))

    def test_eyes_close_over_several_frames_and_open_more_slowly(self):
        seen = [blinks.openness(blinks.SHUT + i / blinks.FPS) for i in range(-4, 12)]
        self.assertLess(max(a - b for a, b in zip(seen, seen[1:])), 0.5)  # the old blink fell by 0.7 in one frame
        closing, opening = sum(.1 < x < .95 for x in seen[:4]), sum(.1 < x < .95 for x in seen[5:])
        self.assertGreater(opening, closing)

    def test_blinks_prefer_a_pause(self):
        levels = [100.0] * 133
        levels[42:48] = [0.0] * 6
        self.assertIn(blinks.starts(levels)[0] + blinks.CLOSED, range(42, 48))


if __name__ == "__main__":
    unittest.main()
