"""Where each picture came from, known by its exact content and never by its file name.

Every picture the studio makes is written down in brand/made.json with a
fingerprint of its content. A file that was brought in, or changed afterwards,
has another fingerprint, so it is not taken for the studio's own work.
"""
import hashlib
import json
from datetime import date
from pathlib import Path

from . import diagrams, icons

ROOT = Path(__file__).resolve().parent.parent
MADE = ROOT / "brand" / "made.json"
KINDS = {
    "hand": ("Drawing made by hand for this project", "Yours"),
    "icons": ("Drawing built from the studio's own icons", "Yours"),
    "diagram": ("Diagram made by the studio from your words", "Yours"),
    "traced": ("Drawing made with the picture model and traced by the studio", "Made with FLUX.2 klein 4B"),
    "face": ("Presenter", "Made with FLUX.2 klein 4B"),
}


def mark(path):
    """A fingerprint of the content. Git may change the line endings of an .svg, which does not make it another picture."""
    data = Path(path).read_bytes()
    if Path(path).suffix.lower() == ".svg":
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:20]


def known():
    try:
        return json.loads(MADE.read_text(encoding="utf-8")) if MADE.exists() else {}
    except ValueError:
        return {}


def remember(kind, *paths):
    """Write down that the studio made these files."""
    paths = [p for p in paths if Path(p).resolve().is_relative_to(ROOT)]  # not for tries in temporary folders
    found = known()
    before = len(found)
    for path in paths:
        found.setdefault(mark(path), dict(kind=kind, name=Path(path).name, date=str(date.today())))
    if len(found) > before:
        part = MADE.with_name("part_made.json")
        part.write_text(json.dumps(found, indent=1, sort_keys=True), encoding="utf-8")
        part.replace(MADE)


def rebuilt(path):
    """The kind, when the studio's own code draws exactly this file again. Then no record is needed."""
    if path.suffix.lower() != ".svg":
        return ""
    text = path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8", "replace")
    try:
        typed = diagrams.typed(text)
        if typed[0] and diagrams.build(typed[0], typed[1].splitlines()) == text:
            return "diagram"
        if path.stem.startswith("drawing_"):
            names = path.stem.removeprefix("drawing_")
            sign = next((m for m in icons.MARKS if names.endswith("_" + m)), "")
            names = names.removesuffix("_" + sign) if sign else names
            if icons.build(">".join(names.split("_to_")) + (f"!{sign}" if sign else "")) == text:
                return "icons"
    except Exception:  # someone else's file can hold anything, and then it is simply not ours
        pass
    return ""


def origin(path):
    """One of KINDS, or nothing when the studio cannot show that it made this file."""
    path = Path(path)
    if not path.is_file():
        return ""
    return known().get(mark(path), {}).get("kind", "") or rebuilt(path)
