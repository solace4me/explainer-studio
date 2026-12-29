import tempfile
import unittest
from pathlib import Path

from studio import doodles, script, thumbnails
from studio.media import RenderError

SCENES = script.parse("# T\n## hook\nheadline: Is it real?\npresenter: face_1\nHello there.\n## story\nimage: a.png\nMore.")[1]


class ThumbnailTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)

    def write(self, text):
        (self.project / "thumbnail.txt").write_text(text, encoding="utf-8")

    def test_the_script_is_used_when_there_is_no_file(self):
        self.assertEqual(thumbnails.read(self.project, SCENES),
                         [{"text": "Is it real?", "presenter": "face_1", "image": "a.png"}])

    def test_blocks_become_versions_and_mistakes_are_named(self):
        self.write("text: One *big* word\npresenter: face_1\n\ntext: Two\n")
        self.assertEqual([v["text"] for v in thumbnails.read(self.project, SCENES)], ["One *big* word", "Two"])
        for wrong in ("title: One", "presenter: face_1"):
            self.write(wrong)
            with self.assertRaises(RenderError):
                thumbnails.read(self.project, SCENES)

    def test_highlight_can_cover_several_words(self):
        self.assertEqual(thumbnails.words("do *not tap* it"), [("DO", False), ("NOT", True), ("TAP", True), ("IT", False)])
        self.assertEqual(thumbnails.words("Money *gone*. Now"), [("MONEY", False), ("GONE.", True), ("NOW", False)])

    def test_words_fit_the_space_in_order(self):
        for text in ("Go", "Don't tap that link", "One text can empty your whole bank account today"):
            size, lines = thumbnails.fit(text, 610, 410, 170)
            self.assertEqual([w for line in lines for w, _ in line], text.upper().split())
            self.assertLessEqual(size * thumbnails.LINE * len(lines), 410.01)
            self.assertLessEqual(max(thumbnails.wide(" ".join(w for w, _ in line)) for line in lines) * size, 610.01)

    def test_a_still_drawing_stays_in_its_box(self):
        layers = doodles.still('<svg viewBox="0 0 100 80"><path stroke-width="4" d="M10 10h60v40"/></svg>', (50, 60, 200, 100), 1.5)
        points = [p for _, shapes in layers for ring in shapes for p in ring]
        self.assertTrue(all(49 <= x <= 251 and 59 <= y <= 161 for x, y in points))


if __name__ == "__main__":
    unittest.main()
