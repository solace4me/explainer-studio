import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import exporter, icons, library, pictures, presenter_clips, rights, script, thumbnails, voices, window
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
        self.faces = self.root / "faces"
        self.faces.mkdir()
        (self.faces / "face_1_office.png").write_bytes(b"made by the studio")
        for place, name, value in ((pictures, "ROOT", self.root), (pictures, "MADE", self.root / "made.json"), (presenter_clips, "FACES", self.faces)):
            patch = mock.patch.object(place, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        pictures.remember("face", self.faces / "face_1_office.png")
        self.assets = self.project / "assets"
        (self.assets / "svg").mkdir(parents=True)
        self.drawing = self.assets / "svg" / "drawing_phone_to_lock_check.svg"
        self.drawing.write_text(icons.build("phone>lock!check"), encoding="utf-8")
        (self.assets / "holiday.png").write_bytes(b"holiday")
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
        rights.decide(rights.unknown("image", self.project, self.assets / "holiday.png"), "cleared", "My own photo")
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

    def test_a_file_name_proves_nothing(self):
        self.assertEqual(self.state()["drawing_phone_to_lock_check.svg"], "cleared")
        self.drawing.write_bytes(self.drawing.read_bytes().replace(b"\n", b"\r\n"))  # Git can do this
        self.assertEqual(self.state()["drawing_phone_to_lock_check.svg"], "cleared")
        self.drawing.write_text('<svg viewBox="0 0 9 9"><path d="M1 1h5"/></svg>', encoding="utf-8")
        self.assertEqual(self.state()["drawing_phone_to_lock_check.svg"], "check")
        for name in ("drawing_imported.svg", "diagram_steps_x_123456.svg", "phone_alert.svg", "a_phone_1234.svg"):
            (self.assets / "svg" / name).write_text("<svg/>", encoding="utf-8")
            self.assertEqual(pictures.origin(self.assets / "svg" / name), "")
        (self.faces / "face_1_office.png").write_bytes(b"a real person")
        self.assertEqual(self.state()["face_1_office"], "check")

    def test_a_decision_belongs_to_one_exact_file(self):
        rights.decide(rights.unknown("image", self.project, self.assets / "holiday.png"), "cleared", "My own photo")
        self.assertEqual(self.state()["holiday.png"], "cleared")
        (self.assets / "holiday.png").write_bytes(b"another picture")
        self.assertEqual(self.state()["holiday.png"], "check")

    def test_pictures_used_only_in_thumbnails_are_in_the_record(self):
        (self.assets / "bought.png").write_bytes(b"bought")
        (self.project / "thumbnail.txt").write_text("text: Hi\nimage: bought.png\npresenter: aunty_photo\n", encoding="utf-8")
        found = self.state()
        self.assertEqual((found["bought.png"], found["aunty_photo"]), ("check", "check"))
        rights.write(self.project, "T", self.scenes)
        self.assertIn("bought.png", (self.project / "rights.txt").read_text(encoding="utf-8"))
        (self.project / "thumbnail.txt").write_text("title: wrong\n", encoding="utf-8")
        self.assertEqual(self.state()["thumbnail.txt"], "check")

    def test_thumbnails_notice_new_pictures_and_put_old_versions_away(self):
        words = self.project / "thumbnail.txt"
        words.write_text("text: One\nimage: holiday.png\n\ntext: Two\n\ntext: Three\n", encoding="utf-8")
        from studio.media import ffmpeg
        ffmpeg("-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", "-update", "1", self.assets / "holiday.png")
        self.assertEqual(len(thumbnails.make(self.project)), 6)
        status = lambda: window.details("video-01")["status"]["thumbnails"]
        self.assertEqual(status(), "ready")
        old = (self.assets / "holiday.png").stat().st_mtime - 9000
        ffmpeg("-f", "lavfi", "-i", "color=blue:s=64x64", "-frames:v", "1", "-update", "1", self.assets / "holiday.png")
        os.utime(self.assets / "holiday.png", (old, old))  # a copied file keeps its older date
        self.assertEqual(status(), "old")
        words.write_text("text: One\nimage: holiday.png\n", encoding="utf-8")
        self.assertEqual(len(window.details("video-01")["thumbnails"]), 2)  # the other versions cannot be chosen
        thumbnails.make(self.project)
        self.assertEqual(status(), "ready")
        self.assertEqual(len(list((self.project / "exports").glob("*.jpg"))), 2)
        self.assertEqual(len(list((self.project / "exports" / "Older thumbnails").glob("*.jpg"))), 4)
        before = {p.name: p.read_bytes() for p in (self.project / "exports").glob("*.jpg")}
        words.write_text("text: New\n\ntext: Bad\nimage: gone.png\n", encoding="utf-8")
        with self.assertRaises(RenderError):
            thumbnails.make(self.project)
        self.assertEqual({p.name: p.read_bytes() for p in (self.project / "exports").glob("*.jpg")}, before)  # a failed run changes nothing


if __name__ == "__main__":
    unittest.main()
