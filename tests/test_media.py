import sys
import unittest
from unittest import mock

from studio import media


class RunTests(unittest.TestCase):
    def test_a_frozen_tool_is_stopped_and_tried_once_more(self):
        with mock.patch("builtins.print"), self.assertRaisesRegex(media.RenderError, "stopped answering twice"):
            media.run([sys.executable, "-c", "import time; time.sleep(30)"], limit=0.5)

    def test_sound_is_never_changed_while_the_picture_is_handled(self):
        calls = []
        with mock.patch.object(media, "ffmpeg", lambda *a, **k: calls.append([str(x) for x in a])), \
                mock.patch.object(media.Path, "replace"), mock.patch.object(media, "even_sound", lambda *a: calls.append(["-vn"])):
            media.join("v.mp4", "a.wav", "out.mp4", 5)
        self.assertEqual(len(calls), 2)
        self.assertIn("-vn", calls[0])
        self.assertIn("copy", calls[1])
        self.assertNotIn("-af", calls[1])

    def test_a_normal_tool_gives_its_answer(self):
        self.assertEqual(media.run([sys.executable, "-c", "print(5)"]).stdout.strip(), "5")


if __name__ == "__main__":
    unittest.main()
