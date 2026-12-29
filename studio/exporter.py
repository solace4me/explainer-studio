"""Put the finished files of one video together in one folder, ready to upload."""
import json
import shutil
import time
from pathlib import Path

from .media import RenderError


def target(name):
    return Path.home() / "Videos" / "Explainer Studio" / name


def files(project, ending, number):
    """(where it is, its clear new name) for everything that exists."""
    name, exports = project.name, project / "exports"
    found = [(exports / f"{name}_16x9{ending}.mp4", "YouTube wide video.mp4"),
             (exports / f"{name}_16x9{ending}.srt", "YouTube wide captions.srt"),
             (exports / f"{name}_9x16{ending}.mp4", "Shorts and Reels tall video.mp4"),
             (exports / f"{name}_9x16{ending}.srt", "Shorts and Reels tall captions.srt"),
             (exports / f"{name}_thumbnail_{number}_16x9.jpg", "YouTube thumbnail.jpg"),
             (exports / f"{name}_thumbnail_{number}_9x16.jpg", "Shorts and Reels cover.jpg"),
             (project / "description.txt", "Titles and description.txt")]
    return [(path, f"{name} {label}") for path, label in found if path.exists()]


def export(project, ending, number, folder=None):
    folder = folder or target(project.name)
    chosen = files(project, ending, number)
    if not any(p.suffix == ".mp4" for p, _ in chosen):
        raise RenderError("Make the video first, in step 4.")
    folder.mkdir(parents=True, exist_ok=True)
    for path, name in chosen:
        shutil.copy2(path, folder / name)
        print(f"  {name}", flush=True)
    (project / "exports" / "exported.json").write_text(
        json.dumps(dict(folder=str(folder), files=[n for _, n in chosen], when=time.time())), encoding="utf-8")
    return folder
