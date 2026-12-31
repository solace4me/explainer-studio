"""Draw a new doodle for one scene: doodle.py PROJECT SCENE "what to draw"

The picture tool makes three line drawings. Each is traced into strokes, so it
can draw itself on screen. They wait in assets/options until one is chosen.
"""
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import person
from studio import pictures, script, tracing, writer

STYLE = ("Minimal line drawing of {idea}. Flat front view, a few large simple shapes. Thick, clean, even white outlines on a completely "
         "flat, solid dark navy blue background. Everything is white, except that one small important part may be bright cyan. Only "
         "outlines, nothing is filled in. Very large and centred, filling most of the picture. No shading, no letters, no numbers, "
         "no frame.")
# The picture tool draws shapes, not meanings or readable words, so these are described as something that can be seen.
VISIBLE = ((r"\ba?\s*(?:cancel\w*|no|stop|forbidden|prohibited) (?:sign|symbol|mark)\b", "a large circle with one bold diagonal slash"),
           (r"\b(?:a |the )?(?:cancel\w*|blocked|forbidden|declined|rejected) (.+)", r"\1 inside a large circle, with one bold diagonal slash crossing both"),
           (r"\bphone calls?\b", "telephone receiver"),
           (r"\b(?:some |the )?(?:webpage |web page |lines of |body )?(?:text|words|writing|letters|sentences)\b(?! message)", "three short horizontal lines"))


def describe(idea):
    for pattern, seen in VISIBLE:
        idea = re.sub(pattern, seen, idea, flags=re.IGNORECASE)
    return " ".join(idea.rstrip(". ").split())


def main(project, number, idea, tries=3):
    project = Path(project)
    scenes = script.parse((project / "script.md").read_text(encoding="utf-8-sig"))[1]
    folder = project / "assets" / "options"
    folder.mkdir(parents=True, exist_ok=True)
    name = "_".join(re.findall(r"[a-z0-9]+", idea.lower())[:4]) or "drawing"
    person.SIZE = (1024, 832)
    seen = describe(idea)
    if seen != idea.rstrip(". "):
        print(f"Asking for: {seen}", flush=True)
    made = []
    for n in range(1, tries + 1):
        print(f"Drawing {n} of {tries}: {idea}", flush=True)
        stem = f"{name}_{random.randrange(1000, 9999)}"
        raw = folder / f"{stem}_raw.png"
        person.draw(STYLE.format(idea=seen), raw, random.randrange(1, 2**31), kind="traced")
        try:
            svg, clear = tracing.trace(raw)
        except tracing.TraceError as error:
            print(f"  Skipped, because {error}.", flush=True)
            continue
        (folder / f"{stem}.svg").write_text(svg, encoding="utf-8")
        clear.save(folder / f"{stem}.png")
        pictures.remember("traced", folder / f"{stem}.svg", folder / f"{stem}.png")
        made.append(stem)
    if not made:
        raise person.Stop("None of the drawings came out clearly. Try simpler words, such as one or two objects.")
    listed = folder / "options.json"
    options = json.loads(listed.read_text(encoding="utf-8")) if listed.exists() else {}
    options[writer.words_key(scenes[int(number)])] = dict(idea=idea, files=made)
    listed.write_text(json.dumps(options, indent=1), encoding="utf-8")
    print(f"{len(made)} drawings are ready. Choose one in step 1.", flush=True)


if __name__ == "__main__":
    person.LOG.parent.mkdir(exist_ok=True)
    try:
        main(*sys.argv[1:4])
    except (person.Stop, script.ScriptError) as error:
        sys.exit(f"Stopped: {error}")
