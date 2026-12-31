import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import exporter, library, rights, script, voices, window
from studio.media import RenderError

TEXT = ("# T\n## hook\npresenter: face_1_office\nA fake bank call.\n## story\nimage: svg/drawing_phone_to_lock_check.svg\nWords.\n"
        "## takeaway\nimage: holiday.png\nMore.\n")


class RightsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = self.root / "video-01"
        (self.project / "exports").mkdir(parents=True)
        (self.project / "script.md").write_text(TEXT, encoding="utf-8")
        for place, name, value in ((rights, "DECISIONS", self.root / "rights.json"), (window, "PROJECTS", self.root),
                                   (voices, "PROFILES", self.root / "voices")):
            patch = mock.patch.object(place, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.scenes = script.parse(TEXT)[1]

    def state(self):
        return {f["name"]: f["state"] for f in rights.items(self.project, self.scenes)}

    def test_unknown_things_are_never_called_cleared(self):
        found = self.state()
        self.assertEqual((found["holiday.png"], found["MuseTalk 1.5"], found["drawing_phone_to_lock_check.svg"], found["face_1_office"]),
                         ("check", "check", "cleared", "cleared"))
        (self.project / "voice").mkdir()
        (self.project / "voice" / "voice.json").write_text(json.dumps(dict(use="clone", voice="someone", clips={})), encoding="utf-8")
        self.assertEqual(self.state()["someone"], "check")  # no permission is saved
        real = script.parse(TEXT.replace("face_1_office", "aunty_photo"))[1]
        self.assertEqual({f["name"]: f["state"] for f in rights.items(self.project, real)}["aunty_photo"], "check")

    def test_the_record_says_test_copy_until_you_decide_with_a_reason(self):
        rights.write(self.project, "T", self.scenes)
        self.assertIn("TEST COPY: 2 items are not cleared", (self.project / "rights.txt").read_text(encoding="utf-8"))
        with self.assertRaises(RenderError):
            rights.decide("lips", "cleared", "")
        rights.decide("lips", "cleared", "Read the licence page myself")
        rights.decide("image:video-01/holiday.png", "cleared", "My own photo")
        rights.write(self.project, "T", self.scenes)
        text = (self.project / "rights.txt").read_text(encoding="utf-8")
        self.assertIn("READY: every item", text)
        self.assertIn("My own photo", text)
        rights.decide("lips", "", "")
        self.assertEqual(self.state()["MuseTalk 1.5"], "check")

    def test_the_record_is_exported_with_the_video(self):
        (self.project / "exports" / "video-01_16x9.mp4").write_bytes(b"x")
        rights.write(self.project, "T", self.scenes)
        exporter.export(self.project, "", 1, self.root / "out")
        self.assertTrue((self.root / "out" / "video-01 Rights record.txt").exists())

    def test_notes_are_checked_saved_and_searched(self):
        library.save(self.project, dict(posted="2026-12-31", views="1,250", watched="54.5%", notes="Strong opening", links="https://x"))
        found = window.shelf()[0]
        self.assertEqual((found["views"], found["watched"], found["posted"], found["hook"]), (1250, 54.5, "2026-12-31", "A fake bank call."))
        self.assertTrue(all(w in found["words"] for w in ("bank", "strong opening", "words.")))
        for bad in (dict(views="many"), dict(watched="140"), dict(posted="yesterday")):
            with self.assertRaises(RenderError):
                library.save(self.project, bad)
        self.assertEqual(library.load(self.project)["views"], 1250)  # a refused entry changes nothing


if __name__ == "__main__":
    unittest.main()
