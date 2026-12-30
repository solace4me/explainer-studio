"""One test for each weakness that was found in the review of December 2026."""
import os
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from studio import cloner, exporter, script, thumbnails, window, word_times
from studio.media import RenderError
from tools import her_video

TEXT = "# T\n## hook\nheadline: Is it real?\nHello there.\n## takeaway\nMore words.\n"


class WordTimeTests(unittest.TestCase):
    def test_words_become_the_numbers_whisper_knows(self):
        self.assertEqual(word_times.pieces(" Hello there, don't"), [2425, 456, 11, 500, 380])

    def test_word_edges_move_to_the_real_silences_and_stay_in_order(self):
        times = word_times.settle([(0, .5), (.5, 1.6), (1.6, 1.64), (1.64, 3)], .2, 2.8, [(1.0, 1.4)], ["So", "stop", "immediately", "now."])
        self.assertEqual((times[0][0], times[-1][1]), (.2, 2.8))
        self.assertIn(1.4, [a for a, _ in times])
        self.assertTrue(all(a < b for a, b in times) and all(x[1] <= y[0] for x, y in zip(times, times[1:])))

    def test_a_new_recording_is_never_shown_with_old_times(self):
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "voice" / "a.wav"
            clip.parent.mkdir()
            clip.write_bytes(b"one")
            (clip.parent / "times.json").write_text('{"a.wav": {"mark": "%s", "words": [[0, 1]]}}' % word_times.fingerprint(clip), encoding="utf-8")
            self.assertEqual(word_times.saved(Path(folder), clip, 1), [[0, 1]])
            self.assertIsNone(word_times.saved(Path(folder), clip, 2))
            clip.write_bytes(b"two")
            self.assertIsNone(word_times.saved(Path(folder), clip, 1))


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = self.root / "video-01"
        for part in ("assets/svg", "exports"):
            (self.project / part).mkdir(parents=True)
        (self.project / "script.md").write_text(TEXT, encoding="utf-8")
        patch = mock.patch.object(window, "PROJECTS", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def file(self, place, when, data=b"x"):
        path = self.project / place
        path.write_bytes(data)
        os.utime(path, (when, when))

    def test_a_new_recording_or_script_makes_finished_work_outdated(self):
        os.utime(self.project / "script.md", (2e9, 2e9))
        self.file("assets/voice.wav", 2e9)
        for name in ("9x16.mp4", "16x9.mp4", "thumbnail_1_16x9.jpg", "thumbnail_1_9x16.jpg"):
            self.file(f"exports/video-01_{name}", 2e9 + 10)
        status = window.details("video-01")["status"]
        self.assertEqual((status["video"], status["thumbnails"]), ("ready", "ready"))
        self.file("assets/voice.wav", 2e9 + 20)
        self.assertEqual(window.details("video-01")["status"]["video"], "old")
        os.utime(self.project / "script.md", (2e9 + 20, 2e9 + 20))
        self.assertEqual(window.details("video-01")["status"]["thumbnails"], "old")

    def test_exporting_again_never_leaves_an_old_video_beside_the_new_one(self):
        out = self.root / "out"
        for name in ("16x9.mp4", "9x16.mp4"):
            self.file(f"exports/video-01_{name}", 1e9)
        exporter.export(self.project, "", 1, out)
        (out / "my notes.txt").write_text("mine", encoding="utf-8")
        (self.project / "exports/video-01_9x16.mp4").unlink()
        exporter.export(self.project, "", 1, out)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["Older files", "my notes.txt", "video-01 YouTube wide video.mp4"])
        self.assertTrue((out / "Older files" / "video-01 Shorts and Reels tall video.mp4").exists())

    def test_an_empty_thumbnail_file_counts_as_none(self):
        (self.project / "thumbnail.txt").write_text("\n \n", encoding="utf-8")
        self.assertEqual(thumbnails.read(self.project, script.parse(TEXT)[1])[0]["text"], "Is it real?")

    def test_a_still_picture_works_in_a_thumbnail(self):
        seen = []
        self.file("assets/only.png", 1e9)
        (self.project / "thumbnail.txt").write_text("text: Look *here*\nimage: only.png\n", encoding="utf-8")
        with mock.patch.object(thumbnails, "ffmpeg", lambda *a, **k: seen.append([str(x) for x in a])), \
                mock.patch.object(thumbnails, "need_ffmpeg", lambda: None):
            thumbnails.make(self.project)
        self.assertEqual(len(seen), 2)
        self.assertTrue(all(any(x.endswith("only.png") for x in call) for call in seen))

    def test_a_bad_recording_is_never_saved(self):
        sound = [0.0] * 100
        torch = types.SimpleNamespace(cuda=types.SimpleNamespace(OutOfMemoryError=MemoryError))
        written = []
        speaker = cloner.Cloner()
        speaker.model = types.SimpleNamespace(generate_voice_clone=lambda **k: ([sound], 24000))
        speaker.prompts["v"] = object()
        with mock.patch.dict(sys.modules, torch=torch, soundfile=types.SimpleNamespace(write=lambda *a, **k: written.append(a))):
            with self.assertRaises(cloner.BadTake):
                speaker.speak(dict(id="v"), "This is a normal line of words.", self.root / "a.wav")
        self.assertEqual(written, [])

    def test_stop_during_the_start_of_a_step_still_stops_it(self):
        jobs, real, made = window.Jobs(), subprocess.Popen, []

        def slow(*args, **kwargs):
            threading.Thread(target=jobs.stop).start()  # Stop is pressed while the program is starting
            threading.Event().wait(0.3)
            made.append(real(*args, **kwargs))
            return made[0]

        with mock.patch.object(window.subprocess, "Popen", slow), mock.patch.object(window.os, "name", "posix"):
            jobs.work([("Long step", [sys.executable, "-c", "import time; time.sleep(30)"]), ("Next", [sys.executable, "-c", "1"])])
        self.assertEqual((len(made), jobs.state["result"]), (1, "stopped"))

    def test_too_little_memory_is_tried_again_and_then_explained(self):
        python = self.root / "env" / "Scripts" / "python.exe"
        python.parent.mkdir(parents=True)
        python.write_bytes(b"")
        answers = [types.SimpleNamespace(returncode=1, stderr="ArrayMemoryError: Unable to allocate 915. KiB")] * 2
        with mock.patch.object(her_video, "ROOT", self.root), mock.patch.object(her_video, "LOG", self.root / "log.txt"), \
                mock.patch.object(her_video.time, "sleep"), mock.patch.object(her_video.subprocess, "run", side_effect=answers) as run:
            with self.assertRaisesRegex(RenderError, "ran out of memory twice"):
                her_video.stage("env", "her_clip.py", "motion")
        self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
