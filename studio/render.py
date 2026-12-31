"""Turn one project folder into finished videos with FFmpeg."""
import hashlib
import json
from pathlib import Path

from . import backgrounds, blinks, captions, cartoon, doodles, music, presenter_clips, script, timing, voices
from .media import AUDIO, RenderError, duration, ffmpeg, fingerprint, join, listen, need_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
# Where things go when she and a drawing share the screen: the drawing's box, and her left, top and width.
TOGETHER = {"9x16": dict(image_box=[140, 390, 800, 330], presenter=[180, 500, 720]),
            "16x9": dict(image_box=[170, 230, 860, 520], presenter=[1130, -60, 700])}

# Where a cartoon presenter stands: left, top and width. Her bun is tall, so she stands a little lower.
CARTOON = {"9x16": [40, 290, 1000], "16x9": [600, 60, 720]}
CARTOON_TOGETHER = {"9x16": [200, 650, 680], "16x9": [1150, 50, 660]}

CAMERA = 0.07       # how much closer the camera comes to a realistic presenter
CAMERA_SECONDS = 6  # one move in and out again takes about this long


def camera(frames, fps):
    """Slowly in towards her face and out again, always starting and ending at the normal size."""
    turns = max(1, round(frames / fps / CAMERA_SECONDS))
    closer = round(CAMERA * min(1, frames / fps / turns / 4), 4)  # a short scene gets a smaller move, not a faster one
    # Every corner is moved by a part of a pixel at a time, so a slow move does not shake.
    part = f"(1-1/(1+{closer}*(1-cos(2*PI*on*{turns}/{max(1, frames - 1)}))/2))"
    left, right, top, bottom = f"W*0.5*{part}", f"W-W*0.5*{part}", f"H*0.4*{part}", f"H-H*0.6*{part}"
    points = ":".join(f"{n}='{v}'" for n, v in zip(("x0", "y0", "x1", "y1", "x2", "y2", "x3", "y3"), (left, top, right, top, left, bottom, right, bottom)))
    return f"perspective={points}:interpolation=cubic:sense=source:eval=frame"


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
    for n, s in enumerate(scenes, 1):
        if s.presenter and s.image and not s.image.lower().endswith(".svg"):
            raise RenderError(f"Scene {n}: the presenter can only share the screen with a moving drawing (.svg), not {s.image}.")
        if s.presenter and s.image and "<text" in (project / "assets" / s.image).read_text(encoding="utf-8"):
            raise RenderError(f"Scene {n}: a diagram needs the whole screen, because its words would be too small beside the presenter.")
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


def scene_clip(project, build, scene, frames, brand, layout, back=None):
    """Render one silent scene. Unchanged scenes are reused from the build folder."""
    image = project / "assets" / scene.image if scene.image else None
    key = json.dumps([fingerprint(image) if image else "", scene.motion, frames, brand["fps"], brand["zoom"],
                      brand["colours"]["background"], layout["size"], layout["image_box"]] + ([back.name] if back else []))
    clip = build / f"scene_{hashlib.sha256(key.encode()).hexdigest()[:16]}.mp4"
    if clip.exists():
        return clip, True
    width, height = layout["size"]
    x, y, bw, bh = (2 * v for v in layout["image_box"])  # drawn at double size for smooth zoom
    still = clip.with_suffix(".png")
    base = ["-f", "lavfi", "-i", f"color=0x{brand['colours']['background'][1:]}:s={2 * width}x{2 * height}"]
    under = "[0:v]null[b];"
    if back:
        base, under = ["-i", back], f"[0:v]scale={2 * width}:{2 * height}:flags=bicubic,format=rgb24[b];"
    if image:
        ffmpeg(*base, "-i", image, "-filter_complex",
               f"[1:v]format=rgba,scale={bw}:{bh}:force_original_aspect_ratio=decrease:flags=lanczos[i];{under}"
               f"[b][i]overlay={x}+({bw}-w)/2:{y}+({bh}-h)/2:format=auto,format=rgb24", "-frames:v", "1", still)
    else:
        ffmpeg(*base, "-vf", f"scale={2 * width}:{2 * height}:flags=bicubic", "-frames:v", "1", still)
    step = f"{brand['zoom']}*on/{max(frames - 1, 1)}"
    zoom = {"in": f"1+{step}", "out": f"1+{brand['zoom']}-{step}", "none": "1"}[scene.motion]
    part = clip.with_name("part_" + clip.name)
    ffmpeg("-i", still, "-vf",
           f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={width}x{height}:fps={brand['fps']},"
           "format=yuv420p", "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", part)
    part.replace(clip)
    return clip, False


def shade(build, *source):
    """The average brightness and colour of the top left corner, as three numbers."""
    spot = build / "corner.yuv"
    ffmpeg(*source, "-vf", "format=yuv444p,crop=120:24:0:0", "-frames:v", "1", "-f", "rawvideo", spot)
    data = spot.read_bytes()
    third = len(data) // 3
    return [sum(data[i * third:(i + 1) * third]) / third for i in range(3)]


def doodle_scene(project, build, scene, frames, brand, layout, her=None, back=None):
    """A scene whose image is an .svg: the lines draw themselves, then move a little.

    With her clip, she is placed on the background first and the drawing appears beside her.
    """
    drawing = (project / "assets" / scene.image).read_text(encoding="utf-8")
    try:
        rows = doodles.animate(drawing, layout["size"], layout["image_box"], frames, brand["fps"], brand["zoom"], scene.motion)
    except (doodles.DoodleError, ValueError, IndexError, SyntaxError) as error:
        raise RenderError(f"{scene.image} cannot be animated: {error}. Use its .png instead.")
    background = brand["colours"]["background"][1:]
    name = "scene_" + hashlib.sha256((rows + background + (json.dumps([fingerprint(her), layout["presenter"]]) if her else "") + (back.name if back else "")).encode()).hexdigest()[:16]
    clip = build / f"{name}.mp4"
    if clip.exists():
        return clip, True
    (build / f"{name}.ass").write_text(rows, encoding="utf-8")
    width, height = layout["size"]
    part = clip.with_name("part_" + clip.name)
    empty = ["-f", "lavfi", "-i", f"color=0x{background}:s={width}x{height}:r={brand['fps']}"]
    if her:
        left, top, wide = layout["presenter"]
        high = round(wide * 8 / 9) * 2
        # Her clip comes out a touch darker than the background. It is corrected, and its edges fade out, so no box shows.
        change = [a - b for a, b in zip(shade(build, *empty), shade(build, "-i", her))]
        level = ":".join(f"{c}=clip(val{d:+.2f}\\,0\\,255)" for c, d in zip("yuv", change))
        soft = "255*min(1,min(min(X,W-1-X),min(Y,H-1-Y))/70)"
        look = ["-i", her, "-filter_complex",
                f"[0:v]format=yuv420p[b];[1:v]fps={brand['fps']},scale={wide}:{high}:flags=lanczos,setsar=1,lutyuv={level},tpad=stop=-1:stop_mode=clone,format=yuva420p[c];"
                f"color=white:s={wide}x{high}:r={brand['fps']}:d=0.01,format=gray,geq=lum='{soft}',loop=-1:1[m];[c][m]alphamerge[p];"
                f"[b][p]overlay={left}:{top}:shortest=0,format=rgb24,ass={name}.ass,format=yuv420p[v]", "-map", "[v]"]
    else:
        look = ["-vf", f"format=rgb24,ass={name}.ass,format=yuv420p"]
    under = ["-loop", "1", "-framerate", brand["fps"], "-i", back] if back else empty
    ffmpeg(*under, *look, "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "16", part, cwd=build)
    part.replace(clip)
    (build / f"{name}.ass").unlink()  # several MB, and only needed while drawing
    return clip, False


def presenter_scene(build, clip, frames, brand, layout, back=None, moving=True):
    """Fit the presenter's clip to one scene: full screen when tall, centred when wide."""
    key = json.dumps([fingerprint(clip), frames, brand["fps"], brand["colours"]["background"], layout["size"]] + ([back.name] if back else []) + ([CAMERA, CAMERA_SECONDS] if moving else []))
    made = build / f"scene_{hashlib.sha256(key.encode()).hexdigest()[:16]}.mp4"
    if made.exists():
        return made, True
    width, height = layout["size"]
    fit = "increase" if height > width else "decrease"
    move = camera(frames, brand["fps"]) + "," if moving else ""
    part = made.with_name("part_" + made.name)
    if back and width > height:  # she stands in the middle, with the background on both sides
        ffmpeg("-loop", "1", "-framerate", brand["fps"], "-i", back, "-i", clip, "-an", "-filter_complex",
               f"[1:v]fps={brand['fps']},scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,setsar=1,"
               "tpad=stop=-1:stop_mode=clone," + move + "null[p];[0:v][p]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]", "-map", "[v]",
               "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", part)
        part.replace(made)
        return made, False
    ffmpeg("-i", clip, "-an", "-vf",
           f"fps={brand['fps']},scale={width}:{height}:force_original_aspect_ratio={fit}:force_divisible_by=2:flags=lanczos,"
           f"crop='min(iw,{width})':'min(ih,{height})',tpad=stop=-1:stop_mode=clone,{move}"  # the camera moves inside her frame
           f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:0x{brand['colours']['background'][1:]},setsar=1,"
           "format=yuv420p",
           "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", part)
    part.replace(made)
    return made, False


def cartoon_scene(project, build, scene, frames, brand, layout, place, begin, words, levels, back=None):
    """A cartoon presenter drawn for exactly these words, with a drawing beside her when the scene has one."""
    size, fps, background = layout["size"], brand["fps"], brand["colours"]["background"]
    rows = ""
    if scene.image:
        drawing = (project / "assets" / scene.image).read_text(encoding="utf-8")
        try:
            rows = doodles.animate(drawing, size, layout["image_box"], frames, fps, brand["zoom"], scene.motion)
        except (doodles.DoodleError, ValueError, IndexError, SyntaxError) as error:
            raise RenderError(f"{scene.image} cannot be animated: {error}. Choose another drawing.")
    first, last = int(begin * blinks.FPS), int((begin + frames / fps) * blinks.FPS) + 2
    key = json.dumps([cartoon.VERSION, scene.presenter, place, size, frames, fps, background, back.name if back else "", rows,
                      [(w.text, round(w.start - begin, 3), round(w.end - begin, 3)) for w in words], [round(x) for x in levels[first:last]]])
    name = "scene_" + hashlib.sha256(key.encode()).hexdigest()[:16]
    clip = build / f"{name}.mp4"
    if clip.exists():
        return clip, True
    her, beside = build / f"{name}_her.ass", build / f"{name}.ass"
    her.write_text(cartoon.scene(scene.presenter, place, size, frames, fps, begin, words, levels), encoding="utf-8")
    beside.write_text(rows, encoding="utf-8")
    part = clip.with_name("part_" + clip.name)
    under = ["-loop", "1", "-framerate", fps, "-i", back] if back else ["-f", "lavfi", "-i", f"color=0x{background[1:]}:s={size[0]}x{size[1]}:r={fps}"]
    ffmpeg(*under, "-vf", f"format=rgb24,ass={her.name}," + (f"ass={beside.name}," if rows else "") + "format=yuv420p", "-frames:v", frames,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", part, cwd=build)
    part.replace(clip)
    her.unlink()
    beside.unlink()
    return clip, False


def used(project, scenes):
    """Fingerprints of the pictures in the video, so a replaced one is noticed even when the new file is older."""
    paths = [project / "assets" / s.image for s in scenes if s.image]
    if backgrounds.chosen(project) == backgrounds.OWN:
        paths.append(backgrounds.own_picture(project))
    return {p.relative_to(project).as_posix(): fingerprint(p) for p in paths if p and p.is_file()}


def loudness(build, voice):
    """How loud the narration is, 25 times a second."""
    plain = build / "loudness.wav"
    ffmpeg("-i", voice, "-vn", "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", plain)
    levels = blinks.loudness(plain)
    plain.unlink()
    return levels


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


def with_music(project, build, scenes, voice, cuts, fps):
    """The narration with music and soft effects, or just the narration when neither is wanted."""
    chosen = music.settings(project)
    if chosen["music"] == "none" and not chosen["effects"]:
        return voice
    moments = [(cut / fps, "swish") for cut in cuts[1:-1]]
    for i, scene in enumerate(scenes):
        mark = next((m for m in ("warning", "check", "cross") if scene.image.lower().endswith(f"_{m}.svg")), "")
        if mark:
            drawing = (project / "assets" / scene.image).read_text(encoding="utf-8")
            moments.append((cuts[i] / fps + doodles.finished(drawing, (cuts[i + 1] - cuts[i]) / fps), mark))
    try:
        sound = music.add(voice, build / "with_music.wav", chosen, moments)
    except (ImportError, MemoryError) as problem:
        print(f"  The music could not be made, so this video has only the voice ({type(problem).__name__}).")
        return voice
    print(f"  Music: {chosen['music']}, sound effects: {'on' if chosen['effects'] else 'off'}")
    return sound


def render(project, names):
    project, brand, scenes, voice, words, total, cuts, cloned = plan(project)
    build, exports, fps = project / "build", project / "exports", brand["fps"]
    shown, seen = presenter_clips.ready(project, scenes, voice, cuts, fps), used(project, scenes)
    sound = with_music(project, build, scenes, voice, cuts, fps)
    levels = loudness(build, voice) if any(cartoon.is_cartoon(s.presenter) for s in scenes) else []
    headlines = [(cuts[i] / fps, cuts[i + 1] / fps, s.headline) for i, s in enumerate(scenes)]

    made = []
    for name in names:
        layout = brand["formats"][name]
        reused, clips = 0, []
        back = backgrounds.picture(backgrounds.chosen(project), layout["size"], brand["colours"]["background"], build, backgrounds.own_picture(project))
        for i, scene in enumerate(scenes):
            frames = cuts[i + 1] - cuts[i]
            if cartoon.is_cartoon(scene.presenter):
                shared, place = ({**layout, **TOGETHER[name]}, CARTOON_TOGETHER[name]) if scene.image else (layout, CARTOON[name])
                clip, cached = cartoon_scene(project, build, scene, frames, brand, shared, place, cuts[i] / fps,
                                             [w for w in words if w.scene == i], levels, back)
            elif scene.presenter and scene.image:
                clip, cached = doodle_scene(project, build, scene, frames, brand, {**layout, **TOGETHER[name]}, shown[i],
                                            backgrounds.around_her(back, TOGETHER[name]["presenter"], brand["colours"]["background"]) if back else None)
            elif scene.presenter:
                clip, cached = presenter_scene(build, shown[i], frames, brand, layout, back, scene.motion != "none")
            elif scene.image.lower().endswith(".svg"):
                clip, cached = doodle_scene(project, build, scene, frames, brand, layout, back=back)
            else:
                clip, cached = scene_clip(project, build, scene, frames, brand, layout, back)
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
        # Music makes the sound stereo, which counts as louder, so that is taken off again.
        join(silent, sound, target, total, loudness=brand["loudness_lufs"] - (2 if sound != voice else 0))
        silent.unlink()
        target.with_suffix(".srt").write_text(captions.srt(groups, total), encoding="utf-8")
        print(f"  {name}: {target} ({reused} of {len(scenes)} scenes reused)")
        made.append(target)
    if set(names) == set(brand["formats"]):
        (exports / "pictures.json").write_text(json.dumps(seen), encoding="utf-8")
    return made
