"""Simple diagrams with words in them, made from short typed lines.

steps    boxes from top to bottom with arrows between them
do       a list with a tick on every line
avoid    a list with a cross on every line
compare  two boxes side by side, such as before and after

A line may start with an icon in square brackets, such as "[phone] Fake call".
Without one, an icon is chosen from the words, or a number is shown.
"""
import hashlib
import re
from html import escape, unescape

from . import icons
from .media import RenderError

KINDS = {"steps": (2, 4), "do": (2, 4), "avoid": (2, 4), "compare": (2, 2)}
LONGEST = 44  # letters in one label


def fold(text, letters):
    """Break words into lines of at most this many letters."""
    rows = [""]
    for word in text.split():
        if rows[-1] and len(rows[-1]) + 1 + len(word) > letters:
            rows.append(word)
        else:
            rows[-1] = f"{rows[-1]} {word}".strip()
    return rows


def fit(text, width, height, largest, smallest, most):
    """The biggest letters that fit in a space: (size, lines)."""
    for size in range(largest, smallest - 1, -2):
        rows = fold(text, int(width / (size * 0.56)))
        if len(rows) <= most and len(rows) * size * 1.16 <= height and max(map(len, rows)) * size * 0.56 <= width:
            return size, rows
    raise RenderError(f'"{text}" is too long for a diagram. Use fewer or shorter words.')


def read(kind, lines):
    """Check what was typed and return (icon or "", heading or "", words) for each line."""
    if kind not in KINDS:
        raise RenderError("Choose what kind of diagram it is.")
    rows = [" ".join(re.sub(r"[{}\\]", "", str(x)).split()) for x in lines]
    rows = [r for r in rows if r]
    low, high = KINDS[kind]
    if not low <= len(rows) <= high:
        raise RenderError("Write exactly two lines, one for each side." if low == high else f"Write {low} to {high} short lines.")
    out = []
    for n, row in enumerate(rows):
        icon, heading = "", ("Before", "After")[n] if kind == "compare" else ""
        found = re.search(r"\[([^\]]*)\]", row)
        if found:
            icon = "_".join(found.group(1).lower().split())
            row = " ".join((row[:found.start()] + row[found.end():]).split())
            if icon not in icons.ICONS:
                raise RenderError(f'There is no icon called "{found.group(1)}".')
        if kind == "compare" and ":" in row:
            heading, row = (x.strip() for x in row.split(":", 1))
        if not row or len(row) > LONGEST or len(heading) > 14:
            raise RenderError(f'"{row or heading}" does not fit. Each line can have up to {LONGEST} letters, and a heading up to 14.')
        if not icon and kind in ("steps", "compare"):
            icon = next(iter(icons.mentioned(row)), "")
        out.append((icon, heading, row))
    return out


def words(x, y, size, text, colour="#FFFFFF", middle=False):
    return (f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" font-family="Arial, sans-serif" font-weight="bold" fill="{colour}" stroke="none"'
            f'{" text-anchor=" + chr(34) + "middle" + chr(34) if middle else ""} dominant-baseline="central">{escape(text)}</text>')


def block(x, y, size, rows, middle=False):
    """Several lines of words, centred around y."""
    return "".join(words(x, y + (n - (len(rows) - 1) / 2) * size * 1.16, size, row, middle=middle) for n, row in enumerate(rows))


def build(kind, lines):
    """The .svg text of one diagram. The typed lines are kept inside, so it can be edited later."""
    rows, parts = read(kind, lines), []
    if kind == "compare":
        for n, (icon, heading, text) in enumerate(rows):
            left, colour = 15 + n * 500, ("#FFD93B", "#27D3F5")[n]
            size, folded = fit(text, 420, 250, 66, 42, 4)
            parts += [f'<rect stroke="{colour}" x="{left}" y="150" width="470" height="600" rx="26"/>', words(left + 235, 84, 66, heading, colour, True)]
            if icon:
                parts.append(icons.placed(icons.ICONS[icon][1], left + 235, 320, 1.15))
            parts.append(block(left + 235, 600 if icon else 450, size, folded, True))
            if not n:
                parts.append("")
        body = parts
    else:
        gap = 66 if kind == "steps" else 30
        high = min(220, (780 - gap * (len(rows) - 1)) / len(rows))
        top = 400 - (high * len(rows) + gap * (len(rows) - 1)) / 2
        same = min(fit(r[2], 640, high - 22, 70, 42, 2)[0] for r in rows)  # every line in the same size
        for n, (icon, _, text) in enumerate(rows):
            y = top + n * (high + gap)
            middle = y + high / 2
            if n and kind == "steps":
                parts.append(f'<path data-move="pulse" stroke="#FFD93B" d="M500 {y - gap + 12:.0f}v{gap - 24}M482 {y - 30:.0f}l18 18l18-18"/>')
            parts.append(f'<rect x="20" y="{y:.0f}" width="960" height="{high:.0f}" rx="26"/>')
            if kind != "steps":
                parts.append(icons.placed(icons.MARKS["check" if kind == "do" else "cross"], 150, middle, high / 190))
            elif icon:
                parts.append(icons.placed(icons.ICONS[icon][1], 150, middle, high / 290))
            else:
                parts += [f'<circle stroke="#27D3F5" cx="150" cy="{middle:.0f}" r="{high * 0.33:.0f}"/>', words(150, middle, round(high * 0.36), str(n + 1), "#27D3F5", True)]
            parts.append(block(290, middle, same, fit(text, 640, high - 22, same, 42, 2)[1]))
        body = parts
    typed = escape(kind + "\n" + "\n".join(" ".join(str(x).split()) for x in lines if str(x).strip()), quote=True).replace("\n", "&#10;")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 800" data-diagram="{typed}"><g fill="none" stroke="#FFFFFF" stroke-width="10" '
            f'stroke-linecap="round" stroke-linejoin="round">{"".join(body)}</g></svg>')


def typed(svg):
    """What was typed to make a diagram: (kind, text). Empty for other drawings."""
    found = re.search(r'data-diagram="([^"]*)"', svg[:3000])
    kind, _, text = unescape(found.group(1)).partition("\n") if found else ("", "", "")
    return kind, text


def file_name(kind, lines):
    first = "_".join(re.findall(r"[a-z0-9]+", re.sub(r"\[.*?\]", "", str(lines[0]).lower()))[:3])
    return f"diagram_{kind}_{first or 'words'}_{hashlib.sha256((kind + chr(10).join(map(str, lines))).encode()).hexdigest()[:6]}.svg"


def save(project, kind, lines):
    """Draw a diagram into a video's folder and return its place for the script."""
    drawn = build(kind, lines)
    target = project / "assets" / "svg" / file_name(kind, lines)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(drawn, encoding="utf-8")
    from . import pictures  # it uses this file too
    pictures.remember("diagram", target)
    return f"svg/{target.name}"
