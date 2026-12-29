"""Make the thumbnails for one video. Run through thumbnails.bat."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import script, thumbnails
from studio.doodles import DoodleError
from studio.media import RenderError


def choose():
    found = sorted(p.parent for p in (ROOT / "projects").glob("*/script.md"))
    for n, folder in enumerate(found, 1):
        print(f"  {n}. {folder.name}")
    answer = input("Which video? Number: ").strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(found):
        raise RenderError("Choose a number from the list.")
    return found[int(answer) - 1]


if __name__ == "__main__":
    try:
        project = Path(sys.argv[1]) if len(sys.argv) > 1 else choose()
        made = thumbnails.make(project)
        for path in made:
            print(f"  {path.name}")
        if os.name == "nt" and "STUDIO_WINDOW" not in os.environ:
            os.startfile(made[0].parent)
    except (RenderError, DoodleError, script.ScriptError, FileNotFoundError) as error:
        sys.exit(f"Stopped: {error}")
