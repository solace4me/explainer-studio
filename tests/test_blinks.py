import random
import unittest

from studio import blinks


def tool_schedule(frames, blink, waits):
    """The talking photo tool's own rule for a list of waits."""
    index, limit, at, turn = [0] * frames, frames - max(waits[-1], blink), waits[0], 1
    while at < limit:
        index[at:at + blink] = range(blink)
        at += blink + waits[turn % len(waits)]
        turn += 1
    return index


class BlinkTests(unittest.TestCase):
    def test_the_tool_blinks_exactly_where_planned(self):
        for frames in range(60, 900, 7):
            levels = [random.Random(frames * 1000 + i).random() for i in range(frames)]
            found = blinks.starts(levels)
            if frames >= 100:
                self.assertTrue(found)
            if not found:
                continue
            index = tool_schedule(frames, blinks.LENGTH, blinks.schedule(found, frames))
            self.assertEqual(len(index), frames)
            self.assertEqual([i - 1 for i, v in enumerate(index) if v == 1], found)

    def test_blinks_prefer_a_pause(self):
        levels = [100.0] * 133
        levels[42:48] = [0.0] * 6
        self.assertIn(blinks.starts(levels)[0] + blinks.CLOSED, range(42, 48))


if __name__ == "__main__":
    unittest.main()
