import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from studio import describe, presenter_clips, script, window

TEXT = ("# Fake bank texts\n\n## hook\nheadline: Is it real?\nYour bank sent a text. It looks real.\n\n"
        "## story\nheadline: The trick\nIt is phishing. This is called credential stuffing.\n\n"
        "## solution\nheadline: Do this\nCall your bank.\n\n## takeaway\nheadline: Warn one friend\nTell one friend today.\n")


class ScriptToolTests(unittest.TestCase):
    def test_plain_text_becomes_scenes(self):
        text = script.draft("My title\n\nOpening one. Opening two?\n\nMiddle.\n\nFix it.\n\nDo this today.", "face_1")
        title, scenes = script.parse(text)
        self.assertEqual((title, [s.role for s in scenes]), ("My title", ["hook", "story", "solution", "takeaway"]))
        self.assertEqual(scenes[0].lines, ["Opening one.", "Opening two?"])
        self.assertEqual([s.presenter for s in scenes], ["face_1", "", "", "face_1"])

    def test_changing_one_scene_leaves_the_others(self):
        text = script.change(TEXT, 1, {"image": "svg/a.svg", "presenter": ""})
        before, after = script.parse(TEXT)[1], script.parse(text)[1]
        self.assertEqual((after[1].image, after[1].headline, after[1].lines), ("svg/a.svg", "The trick", before[1].lines))
        self.assertEqual([after[0], after[2], after[3]], [before[0], before[2], before[3]])
        self.assertEqual(script.parse(script.change(text, 1, {"image": "", "presenter": "face_1"}))[1][1].image, "")


class DescriptionTests(unittest.TestCase):
    def test_uses_the_script_and_adds_the_ai_note_only_when_needed(self):
        with tempfile.TemporaryDirectory() as folder:
            title, scenes = script.parse(TEXT)
            text = describe.write(Path(folder), title, scenes)
            for part in ("Is it real? Do this", "What is credential stuffing?", "#Phishing", "• Call your bank.", "Tell one friend today."):
                self.assertIn(part, text)
            self.assertNotIn("AI", text)
            scenes[0].presenter = "face_1"
            self.assertIn("The presenter in this video was made with AI.", describe.write(Path(folder), title, scenes))

    def test_your_edits_are_kept_beside_the_new_text(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            title, scenes = script.parse(TEXT)
            describe.save(folder, title, scenes).write_text("mine", encoding="utf-8")
            describe.save(folder, title, scenes)
            self.assertEqual((folder / "description_previous.txt").read_text(encoding="utf-8"), "mine")


class WindowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for name, value in (("projects", "PROJECTS"),):
            (root / name).mkdir()
            patch = mock.patch.object(window, value, root / name)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(window.writer, "state", lambda: "download")  # never starts the real writing helper
        patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch.object(presenter_clips, "FACES", root)
        patch.start()
        self.addCleanup(patch.stop)
        self.server, _ = window.serve(18765)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.projects = root / "projects"

    def ask(self, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        if body is None:
            connection.request("GET", path, headers=headers)
        else:
            headers = {"X-Studio": self.server.token, **headers}
            connection.request("POST", "/api/" + path, json.dumps(body), headers)
        reply = connection.getresponse()
        data = reply.read()
        connection.close()
        return reply.status, data

    def test_create_save_and_describe(self):
        self.assertEqual(self.ask("create", dict(name="video-01", text=TEXT))[0], 200)
        self.assertEqual(self.ask("create", dict(name="video-01", text=TEXT))[0], 400)
        self.assertEqual(self.ask("save", dict(project="video-01", kind="script", text="no scenes"))[0], 400)
        self.assertEqual((self.projects / "video-01/script.md").read_text(encoding="utf-8"), TEXT)
        self.assertEqual(self.ask("run", dict(project="video-01", step="description"))[0], 200)
        for _ in range(50):
            job = json.loads(self.ask("/api/job")[1])
            if not job["running"]:
                break
            time.sleep(0.05)
        self.assertEqual(job["result"], "done")
        info = json.loads(self.ask("/api/project/video-01")[1])
        self.assertEqual((info["status"]["description"], info["status"]["presenter"]), ("ready", "none"))

    def test_other_websites_and_other_files_are_refused(self):
        self.ask("create", dict(name="video-01", text=TEXT))
        (self.projects / "video-01/assets/a.wav").write_bytes(b"0123456789")
        self.assertEqual(self.ask("save", dict(project="video-01", kind="script", text=TEXT), **{"X-Studio": "guess"})[0], 403)
        self.assertEqual(self.ask("/api/projects", Host="evil.example")[0], 403)
        for path in ("/files/video-01/script.md", "/files/video-01/assets/../script.md", "/files/video-01/assets/%2e%2e/%2e%2e/x.wav",
                     "/files/../studio/window.py", "/face/../x"):
            self.assertEqual(self.ask(path)[0], 404, path)
        self.assertEqual(self.ask("/files/video-01/assets/a.wav", Range="bytes=2-4"), (206, b"234"))
        self.assertEqual(self.ask("create", dict(name="../bad", text=TEXT))[0], 400)


if __name__ == "__main__":
    unittest.main()
