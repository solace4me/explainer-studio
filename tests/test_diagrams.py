import tempfile
import unittest
from pathlib import Path

from studio import backgrounds, diagrams, doodles, icons, pictures, render, rights, script, window, writer
from studio.media import RenderError


class DiagramTests(unittest.TestCase):
    def test_words_icons_and_headings_are_read(self):
        self.assertEqual(diagrams.read("steps", ["Fake email", "[criminal] Data is gone"]), [("envelope", "", "Fake email"), ("criminal", "", "Data is gone")])
        self.assertEqual(diagrams.read("compare", ["Old: weak password", "[lock] strong one"])[0][1], "Old")
        self.assertEqual(diagrams.read("compare", ["x y", "After: [lock] strong one"])[1], ("lock", "After", "strong one"))

    def test_what_does_not_fit_is_refused_with_a_reason(self):
        for kind, lines in (("steps", ["one"]), ("compare", ["a", "b", "c"]), ("steps", ["a", "[banana] b"]), ("steps", ["a", "w" * 45]), ("pie", ["a", "b"]),
                            ("steps", ["a", "internationalizationabilitiesandmore"])):
            with self.assertRaises(RenderError):
                diagrams.build(kind, lines)

    def test_every_word_is_shown_after_its_own_box(self):
        svg = diagrams.build("steps", ["Buy & sell <now>", "[phone] Second step", "Third"])
        said = doodles.labels(svg)
        self.assertEqual(" ".join(w.text for w in said).replace("1 ", "", 1), "Buy & sell <now> Second step 3 Third")
        self.assertTrue(all(a.after <= b.after for a, b in zip(said, said[1:])) and said[0].after)
        self.assertEqual(diagrams.typed(svg), ("steps", "Buy & sell <now>\n[phone] Second step\nThird"))
        rows = doodles.animate(svg, [1080, 1920], [90, 430, 900, 800], 60, 30, 0.06, "in").splitlines()
        self.assertEqual(sum(r.startswith("Dialogue: 90") for r in rows), len(said))

    def test_codes_typed_in_a_label_cannot_reach_the_caption_file(self):
        self.assertNotIn("{", "".join(w.text for w in doodles.labels(diagrams.build("do", ["{\\fs500}Big", "Two"]))))

    def test_ordinary_drawings_are_unchanged(self):
        self.assertEqual(doodles.labels(icons.build("phone>lock!check")), [])
        self.assertEqual(diagrams.typed(icons.build("phone")), ("", ""))


class Canned:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def ask(self, request, schema, attempt=0):
        self.asked.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def answer(kind, *rows):
    return dict(kind=kind, lines=[dict(words=w, icon="none") for w in rows])


class SuggestionTests(unittest.TestCase):
    TEXT = ("# T\n## hook\nheadline: A\nYour phone rings.\n## story\nheadline: B\nA criminal calls you, then he asks for your code.\n"
            "## solution\nheadline: C\nNever share your code, your password or your pin.\nHang up and call your bank.\n")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / "video-01"
        self.project.mkdir()
        (self.project / "script.md").write_text(self.TEXT, encoding="utf-8")
        self.title, self.scenes = script.parse(self.TEXT)

    def test_a_warning_never_becomes_advice(self):
        advice = self.scenes[2]
        for kind, line, right in (("do", "Share your code", False), ("do", "Share your pin", False), ("do", "Never share your pin", True), ("do", "Call your bank", True),
                                  ("avoid", "Share your password", True), ("avoid", "Call your bank", False), ("do", "Buy new antivirus", False)):
            self.assertEqual(writer.faithful(kind, line, advice), right, (kind, line))

    def test_weak_answers_are_refused_and_a_good_one_is_kept(self):
        helper = Canned(answer("do", "Share your code", "Call your bank"), answer("do", "Hang up", "Hang up"), answer("do", "Hang up", "Call your bank"))
        found = writer.diagram_idea(helper, self.title, self.scenes, 2)
        self.assertEqual((found, len(helper.asked)), (dict(kind="do", text="Hang up\nCall your bank"), 3))

    def test_a_new_video_gets_its_diagrams_without_being_asked(self):
        helper = Canned(dict(headlines=["Some good title"], drawings=[]), dict(headlines=["Some good title"], drawings=[]), dict(headlines=["Some good title"], drawings=[]),
                        *[dict(headlines=["Some good title"], drawings=[])] * 6, answer("steps", "Criminal calls you", "Asks for your code"), answer("do", "Hang up", "Call your bank"))
        writer.fill_scenes(self.project, helper, lambda spec: window.built(self.project, spec))
        shown = [window.sketch(self.project, s.image) for s in script.parse((self.project / "script.md").read_text(encoding="utf-8"))[1]]
        self.assertEqual([s and s["kind"] for s in shown], [None, "steps", "do"])

    def test_your_own_picture_stays_and_the_idea_waits_beside_it(self):
        text = self.TEXT.replace("headline: C", "headline: C\nimage: svg/mine.svg")
        (self.project / "script.md").write_text(text, encoding="utf-8")
        writer.fill_scenes(self.project, None, lambda spec: window.built(self.project, spec))
        self.assertIn("image: svg/mine.svg", (self.project / "script.md").read_text(encoding="utf-8"))

    def test_asking_again_gives_something_different_and_uses_your_words(self):
        writer.suggest_diagram(self.project, Canned(answer("do", "Hang up", "Call your bank")), 2)
        helper = Canned(answer("do", "Hang up", "Call your bank"), answer("avoid", "Share your code", "Share your pin"))
        writer.suggest_diagram(self.project, helper, 2, "show what not to share")
        saved = writer.ideas(self.project)["diagrams"][writer.words_key(self.scenes[2])]
        self.assertEqual([d["kind"] for d in saved], ["avoid", "do"])
        self.assertIn("show what not to share", helper.asked[0])
        with self.assertRaises(RenderError):
            writer.suggest_diagram(self.project, Canned(answer("do", "Buy gold", "Buy silver")), 2)

    def test_without_the_helper_simple_advice_still_becomes_a_list(self):
        scene = script.Scene("solution", lines=["Open your settings and check each app.", "Turn off what it does not need."])
        self.assertEqual(writer.plain_diagram(scene)["text"], "Open your settings\nCheck each app\nTurn off what it does not need")


class LookTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / "video-01"
        (self.project / "assets").mkdir(parents=True)
        (self.project / "script.md").write_text("# T\n## hook\nHi there.\n", encoding="utf-8")

    def test_a_diagram_goes_into_its_scene_and_can_be_changed(self):
        window.add_diagram(self.project, 0, "do", "One thing\nTwo things")
        scene = script.parse((self.project / "script.md").read_text(encoding="utf-8"))[1][0]
        self.assertEqual(window.sketch(self.project, scene.image), dict(kind="do", text="One thing\nTwo things"))
        self.assertEqual(pictures.origin(self.project / "assets" / scene.image), "diagram")
        text = (self.project / "script.md").read_text(encoding="utf-8").replace("image:", "presenter: face_1\nimage:")
        (self.project / "script.md").write_text(text, encoding="utf-8")
        with self.assertRaisesRegex(RenderError, "whole screen"):
            render.load(self.project)

    def test_backgrounds_are_checked_and_your_own_picture_needs_rights(self):
        self.assertEqual(backgrounds.chosen(self.project), "plain")
        for wrong in ("../x", backgrounds.OWN):
            with self.assertRaises(RenderError):
                backgrounds.save(self.project, wrong)
        backgrounds.save(self.project, "grid")
        self.assertEqual(backgrounds.chosen(self.project), "grid")
        (self.project / "assets" / "background.jpg").write_bytes(b"x")
        backgrounds.save(self.project, backgrounds.OWN)
        found = {f["kind"]: f["state"] for f in rights.items(self.project, [])}
        self.assertEqual(found["Background picture"], "check")
        (self.project / "assets" / "background.jpg").unlink()
        self.assertEqual(backgrounds.chosen(self.project), "plain")


if __name__ == "__main__":
    unittest.main()
