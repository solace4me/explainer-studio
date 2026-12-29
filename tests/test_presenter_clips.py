import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import presenter_clips, script
from studio.media import RenderError

TEXT = "# T\n## hook\npresenter: face_1\nHello there.\n## story\nMore words."


class PresenterSceneTests(unittest.TestCase):
    def test_setting_is_read_and_checked(self):
        scenes = script.parse(TEXT)[1]
        self.assertEqual([s.presenter for s in scenes], ["face_1", ""])
        with self.assertRaisesRegex(script.ScriptError, "Scene 1"):
            script.parse(TEXT.replace("face_1", "../x"))

    def test_missing_clip_says_what_to_run_and_new_words_need_a_new_clip(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "face_1.png").write_bytes(b"face")
            sound = [b"one"]
            write = lambda *a: Path(a[-1]).write_bytes(sound[0])
            with mock.patch.object(presenter_clips, "FACES", folder), mock.patch.object(presenter_clips, "ffmpeg", write):
                ask = lambda: presenter_clips.jobs(folder, script.parse(TEXT)[1], "v.wav", [0, 30, 60], 30)[0]["clip"]
                with self.assertRaisesRegex(RenderError, "her_video.bat"):
                    presenter_clips.ready(folder, script.parse(TEXT)[1], "v.wav", [0, 30, 60], 30)
                first = ask()
                self.assertEqual(first, ask())
                sound[0] = b"two"
                self.assertNotEqual(first, ask())


if __name__ == "__main__":
    unittest.main()
