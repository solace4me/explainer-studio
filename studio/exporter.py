"""Put the finished files of one video together in one folder, ready to upload."""
import json
import shutil
import time
from pathlib import Path

from .media import RenderError


LABELS = ("YouTube wide video.mp4", "YouTube wide captions.srt", "Shorts and Reels tall video.mp4", "Shorts and Reels tall captions.srt",
          "YouTube thumbnail.jpg", "Shorts and Reels cover.jpg", "Titles and description.txt", "Rights record.txt")


def target(name):
    return Path.home() / "Videos" / "Explainer Studio" / name


def files(project, ending, number):
    """(where it is, its clear new name) for everything that exists."""
    name, exports = project.name, project / "exports"
    found = [(exports / f"{name}_16x9{ending}.mp4", LABELS[0]),
             (exports / f"{name}_16x9{ending}.srt", LABELS[1]),
             (exports / f"{name}_9x16{ending}.mp4", LABELS[2]),
             (exports / f"{name}_9x16{ending}.srt", LABELS[3]),
             (exports / f"{name}_thumbnail_{number}_16x9.jpg", LABELS[4]),
             (exports / f"{name}_thumbnail_{number}_9x16.jpg", LABELS[5]),
             (project / "description.txt", LABELS[6]),
             (project / "rights.txt", LABELS[7])]
    return [(path, f"{name} {label}") for path, label in found if path.exists()]


def export(project, ending, number, folder=None):
    folder = folder or target(project.name)
    chosen = files(project, ending, number)
    if not any(p.suffix == ".mp4" for p, _ in chosen):
        raise RenderError("Make the video first, in step 4.")
    folder.mkdir(parents=True, exist_ok=True)
    record = project / "exports" / "exported.json"
    before = json.loads(record.read_text(encoding="utf-8"))["files"] if record.exists() else []
    names = {name for _, name in chosen}
    for name in {*before, *(f"{project.name} {label}" for label in LABELS)} - names:
        if (folder / name).exists():  # from an earlier export, so it must not sit beside the new files
            (folder / "Older files").mkdir(exist_ok=True)
            (folder / name).replace(folder / "Older files" / name)
            print(f"  Moved to Older files: {name}", flush=True)
    for path, name in chosen:
        shutil.copy2(path, folder / name)
        print(f"  {name}", flush=True)
    record.write_text(
        json.dumps(dict(folder=str(folder), files=[n for _, n in chosen], when=time.time())), encoding="utf-8")
    return folder
