"""Voice profiles, and the cloned voice clips that belong to each project.

A profile is a short recording plus its exact words, kept in private/voices/.
A project keeps every clip it has made. A clip is found by its voice and its
words, so editing one line only needs one new clip, and undoing the edit finds
the old clip again.
"""
import hashlib
import json
import re
import wave
from datetime import date
from pathlib import Path

from . import timing
from .media import RenderError, duration, ffmpeg, fingerprint, listen

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ROOT / "private" / "voices"
PRONUNCIATION = ROOT / "brand" / "pronunciation.json"
LEAD, LINE_GAP, SCENE_GAP, TAIL = 0.3, 0.45, 0.7, 1.0


# Profiles

def names():
    return sorted(p.parent.name for p in PROFILES.glob("*/profile.json"))


def profile(name):
    folder = PROFILES / name
    if not (folder / "profile.json").exists():
        known = ", ".join(names()) or "none yet"
        raise RenderError(f"There is no voice called '{name}'. Saved voices: {known}.")
    return {"name": name, "sample": folder / "sample.wav",
            "words": (folder / "sample.txt").read_text(encoding="utf-8").strip(),
            "id": json.loads((folder / "profile.json").read_text(encoding="utf-8"))["id"]}


def check_sample(path):
    """Return (problems, warnings) for a recording."""
    total = duration(path)
    first, last, _ = listen(path, total)
    log = ffmpeg("-i", path, "-vn", "-ac", "1", "-af", "astats=measure_perchannel=none", "-f", "null", "-").stderr

    def level(label):
        found = re.search(label + r" dB: (-?[\d.]+|-?inf)", log)
        return float(found.group(1)) if found else -100.0

    problems, warnings = [], []
    if last - first < 8:
        problems.append(f"it has only {last - first:.0f} seconds of speech. Record 10 to 30 seconds.")
    if total > 35:
        problems.append(f"it is {total:.0f} seconds long. Keep it under 30 seconds.")
    if level("Peak level") > -0.3:
        problems.append("it is distorted because it is too loud. Move back from the microphone.")
    if level("RMS level") < -45:
        problems.append("it is too quiet. Move closer to the microphone.")
    if level("Noise floor") > -45:
        warnings.append("there is background noise. A quieter room will give a cleaner voice.")
    return problems, warnings


def add(name, recording, words, consent):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,40}", name):
        raise RenderError("Use only letters, numbers, - and _ in a voice name.")
    folder = PROFILES / name
    if (folder / "profile.json").exists():
        raise RenderError(f"'{name}' already exists. Choose a new name, so older videos keep their voice.")
    if not consent:
        raise RenderError("A voice needs the speaker's permission. Nothing was saved.")
    if not Path(recording).is_file():
        raise RenderError(f"{recording} was not found.")
    problems, warnings = check_sample(recording)
    if problems:
        raise RenderError("This recording cannot be used: " + " Also, ".join(problems))
    folder.mkdir(parents=True, exist_ok=True)
    sample = folder / "sample.wav"
    ffmpeg("-i", recording, "-vn", "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", sample)
    (folder / "sample.txt").write_text(words.strip() + "\n", encoding="utf-8")
    ident = hashlib.sha256((fingerprint(sample) + words.strip()).encode()).hexdigest()[:12]
    (folder / "profile.json").write_text(json.dumps(
        {"id": ident, "created": str(date.today()), "consent": f"Confirmed on {date.today()}"}, indent=1),
        encoding="utf-8")
    return warnings


# Project clips

def load_state(project):
    path = project / "voice" / "voice.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"use": "recording", "voice": "", "clips": {}}


def save_state(project, state):
    path = project / "voice" / "voice.json"
    path.parent.mkdir(exist_ok=True)
    part = path.with_suffix(".tmp")
    part.write_text(json.dumps(state, indent=1), encoding="utf-8")
    part.replace(path)


def script_lines(scenes):
    return [(s, l, text) for s, scene in enumerate(scenes) for l, text in enumerate(scene.lines)]


def spoken(text):
    """Apply saved pronunciations. Captions always keep the script's spelling."""
    if PRONUNCIATION.exists():
        for word, say in json.loads(PRONUNCIATION.read_text(encoding="utf-8")).items():
            text = re.sub(rf"\b{re.escape(word)}\b", lambda _: say, text, flags=re.IGNORECASE)
    return text


def clip_key(voice, text):
    return hashlib.sha256(f"{voice['id']}|{spoken(text)}".encode()).hexdigest()[:16]


def chosen_clip(project, state, voice, text):
    entry = state["clips"].get(clip_key(voice, text))
    if entry:
        path = project / "voice" / entry["files"][entry["chosen"]]
        if path.exists():
            return path
    return None


def missing(project, scenes, state, voice):
    lines = script_lines(scenes)
    return [n for n, (_, _, text) in enumerate(lines, 1) if not chosen_clip(project, state, voice, text)]


def add_take(project, state, voice, text, write):
    """write(path) must create the clip. The newest take becomes the chosen one."""
    key = clip_key(voice, text)
    entry = state["clips"].setdefault(key, {"text": text, "voice": voice["name"], "files": [], "chosen": -1})
    name = f"{key}_{len(entry['files']) + 1}.wav"
    (project / "voice").mkdir(exist_ok=True)
    try:
        write(project / "voice" / name)
    except BaseException:
        if not entry["files"]:
            del state["clips"][key]
        raise
    entry["files"].append(name)
    entry["chosen"] = len(entry["files"]) - 1
    save_state(project, state)


def pick_take(project, state, voice, text, step):
    entry = state["clips"].get(clip_key(voice, text))
    if not entry or not 0 <= entry["chosen"] + step < len(entry["files"]):
        raise RenderError("There is no other version of that line to go to.")
    entry["chosen"] += step
    save_state(project, state)
    return entry["chosen"] + 1, len(entry["files"])


def narration(project, scenes, build):
    """Join the chosen clips into one track and time every word inside its clip."""
    from . import word_times
    state = load_state(project)
    voice = profile(state["voice"])
    gaps = missing(project, scenes, state, voice)
    if gaps:
        raise RenderError(f"No cloned voice yet for line {', '.join(map(str, gaps))}. Create the voice first.")
    words = timing.flatten(scenes)
    lines = script_lines(scenes)
    rate, sound, at, heard = None, bytearray(), 0.0, 0

    def silence(seconds):
        sound.extend(b"\0\0" * round(seconds * rate))

    for n, (s, l, text) in enumerate(lines):
        clip = chosen_clip(project, state, voice, text)
        with wave.open(str(clip), "rb") as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1 or (rate and w.getframerate() != rate):
                raise RenderError(f"{clip.name} has an unexpected audio format.")
            if rate is None:
                rate = w.getframerate()
                silence(LEAD)
            frames = w.readframes(w.getnframes())
        at = len(sound) / 2 / rate
        sound.extend(frames)
        first, last, pauses = listen(clip, len(frames) / 2 / rate)
        here = [w for w in words if (w.scene, w.line) == (s, l)]
        exact = word_times.saved(project, clip, len(here))
        if exact:
            heard += 1
            for w, (a, b) in zip(here, exact):
                w.start, w.end = at + a, at + b
        else:
            timing.fit_pauses(here, at + first, at + last, [(at + a, at + b) for a, b in pauses])
        if n + 1 < len(lines):
            silence(LINE_GAP if lines[n + 1][0] == s else SCENE_GAP)
    silence(TAIL)
    path = build / "narration.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(sound))
    return path, words, f"cloned voice '{voice['name']}', exact word times for {heard} of {len(lines)} lines"
