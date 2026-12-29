"""Small helpers around FFmpeg, shared by the rest of the studio."""
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

AUDIO = (".wav", ".m4a", ".mp3", ".aac", ".ogg", ".flac")


class RenderError(Exception):
    pass


def find_ffmpeg():
    """Make FFmpeg reachable even if this window opened with an old PATH.

    A double clicked window can miss programs installed since Windows started,
    so look up the current PATH and the usual install folders.
    """
    if os.name != "nt" or (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return
    import winreg
    folders = []
    for root, key in ((winreg.HKEY_CURRENT_USER, "Environment"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
        try:
            with winreg.OpenKey(root, key) as handle:
                folders += os.path.expandvars(winreg.QueryValueEx(handle, "Path")[0]).split(os.pathsep)
        except OSError:
            pass
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    folders += [str(winget / "Links"), r"C:\ffmpeg\bin", r"C:\Program Files\ffmpeg\bin"]
    folders += [str(p.parent) for p in (winget / "Packages").glob("*FFmpeg*/*/bin/ffmpeg.exe")]
    for folder in folders:
        if folder and (Path(folder) / "ffmpeg.exe").exists() and (Path(folder) / "ffprobe.exe").exists():
            os.environ["PATH"] += os.pathsep + folder
            return


find_ffmpeg()


def run(args, cwd=None, limit=300):
    """Run a tool. If it freezes, stop it after `limit` seconds and try once more."""
    for attempt in (1, 2):
        try:
            result = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                    encoding="utf-8", errors="replace", timeout=limit)
            break
        except subprocess.TimeoutExpired:
            if attempt == 2:
                raise RenderError(f"{args[0]} stopped answering twice. Restart the laptop, then run this step again. Finished parts are kept.")
            print(f"  {args[0]} stopped answering, so it is being started again.", flush=True)
    if result.returncode:
        raise RenderError(f"{args[0]} failed:\n" + "\n".join(result.stderr.strip().splitlines()[-8:]))
    return result


def ffmpeg(*args, cwd=None, limit=300):
    return run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *args], cwd, limit)


def even_sound(audio, target, loudness=-14):
    """Bring speech to the usual loudness for online video, on its own, without any picture.

    FFmpeg's loudnorm filter is not used: on this laptop it froze on some recordings.
    """
    log = ffmpeg("-i", audio, "-vn", "-af", "volumedetect", "-f", "null", "-", limit=60).stderr
    usual, top = (float(re.search(rf"{name}_volume: (-?[\d.]+)", log).group(1)) for name in ("mean", "max"))
    gain = min(loudness - 2 - usual, 6 - top)  # speech measures about 2 dB louder than its plain average
    ffmpeg("-i", audio, "-vn", "-af", f"volume={gain:.1f}dB,alimiter=limit=0.84:level=false", "-ar", "48000",
           "-c:a", "aac", "-b:a", "192k", target, limit=60)


def join(video, audio, target, seconds, note="", loudness=-14):
    """Put speech on a silent video. The sound is made first, then both are only copied."""
    target = Path(target)
    sound = target.with_name(f"sound_{target.stem}.m4a")
    part = target.with_name(f"part_{target.name}")
    try:
        even_sound(audio, sound, loudness)
        ffmpeg("-i", video, "-i", sound, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-t", f"{seconds:.3f}",
               "-movflags", "+faststart", *(["-metadata", f"comment={note}"] if note else []), part, limit=90)
        part.replace(target)
    finally:
        sound.unlink(missing_ok=True)
        part.unlink(missing_ok=True)


def need_ffmpeg():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise RenderError("FFmpeg was not found. See 'What you need' in README.md.")


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).stdout
    return float(out.strip())


def listen(path, total):
    """Return when speech starts, when it ends, and the pauses in between."""
    log = ffmpeg("-i", path, "-vn", "-af", "silencedetect=noise=-38dB:d=0.3", "-f", "null", "-").stderr
    starts = [max(0.0, float(x)) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    quiet = list(zip(starts, ends + [total] * (len(starts) - len(ends))))
    first, last = 0.0, total
    if quiet and quiet[0][0] <= 0.05:
        first = quiet.pop(0)[1]
    if quiet and quiet[-1][1] >= total - 0.1:
        last = quiet.pop()[0]
    return (first, last, quiet) if last - first > 1 else (0.0, total, [])
