"""Explainer Studio.

  python make.py check projects/video-01     check the script and its length
  python make.py render projects/video-01    make the videos
"""
import argparse
import sys
from pathlib import Path

from studio import render, script, timing


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["check", "render"])
    p.add_argument("project", type=Path)
    p.add_argument("--format", choices=["9x16", "16x9", "both"], default="both")
    args = p.parse_args()
    try:
        if args.action == "check":
            title, scenes = render.load(args.project)
            count = len(timing.flatten(scenes))
            print(f"{title}: {len(scenes)} scenes, {count} words, about {count / 150 * 60:.0f} s when spoken")
        else:
            render.render(args.project, ["9x16", "16x9"] if args.format == "both" else [args.format])
    except (render.RenderError, script.ScriptError) as error:
        sys.exit(f"Stopped: {error}")


if __name__ == "__main__":
    main()
