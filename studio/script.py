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


def draft(text, presenter=""):
    """Turn plain text into scenes: first paragraph hook, last takeaway, one before it solution."""
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    title = ""
    if len(blocks) > 1 and len(blocks[0].split()) <= 14 and blocks[0].strip()[-1] not in ".?!":
        title = blocks.pop(0).strip().lstrip("# ")
    if not blocks:
        raise ScriptError("Paste some text first.")
    sentences = [[x for x in re.split(r"(?<=[.?!])\s+", " ".join(b.split())) if x] for b in blocks]
    if len(sentences) == 1 and len(sentences[0]) > 3:  # one long paragraph: two sentences per scene
        flat = sentences[0]
        sentences = [flat[i:i + 2] for i in range(0, len(flat), 2)]
    out = [f"# {title or 'Untitled video'}"]
    for n, lines in enumerate(sentences):
        left = len(sentences) - n
        role = "hook" if n == 0 else "takeaway" if left == 1 else "solution" if left == 2 and len(sentences) > 3 else "story"
        shown = f"presenter: {presenter}\n" if presenter and role in ("hook", "takeaway") else ""
        out.append(f"## {role}\nheadline:\n{shown}" + "\n".join(lines))
    return "\n\n".join(out) + "\n"


def change(text, number, settings):
    """Set or clear settings of one scene (counted from 0) and leave everything else as typed."""
    rows, scene, at = text.splitlines(), -1, None
    for i, row in enumerate(rows):
        if row.strip().startswith("## "):
            scene += 1
            if scene == number:
                at = i
                break
    if at is None:
        raise ScriptError("That scene no longer exists.")
    end = at + 1
    while end < len(rows) and (not rows[end].strip() or rows[end].partition(":")[0].strip().lower() in SETTINGS):
        end += 1
    kept = [r for r in rows[at + 1:end] if r.strip() and r.partition(":")[0].strip().lower() not in settings]
    added = [f"{k}: {v}" for k, v in settings.items() if v]
    return "\n".join(rows[:at + 1] + kept + added + rows[end:]) + "\n"
