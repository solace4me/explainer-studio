import tempfile
import unittest
from pathlib import Path

from studio import describe, doodles, exporter, icons, presenter_clips, script, thumbnails, voices, writer
from studio.media import RenderError

TEXT = ("# QR codes can lie\n\n## hook\nheadline:\npresenter: face_1\nThat QR code may not be safe.\n\n## story\nheadline: Mine\n"
        "Criminals put stickers over real codes.\n\n## takeaway\nheadline:\nLook twice before you scan.\n")


class Canned:
    """Gives prepared answers in order, then repeats the last one."""

    def __init__(self, *answers):
        self.answers = list(answers)

    def ask(self, request, schema, attempt=0):
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def scene(*headlines, first="house", second="none"):
    return dict(headlines=list(headlines), drawings=[dict(first=first, second=second, mark="none")])


class WriterTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        (self.project / "script.md").write_text(TEXT, encoding="utf-8")
        self.title, self.scenes = script.parse(TEXT)

    def test_good_headlines_are_kept_and_weak_ones_do_not_stop_it(self):
        helper = Canned(scene("One", "That QR code may", "A trick on the", "Is that code safe?"), scene("Two words", first="qr_sticker", second="qr_sticker"),
                        scene("Hidden"), None, scene("This is far too long to be a headline"))
        writer.fill_scenes(self.project, helper, lambda spec: "svg/" + icons.file_name(spec))
        after = script.parse((self.project / "script.md").read_text(encoding="utf-8"))[1]
        self.assertEqual([s.headline for s in after], ["Is that code safe?", "Mine", ""])
        self.assertEqual([s.image for s in after], ["", "svg/drawing_criminal_to_qr_sticker_warning.svg", "svg/drawing_eye_check.svg"])
        self.assertEqual([s.lines for s in after], [s.lines for s in self.scenes])

    def test_thumbnails_are_collected_over_several_answers(self):
        rows = lambda *t: {"thumbnails": [dict(text=x, highlight="nothing") for x in t]}
        helper = Canned(rows("90% are fake", "QR codes can lie", "Do not scan"), rows("Do not scan", "Who made this code?"), rows("Stickers can steal"))
        writer.fill_thumbnails(self.project, helper)
        texts = [v["text"] for v in thumbnails.read(self.project, self.scenes)]
        self.assertEqual([t.replace("*", "") for t in texts], ["Do not scan", "Who made this code?", "Stickers can steal"])
        self.assertTrue(all(t.count("*") == 2 for t in texts))
        before = (self.project / "thumbnail.txt").read_text(encoding="utf-8")
        writer.fill_thumbnails(self.project, Canned(rows("Scan")))  # nothing good: the old words stay and nothing stops
        self.assertEqual((self.project / "thumbnail.txt").read_text(encoding="utf-8"), before)

    def test_thumbnails_never_warn_against_the_advice_or_copy_the_examples(self):
        scenes = script.parse("# T\n## hook\nAn update pops up.\n## solution\nOpen your phone settings and install the update.")[1]
        self.assertTrue(writer.misleading("Your update is a trap", scenes))
        self.assertFalse(writer.misleading("Hackers know your phone", scenes))
        self.assertTrue(writer.borrowed("Your password is out", "An update pops up."))
        self.assertFalse(writer.borrowed("Who is really calling?", "The caller says he is from your bank."))

    def test_a_finished_sentence_may_end_with_any_word(self):
        self.assertTrue(writer.good("A real job pays you, and you do not pay for it.", 5, 20, ""))
        self.assertTrue(writer.good("Is this the one you signed in with?", 5, 20, ""))
        self.assertFalse(writer.good("Check the link on the", 2, 6, ""))

    def test_a_weak_description_never_stops_the_work(self):
        weak = Canned(dict(titles=[], description="Too short.", caption="", hashtags=[]))
        writer.fill_description(self.project, weak)
        saved = (self.project / "description.txt").read_text(encoding="utf-8")
        self.assertIn("Look twice before you scan.", saved)
        (self.project / "description.txt").write_text("My own words", encoding="utf-8")
        writer.fill_description(self.project, weak)
        self.assertEqual((self.project / "description.txt").read_text(encoding="utf-8"), "My own words")

    def test_description_is_checked_and_gets_the_ai_note(self):
        text = "That code on the wall may not be what it seems. " * 6
        helper = Canned(dict(titles=["How a QR code can fool you"] * 8), dict(titles=["Look twice before you scan a code"]), None, None,
                        dict(description="Too short."), dict(description=text),
                        dict(caption="Would you scan a code on a wall without looking twice?", hashtags=["qr codes", "Scams"]))
        writer.fill_description(self.project, helper)
        saved = (self.project / "description.txt").read_text(encoding="utf-8")
        for part in ("The presenter in this video was made with AI.", "#QrCodes", "Look twice before you scan a code", text.strip()):
            self.assertIn(part, saved)
        self.assertEqual(saved.count("How a QR code can fool you"), 1)

    def test_every_icon_and_sign_can_be_drawn_inside_the_frame(self):
        for name in icons.ICONS:
            for spec in (name, name + "!warning", f"{name}>phone", f"{name}>phone>{name}!check"):
                width, height, strokes = doodles.read(icons.build(spec))
                self.assertTrue(all(0 <= x <= width and 0 <= y <= height for s in strokes for x, y in s.points), spec)
        for bad in ("", "phone>", "../x", "phone!boom", "a>b>c>d"):
            with self.assertRaises(icons.IconError):
                icons.build(bad)

    def test_drawings_follow_the_words(self):
        fake = "Did you know that the job could be fake? Scammers send job offers by text message to people who never applied."
        self.assertEqual(icons.mentioned(fake), ["briefcase", "criminal", "text_message", "people"])
        self.assertIn("magnifier>web_address!check", icons.suggest("Check the web address before you type.", "solution"))
        self.assertEqual(icons.suggest("So, hang up. Call your sister back on the number you have.", "solution")[0], "hang_up>call_back!check")
        self.assertEqual(writer.best_drawings("They ask for money fast.", ["money>clock!check"], "story")[0], "money>clock!warning")
        best = writer.best_drawings("The fake code opens a fake payment page.", ["house>clock", "qr_code>payment_page!warning"])
        self.assertNotEqual(best[0], "house>clock")

    def test_a_missing_headline_uses_the_title_not_half_a_sentence(self):
        self.assertEqual(thumbnails.read(self.project, self.scenes, self.title)[0]["text"], "QR codes can lie")

    def test_a_new_headline_does_not_ask_for_new_presenter_clips(self):
        state = voices.load_state(self.project)
        other = script.parse(script.change(TEXT, 0, {"headline": "New"}))[1]
        self.assertEqual(presenter_clips.spoken_key(self.scenes, state), presenter_clips.spoken_key(other, state))
        other[0].lines[0] = "Changed."
        self.assertNotEqual(presenter_clips.spoken_key(self.scenes, state), presenter_clips.spoken_key(other, state))

    def test_export_collects_what_exists_with_clear_names(self):
        exports = self.project / "exports"
        exports.mkdir()
        with self.assertRaises(RenderError):
            exporter.export(self.project, "", 1, self.project / "out")
        name = self.project.name
        for file in (f"{name}_16x9.mp4", f"{name}_thumbnail_2_16x9.jpg", f"{name}_thumbnail_1_16x9.jpg"):
            (exports / file).write_text(file, encoding="utf-8")
        folder = exporter.export(self.project, "", 2, self.project / "out")
        self.assertEqual(sorted(p.name for p in folder.iterdir()), [f"{name} YouTube thumbnail.jpg", f"{name} YouTube wide video.mp4"])
        self.assertIn("thumbnail_2", (folder / f"{name} YouTube thumbnail.jpg").read_text(encoding="utf-8"))


try:
    import numpy as np
    from PIL import Image, ImageDraw
    from studio import doodles, tracing
except ImportError:
    np = None


@unittest.skipIf(np is None, "numpy, scipy and Pillow are only in the voice environment")
class TracingTests(unittest.TestCase):
    def test_shapes_become_strokes_with_their_colours(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.png"
            image = Image.new("RGB", (1000, 800), (14, 28, 54))
            pen = ImageDraw.Draw(image)
            pen.rectangle((150, 150, 450, 600), outline="white", width=14)
            pen.ellipse((600, 250, 850, 500), outline=(39, 211, 245), width=14)
            image.save(path)
            svg, clear = tracing.trace(path)
            strokes = doodles.read(svg)[2]
            self.assertLessEqual(len(strokes), 6)
            self.assertEqual({s.colour for s in strokes}, {"#FFFFFF", "#27D3F5"})
            self.assertAlmostEqual(sum(s.length for s in strokes), 2 * (286 + 436) + 3.14 * 236, delta=130)
            self.assertEqual(clear.getpixel((4, 4))[3], 0)
            width, height, _ = doodles.read(svg)
            self.assertLess(width, 780)  # the empty edges are trimmed
            self.assertTrue(all(0 < x < width and 0 < y < height for s in strokes for x, y in s.points))

    def test_a_mark_inside_a_filled_shape_survives(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.png"
            image = Image.new("RGB", (1000, 800), (14, 28, 54))
            pen = ImageDraw.Draw(image)
            pen.rounded_rectangle((250, 200, 750, 600), 30, fill=(39, 211, 245), outline="white", width=14)
            pen.line((350, 300, 450, 400), fill=(255, 217, 59), width=16)
            pen.ellipse((560, 330, 660, 430), fill=(14, 28, 54))
            image.save(path)
            strokes = doodles.read(tracing.trace(path)[0])[2]
            self.assertEqual({s.colour for s in strokes}, {"#FFFFFF", "#27D3F5", "#FFD93B", "#0B1B33"})
            self.assertEqual({s.colour for s in strokes if s.filled}, {"#27D3F5", "#0B1B33"})

    def test_an_empty_picture_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            Image.new("RGB", (400, 300), (14, 28, 54)).save(Path(folder) / "a.png")
            with self.assertRaises(tracing.TraceError):
                tracing.trace(Path(folder) / "a.png")


if __name__ == "__main__":
    unittest.main()
