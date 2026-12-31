"""Make thumbnails: big words, the presenter and one drawing, in the brand colours.

Each project may have a thumbnail.txt. Every block of lines is one version:

    text: Fake *bank* text?
    presenter: face_1_office
    image: svg/phone_alert.svg

A word inside *stars* is highlighted. Without a presenter, the drawing is shown
large instead. Without a thumbnail.txt, one version is made from the script.
"""
import hashlib
import json
import re
from pathlib import Path

from . import cartoon, doodles, presenter_clips, render, script
from .captions import clean, colour
from .media import RenderError, ffmpeg, fingerprint, need_ffmpeg

SIZES = {"16x9": (1280, 720), "9x16": (1080, 1920)}
KEYS = ("text", "presenter", "image")
# Widths of Arial Bold letters, in thousandths of the letter size.
WIDTHS = {**dict.fromkeys("ABCDKNRU&", 722), **dict.fromkeys("EPSVXY", 667), **dict.fromkeys("FTZ", 611),
          **dict.fromkeys("GOQ", 778), "H": 722, "I": 278, "J": 556, "L": 611, "M": 833, "W": 944,
          **dict.fromkeys(" .,:;!'|", 300), "?": 611, "-": 333, "%": 889}
LINE = 0.92  # distance between lines, compared with the letter size


def read(project, scenes, title=""):
    path = project / "thumbnail.txt"
    if not path.exists() or not path.read_text(encoding="utf-8-sig").strip():
        shown = next((s.presenter for s in scenes if s.presenter), "")
        image = next((s.image for s in scenes if s.image), "")
        return [dict(text=scenes[0].headline or title or scenes[0].lines[0], presenter=shown, image=image)]
    versions = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip()):
        version = dict.fromkeys(KEYS, "")
        for line in block.splitlines():
            key, colon, value = line.partition(":")
            if not colon or key.strip().lower() not in KEYS:
                raise RenderError(f"thumbnail.txt: '{line.strip()}' should start with text:, presenter: or image:")
            version[key.strip().lower()] = value.strip()
        if not version["text"].strip("* "):
            raise RenderError("thumbnail.txt: every version needs a text: line.")
        versions.append(version)
    return versions


def picture(project, version):
    """The file that is really drawn. The same drawing is usually kept as an .svg too, which is sharper."""
    if not version["image"]:
        return None
    image = project / "assets" / version["image"]
    lines = image.parent / "svg" / f"{image.stem}.svg"
    return lines if image.suffix.lower() != ".svg" and lines.exists() else image


def state(project, scenes, title=""):
    """Changes whenever the words, a picture, a presenter's photo or the brand of any version changes."""
    def seen(path):
        return fingerprint(path) if path and path.is_file() else ""
    parts = [[v["text"], v["image"], seen(picture(project, v)), v["presenter"], seen(presenter_clips.portrait(v["presenter"])) if v["presenter"] else ""]
             for v in read(project, scenes, title)]
    return hashlib.sha256(json.dumps([parts, seen(render.ROOT / "brand" / "brand.json")]).encode()).hexdigest()[:16]


def made(project):
    """What the last successful run made: its state and file names. Nothing for thumbnails from before this was kept."""
    record = project / "exports" / "thumbnails.json"
    try:
        return json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
    except ValueError:
        return {}


def current(project, count):
    """The thumbnail files that belong to the versions in use, without left over ones."""
    files = [p for p in (project / "exports").glob(f"{project.name}_thumbnail_*.jpg") if re.search(r"_thumbnail_\d+_(16x9|9x16)\.jpg$", p.name)]
    return sorted((p for p in files if 1 <= number(p) <= count), key=lambda p: (number(p), p.name))


def number(path):
    return int(re.search(r"_thumbnail_(\d+)_", path.name)[1])


def put_away(project, keep):
    """Move thumbnails of versions that no longer exist to their own folder. Nothing is deleted."""
    old = [p for p in (project / "exports").glob(f"{project.name}_thumbnail_*.jpg") if p.name not in keep]
    for path in old:
        folder = path.parent / "Older thumbnails"
        folder.mkdir(exist_ok=True)
        try:
            path.replace(folder / path.name)
        except OSError:
            print(f"  {path.name} is open in another program, so it was not moved.")
    if old:
        print(f"  Moved {len(old)} older thumbnail{'s' if len(old) > 1 else ''} to exports/Older thumbnails")


def wide(word):
    return sum(WIDTHS.get(c, 600) for c in word) / 1000


def words(text):
    """Capital words, each with whether it is highlighted."""
    out, marked, glued = [], False, False
    for part in re.split(r"(\*)", text.upper()):
        if part == "*":
            marked = not marked
        else:
            found = [(w, marked) for w in part.split()]
            if found and out and not part[0].isspace() and glued:  # keeps a full stop beside its word
                out[-1] = (out[-1][0] + found[0][0], out[-1][1] or marked)
                found = found[1:]
            out += found
            glued = bool(part) and not part[-1].isspace()
    return out


def fit(text, width, height, largest):
    """Choose the line breaks that let the words be as big as possible."""
    todo, best = words(text), (0, [])

    def split(items, count):
        if count == 1:
            yield [items]
            return
        for i in range(1, len(items) - count + 2):
            for rest in split(items[i:], count - 1):
                yield [items[:i], *rest]

    for count in range(1, min(4, len(todo)) + 1):
        for lines in split(todo, count):
            across = max(wide(" ".join(w for w, _ in line)) for line in lines)
            size = min(largest, width / across, height / (count * LINE))
            if size > best[0] + 0.5:
                best = (size, lines)
    return best


def picture_place(version, size):
    """Left, top, width and height for the drawing. None when it would cover her."""
    if size[1] > size[0]:
        return None if version["presenter"] else (140, 800, 800, 760)
    return (56, 474, 420, 210) if version["presenter"] else (700, 80, 520, 540)


def overlay(version, drawing, size, brand):
    """The words and the drawing as an .ass file."""
    width, height = size
    c = {k: colour(v) for k, v in brand["colours"].items()}
    rows = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 2",
            "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
            "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
            f"Style: T,{brand['font']},50,{c['line']},{c['line']},{c['background']},{c['background']},-1,0,0,0,100,100,"
            f"0,0,1,{round(min(size) / 110)},{round(min(size) / 180)},4,0,0,0,1", "",
            "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]

    def event(layer, text):
        rows.append(f"Dialogue: {layer},0:00:00.00,0:00:10.00,T,,0,0,0,,{text}")

    tall = height > width
    if tall:
        area, largest = (80, 270, width - 160, 430), 210
    elif version["presenter"]:
        area, largest = (56, 44, 610, 410 if version["image"] else 620), 170
    else:
        area, largest = (56, 60, 610, 600), 170
    place = picture_place(version, size)
    if drawing and place:
        corners = f"m 0 0 l 0 0 m {width * doodles.FINE} {height * doodles.FINE} l {width * doodles.FINE} {height * doodles.FINE} "
        for paint, shapes in doodles.still(drawing, place, 1.5):
            event(1, f"{{\\an7\\pos(0,0)\\bord0\\shad0\\p{doodles.FINE.bit_length()}\\1c{colour(paint).replace('&H00', '&H')}&}}"
                     f"{corners}{doodles.drawing(shapes)}")
    letters, lines = fit(version["text"], area[2], area[3], largest)
    top = area[1] + ((area[3] - letters * LINE * len(lines)) / 2 if tall or not version["presenter"] else 0)
    for n, line in enumerate(lines):
        shown = " ".join(f"{{\\1c{c['highlight' if marked else 'line'].replace('&H00', '&H')}&}}{clean(w)}" for w, marked in line)
        x, side = (width // 2, 5) if tall else (area[0], 4)
        # Arial's line height is 1.117 times its letter size, which is how .ass measures fonts.
        event(2, f"{{\\an{side}\\pos({x},{round(top + letters * LINE * (n + 0.5))})\\fs{letters * 1.117:.0f}}}{shown}")
    return "\n".join(rows) + "\n"


def make(project, names=("16x9", "9x16")):
    need_ffmpeg()
    project = Path(project).resolve()
    brand = json.loads((render.ROOT / "brand" / "brand.json").read_text(encoding="utf-8"))
    title, scenes = script.parse((project / "script.md").read_text(encoding="utf-8"))
    build, exports = project / "build", project / "exports"
    build.mkdir(exist_ok=True)
    exports.mkdir(exist_ok=True)
    navy = brand["colours"]["background"][1:]
    r, g, b = (int(navy[i:i + 2], 16) for i in (0, 2, 4))
    done, before = [], state(project, scenes, title)
    for place_in_list, version in enumerate(read(project, scenes, title), 1):
        image = picture(project, version)
        if image and not image.exists():
            raise RenderError(f"The drawing {version['image']} was not found in the assets folder.")
        still = image if image and image.suffix.lower() != ".svg" else None
        drawing = image.read_text(encoding="utf-8") if image and not still else ""
        if "<text" in drawing:  # the words of a diagram are too small to read on a thumbnail
            drawing, version = "", {**version, "image": ""}
        face = presenter_clips.portrait(version["presenter"]) if version["presenter"] else None
        for name in names:
            width, height = SIZES[name]
            (build / "thumbnail.ass").write_text(overlay(version, drawing, (width, height), brand), encoding="utf-8")
            glow = (0.5, 0.45) if height > width or not face else (0.3, 0.4)
            # A quiet blue light behind the words, so the background is not flat.
            light = f"exp(-(pow((X/W-{0.75 if not face and width > height else glow[0]})/0.5,2)+pow((Y/H-{glow[1]})/0.55,2)))"
            chain = f"[0:v]format=rgb24,geq=r='{r}+18*{light}':g='{g}+46*{light}':b='{b}+74*{light}'[bg]"
            inputs = ["-f", "lavfi", "-i", f"color=0x{navy}:s={width}x{height}:r=1"]
            if face:
                up = (200 if height > width else 110) if cartoon.is_cartoon(version["presenter"]) else 0  # room for her tall bun
                inputs += ["-i", face]
                if height > width:  # head below the words, fading into the background above and below
                    chain += (f";[1:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,crop=1080:1390:0:{200 - up},format=rgba,"
                              "geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*clip(Y/210,0,1)'[p];[bg][p]overlay=0:530")
                else:  # head and shoulders on the right, fading out towards the words
                    chain += (f";[1:v]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,crop=720:720:0:{195 - up},format=rgba,"
                              "geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*pow(clip(X/200,0,1),1.5)'[p];[bg][p]overlay=560:0")
            else:
                chain += ";[bg]null"
            place = picture_place(version, SIZES[name])
            if still and place:
                x, y, w, h = place
                inputs += ["-i", still]
                chain += (f"[t];[{2 if face else 1}:v]format=rgba,scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos[d];"
                          f"[t][d]overlay={x}+({w}-w)/2:{y}+({h}-h)/2")
            target = exports / f"{project.name}_thumbnail_{place_in_list}_{name}.jpg"
            part = build / target.name
            ffmpeg(*inputs, "-filter_complex", chain + ",ass=thumbnail.ass,format=yuvj444p", "-frames:v", "1",
                   "-q:v", "2", part, cwd=build)
            done.append((part, target))
        (build / "thumbnail.ass").unlink()
    # The finished set replaces the old one only when every picture worked.
    for part, target in done:
        part.replace(target)
    files = [target for _, target in done]
    if set(names) == set(SIZES):
        put_away(project, {p.name for p in files})
        (exports / "thumbnails.json").write_text(json.dumps(dict(state=before, files=[p.name for p in files])), encoding="utf-8")
    return files
