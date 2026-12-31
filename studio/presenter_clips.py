"""Find which scenes show the presenter and which of her clips still need making.

A clip belongs to one face and one exact piece of the narration, so changing
her words makes a new clip and leaves the old one alone.
"""
import hashlib
import json
from pathlib import Path

from . import cartoon
from .media import RenderError, ffmpeg, fingerprint

FACES = Path(__file__).resolve().parent.parent / "private" / "person" / "faces"
METHOD = 2  # raise this when the way she is drawn changes


def portrait(name, together=False):
    """Her photo. With a drawing beside her she needs the one on the plain brand colour."""
    if cartoon.is_cartoon(name):
        return cartoon.picture(name)
    if together:
        path = FACES / f"{name}_navy.png"
        if path.exists():
            return path
        raise RenderError(f"'{name}' cannot be shown together with a drawing yet. Choose another look, or remove the drawing from that scene.")
    for path in (FACES / f"{name}_relaxed.png", FACES / f"{name}.png"):
        if path.exists():
            return path
    raise RenderError(f"There is no presenter called '{name}'.")


def needs_clip(scene):
    """A cartoon is drawn while the video is made, so only the other presenters need clips."""
    return bool(scene.presenter) and not cartoon.is_cartoon(scene.presenter)


def jobs(project, scenes, voice, cuts, fps):
    """One entry per presenter scene, with its speech saved as a small wav file."""
    found = []
    for i, scene in enumerate(scenes):
        if not needs_clip(scene):
            continue
        face = portrait(scene.presenter, bool(scene.image))
        folder = project / "presenter"
        folder.mkdir(exist_ok=True)
        part = folder / "speech_part.wav"
        ffmpeg("-i", voice, "-ss", f"{cuts[i] / fps:.6f}", "-t", f"{(cuts[i + 1] - cuts[i]) / fps:.6f}", "-vn",
               "-ac", "1", "-ar", "24000", "-map_metadata", "-1", "-fflags", "+bitexact", "-c:a", "pcm_s16le", part)
        key = hashlib.sha256(json.dumps([METHOD, fingerprint(face), fingerprint(part)]).encode()).hexdigest()[:16]
        speech = folder / f"{key}.wav"
        part.replace(speech)
        found.append(dict(scene=i, face=face, speech=speech, motion=folder / f"{key}_motion.mp4",
                          clip=folder / f"{key}.mp4"))
    return found


def spoken_key(scenes, state):
    """Changes only when her words, her look or the chosen voice takes change, not when a headline does."""
    parts = [[s.presenter if needs_clip(s) else "", s.lines] + (["together"] if needs_clip(s) and s.image else []) for s in scenes]
    takes = sorted((k, v["chosen"]) for k, v in state["clips"].items())
    return hashlib.sha256(json.dumps([METHOD, parts, state["use"], state["voice"], takes]).encode()).hexdigest()[:16]


def ready(project, scenes, voice, cuts, fps):
    found = jobs(project, scenes, voice, cuts, fps)
    waiting = [str(j["scene"] + 1) for j in found if not j["clip"].exists()]
    if waiting:
        raise RenderError(f"The presenter is not ready for scene {', '.join(waiting)}. Make her clips first, in the studio window or with her_video.bat.")
    return {j["scene"]: j["clip"] for j in found}
