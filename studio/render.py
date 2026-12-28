"""Turn one project folder into finished videos with FFmpeg."""
import hashlib
import json
from pathlib import Path

from . import captions, script, timing, voices
from .media import AUDIO, RenderError, duration, ffmpeg, fingerprint, listen, need_ffmpeg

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


def render(project, names):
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
    headlines = [(cuts[i] / fps, cuts[i + 1] / fps, s.headline) for i, s in enumerate(scenes)]

    made = []
    for name in names:
        layout = brand["formats"][name]
        reused, clips = 0, []
        for i, scene in enumerate(scenes):
            clip, cached = scene_clip(project, build, scene, cuts[i + 1] - cuts[i], brand, layout)
            clips.append(clip)
            reused += cached
        groups = captions.group(words, layout["caption"]["words"], layout["caption"]["chars"])
        # FFmpeg runs inside build/ so Windows drive letters never enter the filter text.
        (build / f"{name}.ass").write_text(captions.ass(groups, total, headlines, brand, layout), encoding="utf-8")
        (build / f"{name}.txt").write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
        target = exports / f"{project.name}_{name}{'_cloned' if cloned else ''}.mp4"
        ffmpeg("-f", "concat", "-safe", "0", "-i", f"{name}.txt", "-i", voice, "-map", "0:v", "-map", "1:a:0",
               "-vf", f"ass={name}.ass", "-af", f"loudnorm=I={brand['loudness_lufs']}:TP=-1.5:LRA=11",
               "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", fps,
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", target, cwd=build)
        target.with_suffix(".srt").write_text(captions.srt(groups, total), encoding="utf-8")
        print(f"  {name}: {target} ({reused} of {len(scenes)} scenes reused)")
        made.append(target)
    return made
