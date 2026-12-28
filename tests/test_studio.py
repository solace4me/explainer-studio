import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import captions, script, timing, voices
from studio.media import RenderError

TEXT = "# T\n## hook\nheadline: Hi\nimage: a.png\nOne two, three.\n## takeaway\nFour five six seven eight."


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.title, self.scenes = script.parse(TEXT)
        self.words = timing.flatten(self.scenes)

    def test_parse(self):
        self.assertEqual((self.title, len(self.scenes), self.scenes[0].headline), ("T", 2, "Hi"))
        self.assertEqual(self.scenes[1].lines, ["Four five six seven eight."])

    def test_bad_role_names_the_line(self):
        with self.assertRaisesRegex(script.ScriptError, "Line 1"):
            script.parse("## intro\nHello")

    def test_estimate_fills_the_span_in_order(self):
        timing.spread(self.words, 1, 9)
        self.assertAlmostEqual(self.words[0].start, 1)
        self.assertAlmostEqual(self.words[-1].end, 9)
        self.assertTrue(all(a.end <= b.start + 1e-9 for a, b in zip(self.words, self.words[1:])))

    def test_pauses_land_on_punctuation(self):
        timing.fit_pauses(self.words, 1, 8, [(3.2, 4.0)])
        self.assertAlmostEqual(self.words[2].end, 3.2)
        self.assertAlmostEqual(self.words[3].start, 4.0)
        self.assertAlmostEqual(self.words[-1].end, 8)

    def test_align_keeps_script_wording_when_a_word_is_misheard(self):
        heard = [dict(word=t, start=i, end=i + 0.5) for i, t in
                 enumerate("one two free four five six seven eight".split())]
        self.assertEqual(timing.align(self.words, heard), 7 / 8)
        self.assertEqual(self.words[2].text, "three.")
        self.assertTrue(1.5 <= self.words[2].start < 3)
        self.assertEqual(self.words[3].start, 3)

    def test_captions_keep_every_word_and_never_cross_scenes(self):
        timing.spread(self.words, 0, 8)
        groups = captions.group(self.words, 4, 22)
        self.assertEqual([w for g in groups for w in g], self.words)
        self.assertTrue(all(len({w.scene for w in g}) == 1 for g in groups))
        spans = captions.spans(groups, 8)
        self.assertTrue(all(a[1] <= b[0] + 1e-9 for a, b in zip(spans, spans[1:])))

    def test_times_and_colours(self):
        self.assertEqual(captions.srt_time(3661.5), "01:01:01,500")
        self.assertEqual(captions.ass_time(59.999), "0:01:00.00")
        self.assertEqual(captions.colour("#27D3F5"), "&H00F5D327")


class VoiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        self.scenes = script.parse(TEXT)[1]
        self.old, self.new = {"name": "old", "id": "a"}, {"name": "new", "id": "b"}
        self.state = voices.load_state(self.project)

    def take(self, voice, text, content="x"):
        voices.add_take(self.project, self.state, voice, text, lambda path: path.write_text(content))

    def test_only_changed_lines_are_missing(self):
        for _, _, text in voices.script_lines(self.scenes):
            self.take(self.old, text)
        self.assertEqual(voices.missing(self.project, self.scenes, self.state, self.old), [])
        self.scenes[1].lines[0] = "Something else."
        self.assertEqual(voices.missing(self.project, self.scenes, self.state, self.old), [2])
        self.scenes[1].lines[0] = "Four five six seven eight."
        self.assertEqual(voices.missing(self.project, self.scenes, self.state, self.old), [])

    def test_versions_go_back_and_forward(self):
        self.take(self.old, "Hi.", "first")
        self.take(self.old, "Hi.", "second")
        read = lambda: voices.chosen_clip(self.project, voices.load_state(self.project), self.old, "Hi.").read_text()
        self.assertEqual(read(), "second")
        voices.pick_take(self.project, self.state, self.old, "Hi.", -1)
        self.assertEqual(read(), "first")
        with self.assertRaises(RenderError):
            voices.pick_take(self.project, self.state, self.old, "Hi.", -1)

    def test_a_new_voice_never_replaces_old_clips(self):
        self.take(self.old, "Hi.", "old voice")
        self.take(self.new, "Hi.", "new voice")
        self.assertEqual(voices.chosen_clip(self.project, self.state, self.old, "Hi.").read_text(), "old voice")

    def test_a_failed_take_leaves_nothing_behind(self):
        def fail(path):
            raise RenderError("no memory")
        with self.assertRaises(RenderError):
            voices.add_take(self.project, self.state, self.old, "Hi.", fail)
        self.assertEqual(self.state["clips"], {})

    def test_pronunciation_changes_speech_only_for_whole_words(self):
        path = self.project / "p.json"
        path.write_text(json.dumps({"VPN": "V P N"}))
        with mock.patch.object(voices, "PRONUNCIATION", path):
            self.assertEqual(voices.spoken("A vpn, not VPNs."), "A V P N, not VPNs.")


if __name__ == "__main__":
    unittest.main()
