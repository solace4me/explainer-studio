"""Draw a simple line SVG on screen stroke by stroke, then keep it gently alive.

Every frame is written as vector shapes in an .ass file, which FFmpeg already
knows how to draw, so no extra software is needed. Supported: g, path, rect and
circle with translate, scale and rotate, which is all the studio's doodles use.

A group or shape may carry data-move: "shake" (short buzzes), "pulse" (grows and
shrinks), "bob" (up and down) or "march" (dashes travel along the line).
"""
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
MOVES = ("shake", "pulse", "bob", "march")
FINE = 8          # .ass units per pixel, for smooth edges
SPEED = 1500      # drawing units per second, for one stroke
START, FULL = 0.15, 2.6   # seconds: when drawing starts, and the longest it may take


class DoodleError(Exception):
    pass


@dataclass
class Stroke:
    points: list
    colour: str
    width: float
    dash: tuple = ()
    filled: bool = False
    move: str = ""
    group: int = 0
    length: float = field(default=0.0)


def multiply(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3],
            a[1] * b[2] + a[3] * b[3], a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def place(m, p):
    return m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5]


def transform(text):
    m = (1, 0, 0, 1, 0, 0)
    for name, inside in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        v = [float(x) for x in NUMBER.findall(inside)]
        if name == "translate":
            step = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            step = (v[0], 0, 0, v[-1], 0, 0)
        elif name == "rotate" and len(v) == 1:
            c, s = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
            step = (c, s, -s, c, 0, 0)
        else:
            raise DoodleError(f"transform '{name}' is not supported")
        m = multiply(m, step)
    return m


def arc(p, rx, ry, large, sweep, q):
    """Points along an unrotated SVG arc from p to q."""
    if p == q or not rx or not ry:
        return [q]
    x, y = (p[0] - q[0]) / 2 / rx, (p[1] - q[1]) / 2 / ry
    size = x * x + y * y
    if size > 1:
        rx, ry, x, y, size = rx * size ** .5, ry * size ** .5, x / size ** .5, y / size ** .5, 1
    k = math.sqrt(max(0, 1 / size - 1)) * (-1 if large == sweep else 1)
    cx, cy = k * y, -k * x
    a, b = math.atan2(y - cy, x - cx), math.atan2(-y - cy, -x - cx)
    if sweep and b < a:
        b += 2 * math.pi
    if not sweep and b > a:
        b -= 2 * math.pi
    ox, oy = cx * rx + (p[0] + q[0]) / 2, cy * ry + (p[1] + q[1]) / 2
    n = max(2, math.ceil(abs(b - a) / 0.2))
    return [(ox + rx * math.cos(a + (b - a) * i / n), oy + ry * math.sin(a + (b - a) * i / n)) for i in range(1, n + 1)]


def path(data):
    """Split path data into polylines, one for each pen stroke."""
    tokens = re.findall(r"[A-Za-z]|" + NUMBER.pattern, data)
    lines, now, i, command = [], (0.0, 0.0), 0, ""

    def take(n):
        nonlocal i
        i += n
        return [float(t) for t in tokens[i - n:i]]

    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
        near, kind = command.islower(), command.lower()
        ox, oy = now if near else (0.0, 0.0)
        if kind == "m":
            x, y = take(2)
            now = (ox + x, oy + y)
            lines.append([now])
            command = "l" if near else "L"
            continue
        if kind == "z":
            now = lines[-1][0]
            lines[-1].append(now)
            continue
        if len(lines) == 0:
            raise DoodleError("a path must start with M")
        if kind == "l":
            x, y = take(2)
            new = [(ox + x, oy + y)]
        elif kind == "h":
            new = [(ox + take(1)[0], now[1])]
        elif kind == "v":
            new = [(now[0], oy + take(1)[0])]
        elif kind == "q":
            a, b, x, y = take(4)
            c, q = (ox + a, oy + b), (ox + x, oy + y)
            new = [((1 - t) ** 2 * now[0] + 2 * t * (1 - t) * c[0] + t * t * q[0],
                    (1 - t) ** 2 * now[1] + 2 * t * (1 - t) * c[1] + t * t * q[1]) for t in (k / 14 for k in range(1, 15))]
        elif kind == "a":
            rx, ry, _, large, sweep, x, y = take(7)
            new = arc(now, rx, ry, bool(large), bool(sweep), (ox + x, oy + y))
        else:
            raise DoodleError(f"path command '{command}' is not supported")
        lines[-1] += new
        now = new[-1]
    return lines


def shape(tag, get):
    if tag == "path":
        return path(get("d", ""))
    n = lambda key: float(get(key, 0))
    if tag == "circle":
        cx, cy, r = n("cx"), n("cy"), n("r")
        return [[(cx + r * math.sin(a), cy - r * math.cos(a)) for a in (2 * math.pi * k / 40 for k in range(41))]]
    x, y, w, h, r = n("x"), n("y"), n("width"), n("height"), n("rx")
    line = [(x + r, y), (x + w - r, y)]
    for q in ((x + w, y + r), (x + w, y + h - r), (x + w - r, y + h), (x + r, y + h), (x, y + h - r), (x, y + r), (x + r, y)):
        corner = abs(q[0] - line[-1][0]) > 0 and abs(q[1] - line[-1][1]) > 0
        line += arc(line[-1], r, r, False, True, q) if corner else [q]
    return [line]


@dataclass
class Label:
    text: str
    x: float
    y: float
    size: float
    colour: str
    middle: bool
    after: int  # shown when this many lines have been drawn


def labels(text):
    """The words in a drawing. They are placed directly, so groups around them must not be moved."""
    root, count, out = ET.fromstring(text), 0, []
    for node in root.iter():
        tag = node.tag.split("}")[-1]
        if tag in ("path", "rect", "circle"):
            count += len(shape(tag, node.get))
        elif tag == "text" and (node.text or "").strip():
            out.append(Label(re.sub(r"[{}\\]", "", node.text.strip()), float(node.get("x", 0)), float(node.get("y", 0)), float(node.get("font-size", 40)),
                             node.get("fill", "#FFFFFF"), node.get("text-anchor") == "middle", count))
    return out


def read(text):
    """Return (width, height, strokes) with every point in the drawing's own units."""
    root = ET.fromstring(text)
    _, _, width, height = (float(v) for v in NUMBER.findall(root.get("viewBox", "0 0 1000 800")))
    strokes, groups = [], [0]

    def walk(node, m, style, move, group):
        tag = node.tag.split("}")[-1]
        if tag not in ("svg", "g", "path", "rect", "circle"):
            return
        style = {**style, **{k: node.get(k) for k in ("stroke", "stroke-width", "fill", "stroke-dasharray") if node.get(k)}}
        m = multiply(m, transform(node.get("transform")))
        if node.get("data-move"):
            move = node.get("data-move")
            if move not in MOVES:
                raise DoodleError(f"data-move must be one of: {', '.join(MOVES)}")
            groups[0] += 1
            group = groups[0]
        if tag in ("svg", "g"):
            for child in node:
                walk(child, m, style, move, group)
            return
        size = math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))
        dash = tuple(float(v) * size for v in NUMBER.findall(style.get("stroke-dasharray", "")))
        for line in shape(tag, node.get):
            points = [place(m, p) for p in line]
            length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
            strokes.append(Stroke(points, style.get("stroke", "#FFFFFF"), float(style.get("stroke-width", 11)) * size,
                                  dash if len(dash) == 2 else (), style.get("fill", "none") != "none", move, group, length))

    walk(root, (1, 0, 0, 1, 0, 0), {}, "", 0)
    if not strokes:
        raise DoodleError("the drawing has no lines")
    return width, height, strokes


def times(strokes, seconds):
    """When each stroke starts and stops. The next begins just before the last ends."""
    plan, at = [], 0.0
    for s in strokes:
        long = 0.12 + s.length / SPEED
        plan.append((at, at + long))
        at += long * 0.55
    end = max(b for _, b in plan)
    allowed = max(0.4, min(FULL, seconds * 0.55))
    squeeze = min(1.0, allowed / end)
    return [(START + a * squeeze, START + b * squeeze) for a, b in plan]


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def cut(points, start, stop):
    """The part of a polyline between two distances along it."""
    out, at = [], 0.0
    for a, b in zip(points, points[1:]):
        d = math.dist(a, b)
        if d and at + d >= start and at <= stop:
            u, v = max(0.0, (start - at) / d), min(1.0, (stop - at) / d)
            if not out:
                out.append((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u))
            out.append((a[0] + (b[0] - a[0]) * v, a[1] + (b[1] - a[1]) * v))
        at += d
    return out


def visible(stroke, share, slide=0.0):
    """Polylines to show when `share` of the stroke has been drawn."""
    reach = stroke.length * share
    if share <= 0:
        return []
    if stroke.length < 0.01:  # a dot
        return [stroke.points[:1]]
    if not stroke.dash:
        return [stroke.points if share >= 1 else cut(stroke.points, 0, reach) or stroke.points[:1]]
    on, off = stroke.dash
    out, at = [], (slide % (on + off)) - (on + off)
    while at < reach:
        if at + on > 0:
            out.append(cut(stroke.points, max(0, at), min(reach, at + on)))
        at += on + off
    return [line for line in out if line]


def moved(move, t, centre):
    """A small transform for a finished group, t seconds after it was drawn."""
    calm = ease(t / 0.4)
    dx = dy = angle = 0.0
    grow = 1.0
    if move == "shake":
        beat = t % 1.7
        if beat < 0.55:
            angle = 2.6 * math.sin(beat * 2 * math.pi * 9) * math.sin(math.pi * beat / 0.55)
    elif move == "pulse":
        grow = 1 + 0.07 * calm * math.sin(2 * math.pi * t / 1.1)
    elif move == "bob":
        dy = 13 * calm * math.sin(2 * math.pi * t / 2.2)
    c, s = math.cos(math.radians(angle)) * grow, math.sin(math.radians(angle)) * grow
    x, y = centre
    return c, s, -s, c, x - c * x + s * y + dx, y - s * x - c * y + dy


def capsules(line, radius):
    """Outline each piece of a line with round ends, always turning the same way."""
    out = []
    pieces = [(a, b) for a, b in zip(line, line[1:]) if math.dist(a, b) > 0.01] or [(line[0], line[0])]
    steps = 6
    for a, b in pieces:
        way = math.atan2(b[1] - a[1], b[0] - a[0])
        ring = [(b[0] + radius * math.cos(way - math.pi / 2 + math.pi * k / steps),
                 b[1] + radius * math.sin(way - math.pi / 2 + math.pi * k / steps)) for k in range(steps + 1)]
        ring += [(a[0] + radius * math.cos(way + math.pi / 2 + math.pi * k / steps),
                  a[1] + radius * math.sin(way + math.pi / 2 + math.pi * k / steps)) for k in range(steps + 1)]
        out.append(ring)
    return out


def drawing(polygons):
    parts = []
    for ring in polygons:
        p = [f"{round(x * FINE)} {round(y * FINE)}" for x, y in ring]
        parts.append(f"m {p[0]} l " + " ".join(p[1:]))
    return " ".join(parts)


def stamp(frame, fps):
    # Half a frame early, so rounding to hundredths can never skip or double a frame.
    cs = max(0, round((frame - 0.5) / fps * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def animate(text, size, box, frames, fps, zoom, motion):
    """Write the whole scene as .ass events, one set for each video frame."""
    width, height, strokes = read(text)
    said = labels(text)
    if said:
        motion = "none"  # words are easier to read when they stand still
    fit = min(box[2] / width, box[3] / height)
    left, top = box[0] + (box[2] - width * fit) / 2, box[1] + (box[3] - height * fit) / 2
    plan = times(strokes, frames / fps)
    groups = {}
    for s, (_, stop) in zip(strokes, plan):
        if s.group:
            g = groups.setdefault(s.group, [[], [], 0.0])
            g[0] += [p[0] for p in s.points]
            g[1] += [p[1] for p in s.points]
            g[2] = max(g[2], stop)
    centres = {k: ((min(x) + max(x)) / 2, (min(y) + max(y)) / 2, end) for k, (x, y, end) in groups.items()}
    rows = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {size[0]}", f"PlayResY: {size[1]}",
            "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
            "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
            "Style: D,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1", "",
            "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
    # Two invisible corner marks keep every drawing measured from the same point.
    corners = f"m 0 0 l 0 0 m {size[0] * FINE} {size[1] * FINE} l {size[0] * FINE} {size[1] * FINE} "
    for frame in range(frames):
        t, share = frame / fps, frame / max(1, frames - 1)
        big = {"in": 1 + zoom * share, "out": 1 + zoom * (1 - share), "none": 1.0}[motion]
        view = (fit * big, 0, 0, fit * big, (left - size[0] / 2) * big + size[0] / 2, (top - size[1] / 2) * big + size[1] / 2)
        layers = []
        for s, (start, stop) in zip(strokes, plan):
            done = ease((t - start) / (stop - start))
            if done <= 0:
                continue
            m, slide = view, 0.0
            if s.group and t > centres[s.group][2]:
                x, y, end = centres[s.group]
                m = multiply(view, moved(s.move, t - end, (x, y)))
                slide = 70 * (t - end) if s.move == "march" else 0.0
            shapes = []
            for line in visible(s, done, slide):
                line = [place(m, p) for p in line]
                shapes += capsules(line, s.width * fit * big / 2)
                if s.filled and done >= 1:
                    shapes.append(line)
            if layers and layers[-1][0] == s.colour:
                layers[-1][1].extend(shapes)
            else:
                layers.append((s.colour, shapes))
        for n, (colour, shapes) in enumerate(layers):
            if shapes:
                paint = f"&H{colour[5:7]}{colour[3:5]}{colour[1:3]}&".upper()
                rows.append(f"Dialogue: {n},{stamp(frame, fps)},{stamp(frame + 1, fps)},D,,0,0,0,,"
                            f"{{\\an7\\pos(0,0)\\p{FINE.bit_length()}\\1c{paint}}}{corners}{drawing(shapes)}")
    for w in said:
        start = plan[min(w.after, len(plan)) - 1][1] if w.after else START
        paint = f"&H{w.colour[5:7]}{w.colour[3:5]}{w.colour[1:3]}&".upper()
        x, y = left + w.x * fit, top + w.y * fit
        # This file counts a font from its highest to its lowest point, which is 1.117 times the usual size for Arial.
        rows.append(f"Dialogue: 90,{stamp(round(start * fps), fps)},{stamp(frames, fps)},D,,0,0,0,,{{\\an{5 if w.middle else 4}\\pos({x:.1f},{y:.1f})"
                    f"\\b1\\fs{w.size * fit * 1.117:.1f}\\1c{paint}\\fad(220,0)}}{w.text}")
    return "\n".join(rows) + "\n"


def finished(text, seconds):
    """When the last line of a drawing is complete, in seconds after its scene starts."""
    return max(stop for _, stop in times(read(text)[2], seconds))


def still(text, box, bold=1.0):
    """The finished drawing as (colour, shapes) layers in pixels, for thumbnails."""
    width, height, strokes = read(text)
    xs = [p[0] for s in strokes for p in s.points]
    ys = [p[1] for s in strokes for p in s.points]
    pad = 12 * bold
    x0, y0, x1, y1 = min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad
    fit = min(box[2] / (x1 - x0), box[3] / (y1 - y0))
    m = (fit, 0, 0, fit, box[0] + (box[2] - (x1 - x0) * fit) / 2 - x0 * fit, box[1] + (box[3] - (y1 - y0) * fit) / 2 - y0 * fit)
    layers = []
    for s in strokes:
        shapes = []
        for line in visible(s, 1.0):
            line = [place(m, p) for p in line]
            shapes += capsules(line, s.width * fit * bold / 2)
            if s.filled:
                shapes.append(line)
        layers.append((s.colour, shapes))
    return layers
