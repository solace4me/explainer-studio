"""Remember what happened to each video after posting, and find past videos again."""
import json
import re
from datetime import date

from . import script
from .media import RenderError

EMPTY = dict(posted="", links="", views=None, watched=None, notes="")


def load(project):
    path = project / "notes.json"
    try:
        found = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        found = {}
    return {**EMPTY, **{k: v for k, v in found.items() if k in EMPTY}}


def number(value, name, most):
    text = str(value if value is not None else "").replace(",", "").replace("%", "").replace(" ", "")
    if not text:
        return None
    if not re.fullmatch(r"\d+(\.\d+)?", text) or float(text) > most:
        raise RenderError(f"{name} must be a number" + (" from 0 to 100." if most == 100 else ", such as 1250."))
    return round(float(text), 1) if most == 100 else int(float(text))


def save(project, given):
    posted = str(given.get("posted", "")).strip()
    if posted:
        try:
            posted = date.fromisoformat(posted).isoformat()
        except ValueError:
            raise RenderError("The date must look like 2026-12-31.")
    entry = dict(posted=posted, links=str(given.get("links", "")).strip()[:2000], views=number(given.get("views"), "Views", 10 ** 11),
                 watched=number(given.get("watched"), "Average watched", 100), notes=str(given.get("notes", "")).strip()[:5000])
    (project / "notes.json").write_text(json.dumps(entry, indent=1, ensure_ascii=False), encoding="utf-8")


def entry(project):
    """One video for the library, with all the words that a search looks at."""
    text = (project / "script.md").read_text(encoding="utf-8-sig")
    try:
        title, scenes = script.parse(text)
    except script.ScriptError:
        title, scenes = project.name, []
    known = load(project)
    hook = next((" ".join(s.lines) for s in scenes if s.role == "hook"), "")
    about = project / "description.txt"
    words = " ".join([project.name, title or "", *(f"{s.headline} {' '.join(s.lines)}" for s in scenes), known["notes"], known["links"],
                      about.read_text(encoding="utf-8-sig") if about.exists() else ""])
    return dict(name=project.name, title=title or project.name, hook=hook, words=words.lower(),
                **{k: known[k] for k in ("posted", "views", "watched", "notes")})
