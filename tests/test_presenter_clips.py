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


class TogetherTests(unittest.TestCase):
    def test_she_needs_the_plain_photo_only_when_sharing_the_screen(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(presenter_clips, "FACES", Path(folder)):
            for name in ("face_1", "face_1_navy", "face_2"):
                (Path(folder) / f"{name}.png").write_bytes(b"x")
            self.assertEqual(presenter_clips.portrait("face_1").name, "face_1.png")
            self.assertEqual(presenter_clips.portrait("face_1", True).name, "face_1_navy.png")
            with self.assertRaises(RenderError):
                presenter_clips.portrait("face_2", True)


class CameraTest(unittest.TestCase):
    def test_it_starts_and_ends_at_the_normal_size(self):
        import math
        from studio import render
        for frames in (1, 60, 180, 400):
            text = render.camera(frames, 30)
            x0 = text.split("x0='")[1].split("'")[0]
            values = [eval(x0, dict(W=1080, PI=math.pi, cos=math.cos, on=n)) for n in range(frames)]
            self.assertLess(max(abs(values[0]), abs(values[-1])), 0.01)
            self.assertLess(max(values), 1080 * render.CAMERA / 2)
            if frames > 30:
                self.assertGreater(max(values), 15)
                self.assertLess(max(abs(a - b) for a, b in zip(values, values[1:])), 1.5)


if __name__ == "__main__":
    unittest.main()
