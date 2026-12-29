"""Read a project's script.md: scenes, their settings and their spoken lines."""
import re
from dataclasses import dataclass, field

ROLES = ("hook", "story", "solution", "takeaway")
SETTINGS = ("headline", "image", "motion", "presenter")
MOTIONS = ("in", "out", "none")


class ScriptError(Exception):
    pass


@dataclass
class Scene:
    role: str
    headline: str = ""
    image: str = ""
    motion: str = "in"
    presenter: str = ""
    lines: list = field(default_factory=list)


def parse(text):
    title, scenes = "", []
    for number, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("## "):
            role = line[3:].strip().lower()
            if role not in ROLES:
                raise ScriptError(f"Line {number}: '{role}' is not a scene role. Use one of: {', '.join(ROLES)}.")
            scenes.append(Scene(role))
            continue
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        if not scenes:
            raise ScriptError(f"Line {number}: add a scene heading such as '## hook' before this text.")
        key, colon, value = line.partition(":")
        if colon and key.strip().lower() in SETTINGS and not scenes[-1].lines:
            setattr(scenes[-1], key.strip().lower(), value.strip())
        else:
            scenes[-1].lines.append(line)
    if not scenes:
        raise ScriptError("The script has no scenes. Start one with '## hook'.")
    for i, scene in enumerate(scenes, 1):
        if not scene.lines:
            raise ScriptError(f"Scene {i} ({scene.role}) has no spoken text.")
        if scene.presenter and not re.fullmatch(r"[a-z0-9_]+", scene.presenter):
            raise ScriptError(f"Scene {i}: presenter must be a face name such as face_1.")
        if scene.motion not in MOTIONS:
            raise ScriptError(f"Scene {i}: motion must be one of: {', '.join(MOTIONS)}.")
    return title, scenes
