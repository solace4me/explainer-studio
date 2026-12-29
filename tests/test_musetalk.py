import unittest

from studio import musetalk
from studio.media import RenderError


class MuseTalkTests(unittest.TestCase):
    def test_partial_last_frame_is_kept(self):
        self.assertEqual(musetalk.frame_count(139840, 16000), 219)
        self.assertEqual(musetalk.frame_count(16000, 16000), 25)

    def test_empty_audio_is_refused(self):
        with self.assertRaises(RenderError):
            musetalk.frame_count(0, 16000)


if __name__ == "__main__":
    unittest.main()
