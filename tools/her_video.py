"""Make a whole video with the presenter. Run through her_video.bat.

Finished steps are kept, so running it again continues where it stopped.
"""
import csv
import re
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


NO_MEMORY = ("unable to allocate", "memoryerror", "out of memory", "not enough memory", "paging file is too small", "bad allocation")


def free_memory():
    """Free memory in GB that Windows can still give to programs, or None if unknown."""
    if sys.platform != "win32":
        return None
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("total", "free", "limit", "left", "a", "b", "c")]
    status = Status()
    status.size = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return min(status.free, status.left) / 2 ** 30


def biggest(most=3):
    """The programs that use the most memory now, so it is clear what to close."""
    if sys.platform != "win32":
        return ""
    try:
        rows = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace", timeout=20,
                              stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return used_by(rows, most)


def used_by(rows, most=3):
    total = {}
    for row in csv.reader(rows.splitlines()):
        if len(row) >= 5:
            name = re.sub(r"\.exe$", "", row[0], flags=re.IGNORECASE)
            total[name] = total.get(name, 0) + int(re.sub(r"\D", "", row[4]) or 0) / 2 ** 20
    # Programs that belong to Windows or to this studio cannot be closed.
    keep = {"memory compression", "system", "svchost", "explorer", "dwm", "registry", "python"}
    found = sorted((x for x in total.items() if x[0].lower() not in keep and x[1] >= 0.3), key=lambda x: -x[1])[:most]
    return ", ".join(f"{name} {size:.1f} GB" for name, size in found)


def stage(environment, *command):
    """Each stage is its own process, so it gives back its graphics memory."""
    python = ROOT / environment / "Scripts" / "python.exe"
    if not python.exists():
        raise RenderError(f"{environment} is missing from this folder.")
    for attempt in (1, 2):
        free = free_memory()
        if free is not None and free < 4:
            users = biggest()
            note(f"  Only {free:.1f} GB of memory is free." + (f" Using the most: {users}." if users else "") + " Closing those will make this faster and safer.")
        result = subprocess.run([str(python), *map(str, command)], cwd=ROOT, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace")
        if not result.returncode:
            return
        with LOG.open("a", encoding="utf-8") as log:  # the long version is only for the log
            log.write(result.stderr[-8000:] + f"\nExit code {result.returncode & 0xFFFFFFFF:#x}, {free or 0:.1f} GB was free before it.\n")
        # Windows can also end a program without any error message. With little memory free, that is the usual reason.
        silent = "Traceback" not in result.stderr and "Error" not in result.stderr
        full = silent or any(sign in result.stderr.lower() for sign in NO_MEMORY)
        if full and attempt == 1:
            note(("  That step ended without a reason, most likely because of memory." if silent else "  The laptop ran out of memory.") + " Waiting 20 seconds, then trying once more.")
            time.sleep(20)
            continue
        if full:
            users = biggest()
            raise RenderError("The laptop ran out of memory twice. " + (f"Using the most now: {users}. " if users else "") + "Close other programs, such as browser tabs, editors, the Claude app and other AI tools, "
                              "then click the same button again. Finished parts are kept.")
        last = (result.stderr.strip().splitlines() or ["no message"])[-1]
        raise RenderError(f"This step stopped: {Path(command[0]).name} {command[1]}. {last[:300]} Details are in reports\\her_video_log.txt.")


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
