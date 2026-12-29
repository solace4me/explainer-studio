"""Make a whole video with the presenter. Run through her_video.bat.

Finished steps are kept, so running it again continues where it stopped.
"""
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import presenter_clips, render, script, voices
from studio.media import RenderError

LOG = ROOT / "reports" / "her_video_log.txt"


def note(text):
    print(text, flush=True)
    with LOG.open("a", encoding="utf-8") as log:
        log.write(text + "\n")


def stage(environment, *command):
    """Each stage is its own process, so it gives back its graphics memory."""
    python = ROOT / environment / "Scripts" / "python.exe"
    if not python.exists():
        raise RenderError(f"{environment} is missing from this folder.")
    result = subprocess.run([str(python), *map(str, command)], cwd=ROOT, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        note(result.stderr[-4000:])
        raise RenderError(f"This step stopped: {Path(command[0]).name} {command[1]}")


def her_voice():
    found = sorted((ROOT / "private" / "voice_design").glob("voice_*.name"))
    if not found:
        raise RenderError("Her voice has not been chosen yet. Run her_voice.bat first.")
    return found[0].read_text(encoding="utf-8").strip()


def main(project, only=""):
    """only: "face" makes just the presenter's clips, for the studio window."""
    project = Path(project).resolve()
    began = time.perf_counter()
    note(f"\n== {project.name} {time.strftime('%Y-%m-%d %H:%M')}")
    if not only:
        note("Step 1 of 3: her voice")
        _, scenes = render.load(project)
        name = voices.load_state(project)["voice"] or her_voice()
        stage(".venv", ROOT / "voice.py", "make", project, "--voice", name)

    note("Step 2 of 3: her face" if not only else "Preparing her speech")
    project, brand, scenes, voice, _, _, cuts, _ = render.plan(project)
    jobs = presenter_clips.jobs(project, scenes, voice, cuts, brand["fps"])
    for n, job in enumerate(jobs, 1):
        if job["clip"].exists():
            note(f"  Clip {n} of {len(jobs)} is already made.")
            for made in (job["motion"], job["clip"]):
                if made.exists():
                    made.touch()  # marks it as the one in use now
            continue
        note(f"  Clip {n} of {len(jobs)}: head movement")
        if not job["motion"].exists():
            stage(".venv-avatar", ROOT / "tools/her_clip.py", "motion", job["face"], job["speech"], job["motion"])
        note(f"  Clip {n} of {len(jobs)}: lips")
        stage(".venv-musetalk", ROOT / "tools/her_clip.py", "lips", job["motion"], job["speech"], job["clip"])

    (project / "presenter").mkdir(exist_ok=True)
    (project / "presenter" / "made.txt").write_text(presenter_clips.spoken_key(scenes, voices.load_state(project)), encoding="utf-8")
    if only:
        note(f"Her {len(jobs)} clips are ready." if jobs else "No scene shows the presenter.")
        return
    note("Step 3 of 3: the finished videos")
    for made in render.render(project, ["9x16", "16x9"]):
        note(f"  {made.name}")
    note(f"Finished in {(time.perf_counter() - began) / 60:.0f} minutes.")


if __name__ == "__main__":
    LOG.parent.mkdir(exist_ok=True)
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "projects" / "video-03", *sys.argv[2:3])
    except (RenderError, script.ScriptError) as error:
        note(f"Stopped: {error}")
        sys.exit(1)
    except Exception:
        note(traceback.format_exc())
        sys.exit(1)
