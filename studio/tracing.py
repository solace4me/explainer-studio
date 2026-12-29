"""Turn a picture of a line drawing into strokes, so the studio can draw it on screen.

Finds the lines by their difference from the plain background, thins them to one
pixel, follows them, and writes an .svg in the brand's three colours.
"""
import math

import numpy as np
from PIL import Image
from scipy import ndimage

WIDE = 1000
COLOURS = ("#FFFFFF", "#27D3F5", "#FFD93B", "#0B1B33")  # the last is the background, for holes
AROUND = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]


class TraceError(Exception):
    pass


def line_mask(rgb):
    border = np.concatenate([rgb[:12].reshape(-1, 3), rgb[-12:].reshape(-1, 3), rgb[:, :12].reshape(-1, 3), rgb[:, -12:].reshape(-1, 3)])
    away = np.sqrt(((rgb - np.median(border, 0)) ** 2).sum(2))
    away = ndimage.gaussian_filter(away, 0.8)
    top = np.percentile(away, 99.5)
    if top < 60:
        raise TraceError("the picture has no clear lines")
    mask = away > 0.42 * top
    mask[:6] = mask[-6:] = False
    mask[:, :6] = mask[:, -6:] = False
    mask = ndimage.binary_closing(mask, iterations=1)
    labels, count = ndimage.label(mask, np.ones((3, 3)))
    sizes = np.bincount(labels.ravel())
    small = sizes < 70
    small[0] = False
    mask[small[labels]] = False
    return mask, away / top


def thin(mask):
    """Guo and Hall thinning, which keeps the ends of diagonal lines."""
    image = np.pad(mask, 1).astype(bool)
    while True:
        gone = 0
        for step in (0, 1):
            n, ne, e, se, s, sw, w, nw = (np.roll(image, (-dy, -dx), (0, 1)) for dy, dx in AROUND)
            parts = sum(((~a) & (b | c)).astype(np.uint8) for a, b, c in ((n, ne, e), (e, se, s), (s, sw, w), (w, nw, n)))
            one = sum((a | b).astype(np.uint8) for a, b in ((nw, n), (ne, e), (se, s), (sw, w)))
            two = sum((a | b).astype(np.uint8) for a, b in ((n, ne), (e, se), (s, sw), (w, nw)))
            count = np.minimum(one, two)
            side = ((s | sw | ~nw) & w) if step == 0 else ((n | ne | ~se) & e)
            drop = image & (parts == 1) & (count >= 2) & (count <= 3) & ~side
            gone += int(drop.sum())
            image[drop] = False
        if not gone:
            return image[1:-1, 1:-1]


def follow(skeleton):
    """Split the skeleton into paths, going straight on where lines cross."""
    points = set(map(tuple, np.argwhere(skeleton)))

    def near(p):
        found = [(p[0] + dy, p[1] + dx) for dy, dx in AROUND]
        found = [q for q in found if q in points]
        # A diagonal step is not needed when a straight step leads to the same place.
        return [q for q in found if (q[0] == p[0] or q[1] == p[1]) or not ((q[0], p[1]) in points or (p[0], q[1]) in points)]

    links = {p: near(p) for p in points}
    used, paths = set(), []

    def walk(start, second):
        path = [start, second]
        used.add(frozenset((start, second)))
        while True:
            here, back = path[-1], path[max(0, len(path) - 7)]
            ways = [q for q in links[here] if frozenset((here, q)) not in used]
            if not ways:
                return path
            if len(links[here]) > 2:
                ahead = math.atan2(here[0] - back[0], here[1] - back[1])

                def bend(q):
                    far, last = q, here
                    for _ in range(5):
                        onward = [r for r in links[far] if r != last and r != here]
                        if not onward:
                            break
                        last, far = far, onward[0]
                    turn = math.atan2(far[0] - here[0], far[1] - here[1]) - ahead
                    return abs(math.atan2(math.sin(turn), math.cos(turn)))
                ways.sort(key=bend)
                if bend(ways[0]) > 0.7:
                    return path
            used.add(frozenset((here, ways[0])))
            path.append(ways[0])

    ends = sorted(p for p in points if len(links[p]) == 1)
    for p in ends + sorted(p for p in points if len(links[p]) > 2) + sorted(points):
        for q in links[p]:
            if frozenset((p, q)) not in used:
                paths.append(walk(p, q))
        if not links[p]:
            paths.append([p, p])
    return paths


def simplify(points, slack):
    if len(points) < 3:
        return points
    a, b = np.array(points[0], float), np.array(points[-1], float)
    p, line = np.array(points, float), b - a
    size = np.hypot(*line)
    away = np.abs(line[0] * (p[:, 1] - a[1]) - line[1] * (p[:, 0] - a[0])) / size if size > 1e-6 else np.hypot(*(p - a).T)
    k = int(away.argmax())
    if away[k] <= slack:
        return [points[0], points[-1]]
    return simplify(points[:k + 1], slack)[:-1] + simplify(points[k:], slack)


def outline(area):
    """The outer edge of a shape as a closed line, following its real corners and curves."""
    grid = np.pad(area, 1)
    ahead = {}
    for y, x in np.argwhere(grid):  # walk along the pixel sides with the shape on the right
        for (dy, dx), a, b in (((-1, 0), (x, y), (x + 1, y)), ((0, 1), (x + 1, y), (x + 1, y + 1)),
                               ((1, 0), (x + 1, y + 1), (x, y + 1)), ((0, -1), (x, y + 1), (x, y))):
            if not grid[y + dy, x + dx]:
                ahead.setdefault(a, []).append(b)
    loops = []
    while ahead:
        start = next(iter(ahead))
        loop, here = [start], start
        while here in ahead:
            onward = ahead[here].pop()
            if not ahead[here]:
                del ahead[here]
            here = onward
            loop.append(here)
        loops.append(loop)
    loop = np.array(max(loops, key=len), float) - 1.5
    soft = np.stack([ndimage.uniform_filter1d(loop[:-1, c], 7, mode="wrap") for c in (0, 1)], 1)
    half = len(soft) // 2
    points = simplify([tuple(p) for p in soft[:half + 1]], 0.6)[:-1] + simplify([tuple(p) for p in soft[half:]], 0.6)
    return points + [points[0]]


def colours(rgb):
    """0 white, 1 cyan, 2 yellow for every pixel."""
    high, low = rgb.max(2), rgb.min(2)
    strong = (high - low) > 0.30 * np.maximum(high, 1)
    warm = rgb[..., 0] > rgb[..., 2]
    return np.where(~strong, 0, np.where(warm, 2, 1))


def trace(path, most=150):
    """Return (svg text, picture with a clear background)."""
    image = Image.open(path).convert("RGB")
    height = round(WIDE * image.height / image.width)
    rgb = np.asarray(image.resize((WIDE, height), Image.LANCZOS), float)
    mask, strength = line_mask(rgb)
    if mask.mean() > 0.4:
        raise TraceError("the picture is filled in, not a line drawing")
    depth = ndimage.distance_transform_edt(mask)
    first = thin(mask)
    line_half = float(np.median(depth[first]))
    kind = colours(np.stack([ndimage.median_filter(rgb[..., c], 5) for c in range(3)], 2))
    lines, blocks, limit = mask.copy(), [], min(18.0, max(9.0, 1.9 * line_half))
    for tint in range(3):  # each colour by itself, so a mark inside a filled shape is not swallowed
        own = ndimage.binary_opening(mask & (kind == tint))
        inner = ndimage.distance_transform_edt(own)
        parts, count = ndimage.label(inner > limit)
        pieces, _ = ndimage.label(own)
        for n in range(1, count + 1):
            area = ndimage.binary_dilation(parts == n, iterations=int(limit) + 2, mask=own)
            piece = pieces == pieces[parts == n][0]
            if piece.sum() < 1.4 * area.sum():  # no thin lines attached, so keep its exact corners
                area = piece
            whole = ndimage.binary_fill_holes(area)
            if whole.sum() < 3 * float(inner[parts == n].max()) ** 2:
                continue
            gaps, found = ndimage.label(whole & ~mask)
            blocks.append((area.sum(), [(outline(whole), tint)] + [(outline(gaps == g), 3) for g in range(1, found + 1) if (gaps == g).sum() > 60]))
            edge = ndimage.binary_dilation(area, iterations=4)
            lines &= ~(area | (edge & (kind == tint)) | (ndimage.binary_dilation(area) & edge))
    labels, _ = ndimage.label(lines, np.ones((3, 3)))
    small = np.bincount(labels.ravel()) < 45
    small[0] = False
    lines[small[labels]] = False
    if blocks:
        depth = ndimage.distance_transform_edt(lines) + 1
    skeleton = thin(lines) if blocks else first
    beside = ndimage.convolve(skeleton.astype(int), np.ones((3, 3), int), mode="constant") - 1
    crossing = set(map(tuple, np.argwhere(skeleton & (beside > 2))))
    strokes = []
    for line in follow(skeleton):
        length = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
        wide = 2 * float(np.median([depth[p] for p in line]))
        if (line[0] in crossing or line[-1] in crossing) and length < 0.8 * wide:
            continue  # a small spur where the thinning met a corner
        inside = line[2:-2] or line
        tint = np.bincount([kind[p] for p in inside], minlength=3)
        # Colours change where two objects touch, so split long lines there.
        parts, start = [], 0
        if tint.max() < 0.9 * tint.sum() and len(line) > 40:
            smooth = ndimage.median_filter(np.array([kind[p] for p in line]), 25)
            for i in range(1, len(line) + 1):
                if i == len(line) or smooth[i] != smooth[start]:
                    if i - start > 12:
                        parts.append((line[max(0, start - 1):i], int(smooth[start])))
                    start = i
        for piece, colour in parts or [(line, int(tint.argmax()))]:
            xy = np.array([(x, y) for y, x in piece], float)
            if len(xy) > 9:
                closed = math.dist(xy[0], xy[-1]) < 3
                soft = np.stack([ndimage.uniform_filter1d(xy[:, c], 5, mode="wrap" if closed else "nearest") for c in (0, 1)], 1)
                if not closed:
                    soft[0], soft[-1] = xy[0], xy[-1]
                xy = soft
            points = simplify([tuple(p) for p in xy], 0.45)
            if math.dist(piece[0], piece[-1]) < 3 and len(piece) > 20:
                points.append(points[0])
            strokes.append((sum(math.dist(a, b) for a, b in zip(points, points[1:])), points, colour,
                            min(max(2 * float(np.median([depth[p] for p in piece])), 5), 46)))
    lined = len(strokes)
    for _, shapes in sorted(blocks, key=lambda b: -b[0]):
        for edge, tint in shapes:
            strokes.append((sum(math.dist(a, b) for a, b in zip(edge, edge[1:])), edge, tint, -1))
    if not strokes:
        raise TraceError("no lines were found")
    blocks, strokes = strokes[lined:], sorted(strokes[:lined], key=lambda s: -s[0])[:most]
    lines = sorted(s[3] for s in strokes if s[3] > 0) or [12]
    usual = lines[len(lines) // 2]
    # Trim the empty space around the drawing, so it fills its place in the video.
    xs, ys = [x for s in strokes + blocks for x, _ in s[1]], [y for s in strokes + blocks for _, y in s[1]]
    left, top, margin = min(xs), min(ys), 30
    across, down = max(xs) - left + 2 * margin, max(ys) - top + 2 * margin
    strokes, blocks = ([(s[0], [(x - left + margin, y - top + margin) for x, y in s[1]], s[2], s[3]) for s in group] for group in (strokes, blocks))
    # Main outlines first, then details from left to right, the way a hand would draw it.
    big = [s for s in strokes if s[0] > 0.45 * strokes[0][0]]
    rest = sorted((s for s in strokes if s[0] <= 0.45 * strokes[0][0]), key=lambda s: (min(p[0] for p in s[1]) // 160, min(p[1] for p in s[1])))
    rows = []
    for length, points, colour, wide in blocks + sorted(big, key=lambda s: min(p[0] for p in s[1])) + rest:  # filled shapes lie under the lines
        fill = ""
        if wide < 0:
            wide, fill = 3, f' fill="{COLOURS[colour]}"'
        elif length > 1.5 * wide and abs(wide - usual) < 0.35 * usual:
            wide = min(usual, 0.0125 * max(across, 1.25 * down))  # the same line weight as the studio's own drawings
        d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
        rows.append(f'<path stroke="{COLOURS[colour]}" stroke-width="{wide:.1f}"{fill} d="{d}"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {across:.0f} {down:.0f}"><g fill="none" stroke-linecap="round" '
           f'stroke-linejoin="round">{"".join(rows)}</g></svg>')
    clear = np.dstack([np.array([[255, 255, 255], [39, 211, 245], [255, 217, 59]])[kind], np.clip((strength - 0.2) / 0.45, 0, 1) * 255 *
                       ndimage.binary_dilation(mask, iterations=2)]).astype(np.uint8)
    frame = (max(0, round(left - margin)), max(0, round(top - margin)), min(WIDE, round(left - margin + across)), min(height, round(top - margin + down)))
    return svg, Image.fromarray(clear, "RGBA").crop(frame)
