"""Quiet backgrounds behind the drawings. They stay dark, so white lines and words are easy to read."""
import hashlib
import json
from pathlib import Path

from .media import RenderError, ffmpeg, fingerprint

OWN = "your picture"
# How much light each pattern adds at one point, from 0 to about 1. X, Y, W and H are pixels.
SOFT = "exp(-(pow((X/W-0.5)/0.42,2)+pow((Y/H-0.42)/0.4,2)))"
NAMES = {
    "plain": "",
    "glow": f"0.65*{SOFT}",
    "dots": f"(0.35*{SOFT}+0.75*lt(hypot(mod(X,72)-36,mod(Y,72)-36),3.4)*(0.35+0.65*(1-{SOFT})))",
    "grid": f"(0.35*{SOFT}+0.42*max(lt(mod(X,120),2),lt(mod(Y,120),2))*(0.25+0.75*(1-{SOFT})))",
    "waves": f"(0.4*{SOFT}+0.55*(" + "+".join(f"lt(abs(Y-H*{0.8 + n * 0.045:.3f}-26*sin(X/{150 + n * 23}+{n * 1.3:.1f})),1.7)" for n in range(4)) + "))",
}
LIGHT = (20, 52, 84)  # what full light adds to red, green and blue


def own_picture(project):
    for ending in (".png", ".jpg", ".jpeg"):
        path = Path(project) / "assets" / f"background{ending}"
        if path.exists():
            return path
    return None


def chosen(project):
    path = Path(project) / "look.json"
    try:
        name = json.loads(path.read_text(encoding="utf-8")).get("background", "plain") if path.exists() else "plain"
    except (ValueError, AttributeError):
        name = "plain"
    return name if name in NAMES or name == OWN and own_picture(project) else "plain"


def save(project, name):
    if name not in NAMES and not (name == OWN and own_picture(project)):
        raise RenderError("That background was not found.")
    (Path(project) / "look.json").write_text(json.dumps(dict(background=name), indent=1), encoding="utf-8")


def picture(name, size, navy, folder, own=None):
    """Make the background once in this size and return its place. None means plain."""
    if name == "plain":
        return None
    width, height = size
    base = [int(navy[i:i + 2], 16) for i in (1, 3, 5)]
    key = json.dumps([name, NAMES.get(name), size, navy, LIGHT, fingerprint(own) if own else "", 1])
    target = Path(folder) / f"back_{hashlib.sha256(key.encode()).hexdigest()[:12]}.png"
    if target.exists():
        return target
    part = target.with_name("part_" + target.name)
    if name == OWN:
        # Soft, dark and tinted with the brand colour, so it never fights with the words.
        ffmpeg("-i", own, "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},gblur=sigma={width / 260:.1f},format=rgb24,"
               f"lutrgb=r='val*0.24+{base[0] * 0.76:.0f}':g='val*0.24+{base[1] * 0.76:.0f}':b='val*0.24+{base[2] * 0.76:.0f}'",
               "-frames:v", "1", "-update", "1", part)
    else:
        # A tiny random change in every pixel hides the steps that dark gradients would show.
        colours = ":".join(f"{c}='{b}+{add}*{NAMES[name]}+random({i})-0.5'" for i, (c, b, add) in enumerate(zip("rgb", base, LIGHT)))
        ffmpeg("-f", "lavfi", "-i", f"color=0x{navy[1:]}:s={width}x{height}:r=1", "-vf", f"format=rgb24,geq={colours}", "-frames:v", "1", "-update", "1", part)
    part.replace(target)
    return target


def around_her(back, place, navy):
    """The same background, fading to the plain colour where she stands, because her clip has that colour behind her."""
    left, top, wide = place
    target = back.with_name(f"{back.stem}_her{left}.png")
    if target.exists():
        return target
    x, y = left + wide / 2, top + wide * 8 / 9
    keep = f"(1-exp(-pow(abs(X-{x:.0f})/{wide * 0.85:.0f},6)-pow(abs(Y-{y:.0f})/{wide * 1.4:.0f},6)))"
    base = [int(navy[i:i + 2], 16) for i in (1, 3, 5)]
    colours = ":".join(f"{c}='{b}+({c}(X,Y)-{b})*{keep}+random({i})-0.5'" for i, (c, b) in enumerate(zip("rgb", base)))
    part = target.with_name("part_" + target.name)
    ffmpeg("-i", back, "-vf", f"format=rgb24,geq={colours}", "-frames:v", "1", "-update", "1", part)
    part.replace(target)
    return target
