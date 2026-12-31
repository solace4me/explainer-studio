import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import cartoon, describe, presenter_clips, rights, script, voices, window
from studio.timing import Word


class CartoonTest(unittest.TestCase):
    def setUp(self):
        self.project = Path(tempfile.mkdtemp())

    def scenes(self, name="cartoon_ada"):
        return script.parse(f"# T\n## hook\nheadline: A\npresenter: {name}\nMama buys phone.\n")[1]

    def test_mouth_follows_the_sounds(self):
        self.assertEqual(cartoon.sounds("Mama"), ["closed", "open", "closed", "open"])
        self.assertEqual(cartoon.sounds("phone!")[:2], ["teeth", "round"])
        self.assertTrue(cartoon.sounds("2026"))
        marks = cartoon.keys([Word("mama", 0, 0, 1.0, 1.4), Word("go", 0, 0, 3.0, 3.3)])
        self.assertEqual([m[0] for m in marks], sorted(m[0] for m in marks))
        for quiet in (0.5, 2.0, 2.8, 5.0):
            self.assertLess(cartoon.mouth_at(marks, quiet)[0], 0.01)
        self.assertGreater(max(cartoon.mouth_at(marks, 1 + k / 100)[0] for k in range(40)), 0.8)

    def test_close_words_stay_in_order(self):
        words = [Word("extraordinarily", 0, 0, 0.5, 0.7), Word("important", 0, 0, 0.7, 0.75), Word("a", 0, 0, 0.75, 0.76)]
        times = [m[0] for m in cartoon.keys(words)]
        self.assertEqual(times, sorted(times))

    def test_she_blinks_and_can_be_drawn_at_any_moment(self):
        for opened, lids in ((0, 1), (1, 0), (0.3, 0.3)):
            shapes = cartoon.person("cartoon_ada", 3.2, opened, 1.1, lids, 1.0)
            self.assertTrue(all(len(points) > 2 for _, points in shapes))
        rows = cartoon.scene("cartoon_ada", (0, 0, 720), (1080, 1920), 6, 30, 0.0, [], [])
        self.assertIn("Dialogue:", rows)

    def test_she_needs_no_clip_and_no_ai_face_tools(self):
        with mock.patch.object(voices, "load_state", return_value=dict(use="recording", voice="", clips={})):
            self.assertEqual(presenter_clips.jobs(self.project, self.scenes(), "none.wav", [0, 90], 30), [])
            self.assertEqual(presenter_clips.ready(self.project, self.scenes(), "none.wav", [0, 90], 30), {})
            self.assertEqual(describe.disclosure(self.project, self.scenes()), "")
            self.assertIn("AI", describe.disclosure(self.project, self.scenes("face_1_office")))
            mine = rights.items(self.project, self.scenes())
            self.assertFalse({"head", "lips", "pictures"} & {i["key"] for i in mine})
            self.assertEqual(next(i for i in mine if i["kind"] == "Presenter")["state"], "cleared")
            self.assertIn("lips", {i["key"] for i in rights.items(self.project, self.scenes("face_1_office"))})

    def test_swapping_changes_only_scenes_with_a_presenter(self):
        path = self.project / "script.md"
        path.write_text("# T\n## hook\npresenter: face_1_office\nOne.\n## story\nheadline: B\nTwo.\n", encoding="utf-8")
        (self.project / "thumbnail.txt").write_text("text: Hi\npresenter: face_1_office\n\ntext: Yo\n", encoding="utf-8")
        window.swap(self.project, "cartoon_ada")
        self.assertEqual((self.project / "thumbnail.txt").read_text(encoding="utf-8"), "text: Hi\npresenter: cartoon_ada\n\ntext: Yo\n")
        self.assertEqual([s.presenter for s in script.parse(path.read_text(encoding="utf-8"))[1]], ["cartoon_ada", ""])
        with self.assertRaises(Exception):
            window.swap(self.project, "nobody")

    def test_the_realistic_presenter_is_still_first_in_the_list(self):
        folder = self.project / "faces"
        folder.mkdir()
        (folder / "face_1_office.png").write_bytes(b"x")
        with mock.patch.object(presenter_clips, "FACES", folder):
            self.assertEqual(window.faces(), ["face_1_office", "cartoon_ada"])


if __name__ == "__main__":
    unittest.main()
