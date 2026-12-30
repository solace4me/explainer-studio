"""Listen to one video's voice, so each caption word lights up exactly when it is spoken.

  word_times.py PROJECT

If listening is not possible, the captions keep their estimated times and nothing stops.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("USE_TF", "0")

from studio import render, voices, word_times


def main(project):
    project = Path(project).resolve()
    _, scenes = render.load(project)
    if voices.load_state(project)["use"] != "clone":
        print("This video uses your own recording, so its captions are timed from the pauses.")
        return
    if not word_times.ready():
        print("The listening model is not on this laptop, so caption times are estimated.")
        return
    done, lines = word_times.hear_project(project, scenes)
    print(f"Exact word times for {done} of {lines} lines.")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as error:
        print(f"Caption times will be estimated this time, because listening did not work: {error}")
