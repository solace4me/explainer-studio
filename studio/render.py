"""Turn one project folder into finished videos with FFmpeg."""
import hashlib
import json
from pathlib import Path

from . import captions, doodles, presenter_clips, script, timing, voices
from .media import AUDIO, RenderError, duration, ffmpeg, fingerprint, join, listen, need_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
def find_voice(project):
    found = [p for p in sorted((project / "assets").glob("voice.*")) if p.suffix.lower() in AUDIO]
    if not found:
        raise RenderError(f"No recording found. Save it as {project / 'assets' / 'voice.m4a'} (wav or mp3 also work).")
    if len(found) > 1:
        raise RenderError("More than one recording found: " + ", ".join(p.name for p in found) + ". Keep one.")
    return found[0]


def load(project):
    path = project / "script.md"
    if not path.exists():
        raise RenderError(f"{path} does not exist.")
    title, scenes = script.parse(path.read_text(encoding="utf-8"))
    missing = [s.image for s in scenes if s.image and not (project / "assets" / s.image).exists()]
    if missing:
        raise RenderError("Missing images in the assets folder: " + ", ".join(missing))
    return title, scenes


def time_words(project, scenes, voice, total):
    words = timing.flatten(scenes)
    saved = project / "words.json"
    if saved.exists():
        data = json.loads(saved.read_text(encoding="utf-8"))
        if data["voice"] == fingerprint(voice) and data["words"]:
            share = timing.align(words, data["words"])
            return words, f"Whisper timing, {share:.0%} of script words matched"
        print("words.json belongs to a different recording, so it was ignored. Run transcribe again.")
    first, last, pauses = listen(voice, total)
    timing.fit_pauses(words, first, last, pauses)
    return words, f"timing estimated from {len(pauses)} pauses"


def scene_clip(project, build, scene, frames, brand, layout):
    """Render one silent scene. Unchanged scenes are reused from the build folder."""
    image = project / "assets" / scene.image if scene.image else None
    key = json.dumps([fingerprint(image) if image else "", scene.motion, frames, brand["fps"], brand["zoom"],
                      brand["colours"]["background"], layout["size"], layout["image_box"]])
    clip = build / f"scene_{hashlib.sha256(key.encode()).hexdigest()[:16]}.mp4"
    if clip.exists():
        return clip, True
    width, height = layout["size"]
    x, y, bw, bh = (2 * v for v in layout["image_box"])  # drawn at double size for smooth zoom
    still = clip.with_suffix(".png")
    base = ["-f", "lavfi", "-i", f"color=0x{brand['colours']['background'][1:]}:s={2 * width}x{2 * height}"]
    if image:
        ffmpeg(*base, "-i", image, "-filter_complex",
               f"[1:v]format=rgba,scale={bw}:{bh}:force_original_aspect_ratio=decrease:flags=lanczos[i];"
               f"[0:v][i]overlay={x}+({bw}-w)/2:{y}+({bh}-h)/2:format=auto,format=rgb24", "-frames:v", "1", still)
    else:
        ffmpeg(*base, "-frames:v", "1", still)
    step = f"{brand['zoom']}*on/{max(frames - 1, 1)}"
    zoom = {"in": f"1+{step}", "out": f"1+{brand['zoom']}-{step}", "none": "1"}[scene.motion]
    part = clip.with_name("part_" + clip.name)
    ffmpeg("-i", still, "-vf",
           f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={width}x{height}:fps={brand['fps']},"
           "format=yuv420p", "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", part)
    part.replace(clip)
    return clip, False


def doodle_scene(project, build, scene, frames, brand, layout):
    """A scene whose image is an .svg: the lines draw themselves, then move a little."""
    drawing = (project / "assets" / scene.image).read_text(encoding="utf-8")
    try:
        rows = doodles.animate(drawing, layout["size"], layout["image_box"], frames, brand["fps"], brand["zoom"], scene.motion)
    except (doodles.DoodleError, ValueError, IndexError, SyntaxError) as error:
        raise RenderError(f"{scene.image} cannot be animated: {error}. Use its .png instead.")
    background = brand["colours"]["background"][1:]
    name = "scene_" + hashlib.sha256((rows + background).encode()).hexdigest()[:16]
    clip = build / f"{name}.mp4"
    if clip.exists():
        return clip, True
    (build / f"{name}.ass").write_text(rows, encoding="utf-8")
    width, height = layout["size"]
    part = clip.with_name("part_" + clip.name)
    ffmpeg("-f", "lavfi", "-i", f"color=0x{background}:s={width}x{height}:r={brand['fps']}", "-vf",
           f"format=rgb24,ass={name}.ass,format=yuv420p", "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "16", part, cwd=build)
    part.replace(clip)
    (build / f"{name}.ass").unlink()  # several MB, and only needed while drawing
    return clip, False


def presenter_scene(build, clip, frames, brand, layout):
    """Fit the presenter's clip to one scene: full screen when tall, centred when wide."""
    key = json.dumps([fingerprint(clip), frames, brand["fps"], brand["colours"]["background"], layout["size"]])
    made = build / f"scene_{hashlib.sha256(key.encode()).hexdigest()[:16]}.mp4"
    if made.exists():
        return made, True
    width, height = layout["size"]
    fit = "increase" if height > width else "decrease"
    part = made.with_name("part_" + made.name)
    ffmpeg("-i", clip, "-an", "-vf",
           f"fps={brand['fps']},scale={width}:{height}:force_original_aspect_ratio={fit}:force_divisible_by=2:flags=lanczos,"
           f"crop='min(iw,{width})':'min(ih,{height})',"
           f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:0x{brand['colours']['background'][1:]},setsar=1,"
           "tpad=stop=-1:stop_mode=clone,format=yuv420p",
           "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", part)
    part.replace(made)
    return made, False


def plan(project):
    """Everything known before drawing: scenes, narration, word times and scene cuts."""
    need_ffmpeg()
    project = Path(project).resolve()
    brand = json.loads((ROOT / "brand" / "brand.json").read_text(encoding="utf-8"))
    title, scenes = load(project)
    build, exports = project / "build", project / "exports"
    build.mkdir(exist_ok=True)
    exports.mkdir(exist_ok=True)
    cloned = voices.load_state(project)["use"] == "clone"
    if cloned:
        voice, words, how = voices.narration(project, scenes, build)
        total = duration(voice)
    else:
        voice = find_voice(project)
        total = duration(voice)
        words, how = time_words(project, scenes, voice, total)
    print(f"{title}: {len(scenes)} scenes, {len(words)} words, {total:.1f} s, {how}")

    fps = brand["fps"]
    firsts = [next(w.start for w in words if w.scene == i) for i in range(len(scenes))]
    cuts = [0] + [round(t * fps) for t in firsts[1:]] + [round(total * fps)]
    if any(b <= a for a, b in zip(cuts, cuts[1:])):
        raise RenderError("A scene has no time on screen. Check that the recording matches the script.")
    return project, brand, scenes, voice, words, total, cuts, cloned


def render(project, names):
    project, brand, scenes, voice, words, total, cuts, cloned = plan(project)
    build, exports, fps = project / "build", project / "exports", brand["fps"]
    shown = presenter_clips.ready(project, scenes, voice, cuts, fps)
    headlines = [(cuts[i] / fps, cuts[i + 1] / fps, s.headline) for i, s in enumerate(scenes)]

    made = []
    for name in names:
        layout = brand["formats"][name]
        reused, clips = 0, []
        for i, scene in enumerate(scenes):
            frames = cuts[i + 1] - cuts[i]
            if scene.presenter:
                clip, cached = presenter_scene(build, shown[i], frames, brand, layout)
            elif scene.image.lower().endswith(".svg"):
                clip, cached = doodle_scene(project, build, scene, frames, brand, layout)
            else:
                clip, cached = scene_clip(project, build, scene, frames, brand, layout)
            clips.append(clip)
            reused += cached
        groups = captions.group(words, layout["caption"]["words"], layout["caption"]["chars"])
        # FFmpeg runs inside build/ so Windows drive letters never enter the filter text.
        (build / f"{name}.ass").write_text(captions.ass(groups, total, headlines, brand, layout), encoding="utf-8")
        (build / f"{name}.txt").write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
        target = exports / f"{project.name}_{name}{'_cloned' if cloned else ''}.mp4"
        silent = build / f"{name}_silent.mp4"
        ffmpeg("-f", "concat", "-safe", "0", "-i", f"{name}.txt", "-an", "-vf", f"ass={name}.ass",
               "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", fps, silent.name,
               cwd=build, limit=max(300, round(total * 15)))
        join(silent, voice, target, total, loudness=brand["loudness_lufs"])
        silent.unlink()
        target.with_suffix(".srt").write_text(captions.srt(groups, total), encoding="utf-8")
        print(f"  {name}: {target} ({reused} of {len(scenes)} scenes reused)")
        made.append(target)
    return made
