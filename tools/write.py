"""Let the writing helper fill in words for one video.

  write.py setup                 download the small engine (asked for in the window first)
  write.py scenes PROJECT        empty headlines, and drawings for each scene
  write.py diagram PROJECT SCENE [WISH]   one diagram idea for a scene, counted from 0
  write.py thumbnails PROJECT    three thumbnail texts
  write.py description PROJECT   titles, description, caption and hashtags
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import script, window, writer
from studio.media import RenderError

if __name__ == "__main__":
    try:
        kind = sys.argv[1]
        if kind == "setup":
            writer.setup()
        else:
            project = Path(sys.argv[2]).resolve()
            draw = lambda spec: window.built(project, spec)
            try:
                with writer.Writer() as helper:
                    print("Reading the script and writing...", flush=True)
                    if kind == "scenes":
                        writer.fill_scenes(project, helper, draw)
                    elif kind == "diagram":
                        writer.suggest_diagram(project, helper, int(sys.argv[3]), " ".join(sys.argv[4:]))
                    elif kind == "thumbnails":
                        writer.fill_thumbnails(project, helper)
                    elif kind == "description":
                        writer.fill_description(project, helper)
            except RenderError as problem:  # the helper itself failed: go on without it instead of stopping everything
                if kind == "diagram":
                    raise
                print(f"  {problem}\n  Going on without the writing helper.", flush=True)
                if kind == "scenes":
                    writer.fill_scenes(project, None, draw)
                elif kind == "description" and not (project / "description.txt").exists():
                    window.describe.save(project, *script.parse((project / "script.md").read_text(encoding="utf-8-sig")))
            print("Saved. Please read it before you use it.", flush=True)
    except (RenderError, script.ScriptError, OSError) as error:
        sys.exit(f"Stopped: {error}")
