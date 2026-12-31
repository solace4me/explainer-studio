"""A cartoon presenter drawn by this program.

She is made of plain shapes, so no AI face model, photo or graphics card is
used. Her mouth follows the sounds in each word at the moment it is spoken,
and how loud the voice is. She blinks, looks around and moves her head a little.
"""
import math
import re
from functools import lru_cache
from pathlib import Path

from . import blinks, doodles
from .media import RenderError, ffmpeg

ROOT = Path(__file__).resolve().parent.parent
VERSION = 1            # raise this when her drawing changes
SIZE = (720, 1280)     # the space she is drawn in, the same as the other presenters
LOOKS = {"cartoon_ada": dict(skin="#9A623F", shade="#84502F", cheek="#AD6A4A", hair="#1D1517", shine="#3A2B30", wrap="#F2B632", spot="#1FA9C4",
                             coat="#158CA6", fold="#0F7189", shirt="#F4F6FA", lip="#A5443F", ring="#FFD93B")}
INSIDE, TEETH, TONGUE, EYE, IRIS, LINE = "#3B1115", "#FFFFFF", "#C8655E", "#FFFFFF", "#3A2114", "#1D1517"

# How each sound shapes the mouth: how open, how wide, and how long compared with the others.
SHAPES = {"rest": (0.0, 1.0, 1), "closed": (0.0, 0.94, 0.9), "teeth": (0.12, 1.0, 0.9), "open": (0.92, 1.0, 1.7), "wide": (0.42, 1.18, 1.5),
          "round": (0.55, 0.66, 1.6), "small": (0.24, 0.98, 0.8)}
SOUNDS = [("tion", ("small", "round")), ("igh", ("open", "wide")), ("oo", ("round",)), ("ou", ("open", "round")), ("ow", ("open", "round")), ("ee", ("wide",)), ("ea", ("wide",)),
          ("ai", ("wide",)), ("ay", ("wide",)), ("oa", ("round",)), ("oi", ("round", "wide")), ("ph", ("teeth",)), ("th", ("small",)), ("sh", ("round",)), ("ch", ("small",)),
          ("wh", ("round",)), ("a", ("open",)), ("e", ("wide",)), ("i", ("wide",)), ("y", ("wide",)), ("o", ("round",)), ("u", ("round",)), ("w", ("round",)),
          ("m", ("closed",)), ("b", ("closed",)), ("p", ("closed",)), ("f", ("teeth",)), ("v", ("teeth",))]


def is_cartoon(name):
    return name in LOOKS


def sounds(word):
    """The mouth shapes of one written word, in order."""
    text = re.sub(r"[^a-z]", "", word.lower().replace("'", ""))
    if len(text) > 3 and text.endswith("e") and text[-2] not in "aeiou":
        text = text[:-1]  # a silent e
    out = []
    while text:
        for letters, shapes in SOUNDS:
            if text.startswith(letters):
                out += shapes
                text = text[len(letters):]
                break
        else:
            out.append("small")
            text = text[1:]
    # The same shape twice in a row is one movement.
    return [s for i, s in enumerate(out) if not i or s != out[i - 1]] or ["small"]


def keys(words):
    """(time, open, wide) moments for the mouth, from words with exact times."""
    marks, last = [], None
    for word in words:
        shapes = sounds(word.text)
        most = max(1, int((word.end - word.start) / 0.055))  # a mouth cannot make more shapes than this
        if len(shapes) > most:
            keep = sorted(sorted(range(len(shapes)), key=lambda i: -SHAPES[shapes[i]][2])[:most])
            shapes = [shapes[i] for i in keep]
        if last is None or word.start - last > 0.12:
            if last is not None:
                marks.append((last + 0.06, 0.0, 1.0))
            marks.append((word.start - 0.06, 0.0, 1.0))
        total, at = sum(SHAPES[s][2] for s in shapes), word.start
        for shape in shapes:
            opened, wide, long = SHAPES[shape]
            long = long / total * (word.end - word.start)
            marks.append((at + long / 2, opened, wide))
            at += long
        last = word.end
    if last is not None:
        marks.append((last + 0.08, 0.0, 1.0))
    return marks


def mouth_at(marks, t):
    """Smooth movement between two moments."""
    if not marks or t <= marks[0][0]:
        return 0.0, 1.0
    for a, b in zip(marks, marks[1:]):
        if a[0] <= t < b[0]:
            x = doodles.ease((t - a[0]) / (b[0] - a[0]))
            return a[1] + (b[1] - a[1]) * x, a[2] + (b[2] - a[2]) * x
    return 0.0, 1.0


# Drawing

@lru_cache(None)
def outline(data):
    return tuple(doodles.path(data)[0])


@lru_cache(None)
def oval(x, y, rx, ry, count=36):
    return tuple((x + rx * math.cos(2 * math.pi * k / count), y + ry * math.sin(2 * math.pi * k / count)) for k in range(count))


BODY = "M-60 1620L-60 1130Q10 940 196 886Q286 862 300 806L420 806Q434 862 524 886Q710 940 780 1130L780 1620Z"
SHIRT = "M262 872Q300 958 360 962Q420 958 458 872L500 1620L220 1620Z"
NECK = "M298 690L298 868Q316 926 360 928Q404 926 422 868L422 690Z"
HEAD = "M198 480Q196 300 360 298Q524 300 522 480Q520 606 468 690Q424 752 360 754Q296 752 252 690Q200 606 198 480Z"
FRONT = "M186 500Q176 288 360 284Q544 288 534 500Q526 408 452 372Q360 338 268 372Q194 408 186 500Z"
WRAP = "M182 404Q206 246 360 240Q514 246 538 404Q520 346 446 322Q360 298 274 322Q200 346 182 404Z"


def mouth(cx, cy, opened, wide, smile, look):
    """Lips, teeth and tongue as filled shapes."""
    half, up, down = 50 * wide, 5 + 15 * opened, 6 + 44 * opened
    xs = [k / 14 for k in range(-14, 15)]
    curve = lambda x: max(0.0, 1 - abs(x) ** 2.3) ** 0.75
    lift = lambda x: -smile * x * x * 9
    top = [(cx + half * x, cy - up * curve(x) + lift(x)) for x in xs]
    low = [(cx + half * x, cy + down * curve(x) + lift(x)) for x in xs]
    bow = lambda x: 1 - 0.28 * math.exp(-(x / 0.16) ** 2)
    out_top = [(cx + (half + 9) * x, cy - (up + 10 * bow(x)) * curve(x * 0.97) + lift(x)) for x in xs]
    out_low = [(cx + (half + 9) * x, cy + (down + 13) * curve(x * 0.97) + lift(x)) for x in xs]
    shapes = [(look["lip"], out_top + out_low[::-1])]
    if opened < 0.05:
        return shapes + [(INSIDE, ring) for ring in doodles.capsules([(x, (a + b) / 2) for (x, a), (_, b) in zip(top, low)][1:-1], 2.6)]
    shapes.append((INSIDE, top + low[::-1]))
    room = up + down
    if opened > 0.34:
        rise = min(0.42 * room, 20)
        shapes.append((TONGUE, [(x, y) for x, y in low[6:-6]] + [(x, y - rise * curve((k - 8) / 9)) for k, (x, y) in enumerate(low[6:-6])][::-1]))
    deep = min(13, room * 0.42)
    shapes.append((TEETH, [(x, y) for x, y in top[3:-3]] + [(x, y + deep * curve(k / 11 - 1)) for k, (x, y) in enumerate(top[3:-3])][::-1]))
    return shapes


def eye(cx, cy, opened, look_x, brow):
    """One eye with its lid, and the brow above it."""
    shapes, half = [], 37
    xs = [k / 12 for k in range(-12, 13)]
    lid = [(cx + half * x, cy + 7 - 32 * opened * max(0.0, 1 - x * x) ** 0.62) for x in xs]
    low = [(cx + half * x, cy + 7 + 15 * max(0.0, 1 - x * x) ** 0.7) for x in xs]
    if opened > 0.12:
        shapes.append((EYE, lid + low[::-1]))
        # The coloured part is cut off where the lids cover it.
        r, ix, iy = 19, cx + look_x, cy + 1

        def inside(points):
            out = []
            for x, y in points:
                k = min(24.0, max(0.0, ((x - cx) / half + 1) * 12))
                n = min(23, int(k))
                a, b = lid[n][1] + (lid[n + 1][1] - lid[n][1]) * (k - n), low[n][1] + (low[n + 1][1] - low[n][1]) * (k - n)
                out.append((x, min(max(y, a), b)))
            return out
        shapes.append((IRIS, inside(oval(ix, iy, r, r))))
        if opened > 0.5:
            shapes.append((TEETH, inside(oval(ix + 6, iy - 7, 5.5, 5.5, 14))))
    shapes += [(LINE, ring) for ring in doodles.capsules(lid if opened > 0.12 else low, 4.2)]
    side = 1 if cx > 360 else -1
    corner = (lid if opened > 0.12 else low)[-1 if side > 0 else 0]
    shapes += [(LINE, ring) for ring in doodles.capsules([corner, (corner[0] + side * 11, corner[1] - 7 * opened + 3)], 3.4)]
    top = cy - 58 - brow
    arch = [(cx + 40 * x, top + 13 * x * x + 2.5 * x * side) for x in xs]
    return shapes + [(LINE, ring) for ring in doodles.capsules(arch, 5.2)]


def person(name, t=0.0, opened=0.0, wide=1.0, lids=1.0, energy=0.0):
    """Every shape of one moment as (colour, points), from back to front."""
    look = LOOKS[name]
    # Several slow waves of different lengths never repeat in a way the eye notices.
    turn = 1.5 * math.sin(t * 0.9) + 0.9 * math.sin(t * 1.7 + 1) + 1.0 * energy * math.sin(t * 5.2)
    side = 5 * math.sin(t * 0.7 + 0.5) + 2.5 * math.sin(t * 1.9)
    nod = 3 * math.sin(t * 1.3) + 7 * energy
    breath = 3 * math.sin(t * 1.6)
    gaze = 4.5 * math.sin(t * 0.55) * max(0.0, math.sin(t * 0.31)) ** 2
    brow = 5 * energy + 2 * math.sin(t * 0.8)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    head = lambda p: (360 + side + c * (p[0] - 360) - s * (p[1] - 800), 800 + nod + s * (p[0] - 360) + c * (p[1] - 800))
    swing = lambda p, more: (p[0] + side * 0.5 - more * s * 55, p[1] + breath)
    out = []
    add = lambda colour, points, move: out.append((colour, [move(p) for p in points]))
    trunk = lambda p: (p[0] + side * 0.25, p[1] + breath)

    # Hair behind the head, with a big bun.
    for shape in (oval(360, 440, 192, 196), oval(360, 206, 118, 98)):
        add(look["hair"], shape, head)
    for k in (-2, -1, 0, 1, 2):
        for ring in doodles.capsules([(360 + k * 40 + 7 * math.sin(n / 2.2), 128 + abs(k) * 13 + n * (13 - abs(k) * 1.4)) for n in range(10)], 2.4):
            add(look["shine"], ring, head)
    for x, way in ((206, -1), (514, 1)):  # long braids that swing a little behind the head
        braid = [(x + way * (10 + 5 * math.sin(n * 1.0)), 560 + n * 24) for n in range(15)]
        braid = [head(p) if n < 3 else swing(p, n / 14) for n, p in enumerate(braid)]
        for ring in doodles.capsules(braid, 17):
            out.append((look["hair"], ring))
        for a, b in zip(braid[1:], braid[2:]):
            out += [(look["shine"], r) for r in doodles.capsules([(a[0] - 9, a[1]), (b[0] + 7, b[1] - 9)], 2.2)]
        out.append((look["ring"], [(braid[-1][0] + p[0], braid[-1][1] + p[1]) for p in oval(0, 0, 19, 14)]))

    add(look["coat"], outline(BODY), trunk)
    add(look["shirt"], outline(SHIRT), trunk)
    add(look["shade"], outline(NECK), lambda p: (trunk(p)[0] + side * 0.4 * max(0, (868 - p[1]) / 178), trunk(p)[1]))
    for a, b, d in (((258, 868), (196, 1000), (268, 1060)), ((462, 868), (524, 1000), (452, 1060))):  # collar
        add(look["fold"], (a, b, d, ((a[0] + d[0]) / 2 + (8 if a[0] < 360 else -8), 960)), trunk)
    for x in (108, 612):
        for ring in doodles.capsules([(x, 1090), (x + (14 if x < 360 else -14), 1620)], 4):
            add(look["fold"], ring, trunk)

    for x in (194, 526):
        add(look["skin"], oval(x, 520, 25, 38), head)
        add(look["shade"], oval(x, 522, 11, 20), head)
        for ring in doodles.capsules([*oval(x, 580, 17, 21, 20), oval(x, 580, 17, 21, 20)[0]], 4):
            add(look["ring"], ring, head)
    add(look["skin"], outline(HEAD), head)
    for x in (262, 458):
        add(look["cheek"], oval(x, 604, 36, 23), head)
    add(look["hair"], outline(FRONT), head)
    add(look["wrap"], outline(WRAP), head)
    for k in (-2, -1, 0, 1, 2):  # a simple pattern on the head wrap
        x, y = 360 + k * 66, 280 + k * k * 15
        add(look["spot"], ((x, y - 17), (x + 14, y), (x, y + 17), (x - 14, y)), head)
    for x in (288, 432):
        for colour, points in eye(x, 514, lids, gaze, brow):
            add(colour, points, head)
    for ring in doodles.capsules([(342, 596), (348, 604), (360, 607), (372, 604), (378, 596)], 3.6):
        add(look["shade"], ring, head)
    for colour, points in mouth(360, 664 + 3 * opened, opened, wide, 1 - 0.7 * opened, look):
        add(colour, points, head)
    return out


def events(shapes, place, size, start, end, layer=0):
    """One moment as caption file rows. place is her left, top and width."""
    left, top, wide = place
    k = wide / SIZE[0]
    corners = f"m 0 0 l 0 0 m {size[0] * doodles.FINE} {size[1] * doodles.FINE} l {size[0] * doodles.FINE} {size[1] * doodles.FINE} "
    rows, waiting, colour = [], [], ""

    def flush():
        if waiting:
            paint = f"&H{colour[5:7]}{colour[3:5]}{colour[1:3]}&".upper()
            rows.append(f"Dialogue: {layer + len(rows)},{start},{end},D,,0,0,0,,{{\\an7\\pos(0,0)\\p{doodles.FINE.bit_length()}\\1c{paint}}}"
                        f"{corners}{doodles.drawing(waiting)}")
            waiting.clear()
    for paint, points in shapes:
        points = [(left + x * k, top + y * k) for x, y in points]
        if paint != colour:
            flush()
            colour = paint
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
        waiting.append(points if area > 0 else points[::-1])  # all in the same direction, so nothing is cut out
    flush()
    return rows


HEADER = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: {0}", "PlayResY: {1}", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
          "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,"
          "Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
          "Style: D,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1", "", "[Events]",
          "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]


def scene(name, place, size, frames, fps, begin, words, levels):
    """Her part of one scene as a caption file. begin: when the scene starts in the narration. levels: loudness 25 times a second."""
    marks = keys(words)
    ordered = sorted(levels) or [0]
    loud = ordered[int(len(ordered) * 0.9)] or 1.0
    first, count = round(begin * blinks.FPS), round(frames / fps * blinks.FPS)
    shut = [((s + blinks.CLOSED) / blinks.FPS - blinks.SHUT * blinks.PACES[n % 4], blinks.PACES[n % 4])
            for n, s in enumerate(blinks.starts((levels[first:first + count] + [0.0] * count)[:count]))]
    rows, energy = [r.format(*size) for r in HEADER], 0.0
    for frame in range(frames):
        t = frame / fps
        level = levels[min(len(levels) - 1, int((begin + t) * blinks.FPS))] / loud if levels else 0.0
        energy += (min(1.0, level) - energy) * 0.12
        opened, wide = mouth_at(marks, begin + t + 0.02)
        opened *= 0.62 + 0.38 * min(1.0, level * 1.3)
        lids = min([blinks.openness(t - b, pace) for b, pace in shut if t >= b] or [1.0])
        rows += events(person(name, begin + t, opened, wide, lids, energy), place, size, doodles.stamp(frame, fps), doodles.stamp(frame + 1, fps))
    return "\n".join(rows) + "\n"


def picture(name, background="#0B1B33"):
    """A still picture of her, for the window and the thumbnails."""
    if name not in LOOKS:
        raise RenderError(f"There is no cartoon called '{name}'.")
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    target = folder / f"{name}_{VERSION}_{background[1:]}.png"
    if not target.exists():
        work = target.with_suffix(".ass")
        rows = [r.format(*SIZE) for r in HEADER] + events(person(name, 0.0, 0.3, 1.12), (0, 0, SIZE[0]), SIZE, "0:00:00.00", "0:00:09.00")
        work.write_text("\n".join(rows) + "\n", encoding="utf-8")
        part = target.with_name("part_" + target.name)
        ffmpeg("-f", "lavfi", "-i", f"color=0x{background[1:]}:s={SIZE[0]}x{SIZE[1]}:r=1", "-vf", f"format=rgb24,ass={work.name}", "-frames:v", "1", "-update", "1",
               part, cwd=folder)
        work.unlink()
        part.replace(target)
    return target
