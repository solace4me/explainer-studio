"""The studio window: a small web page served only to this computer.

Every button runs the same tools as the .bat files, one job at a time, and
shows what they print. Nothing here is reachable from another computer.
"""
import functools
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from . import backgrounds, cartoon, describe, diagrams, exporter, icons, library, music, pictures, presenter_clips, render, rights, script, thumbnails, voices, writer
from .media import AUDIO, RenderError

ROOT = Path(__file__).resolve().parent.parent
PROJECTS = ROOT / "projects"
PAGE = Path(__file__).with_name("window.html")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}")
SHOWN = {".mp4", ".wav", ".mp3", ".m4a", ".jpg", ".png", ".svg", ".srt"}
# Harmless messages from the voice package about a tool that this studio does not use.
NOISE = ("'sox' is not recognized", "operable program or batch file", "SoX could not be found", "do not have SoX", "sox.sourceforge.net",
         "SoX, double-check your", "path variables.")
FOLDERS = ("assets", "voice", "presenter", "exports")
BIGGEST = 200_000
Problem = (RenderError, script.ScriptError, icons.IconError)


def project_folder(name):
    folder = PROJECTS / name
    if not NAME.fullmatch(name) or not (folder / "script.md").is_file():
        raise RenderError("That video was not found.")
    return folder


def changed(*paths):
    return max((p.stat().st_mtime for p in paths if p.exists()), default=0)


def link(project, path):
    where = path.relative_to(project).as_posix()
    return f"/files/{project.name}/{quote(where)}?v={int(path.stat().st_mtime)}"


def recording(project):
    return next((p for p in sorted((project / "assets").glob("voice.*")) if p.suffix.lower() in AUDIO), None)


def faces():
    names = {p.stem.removesuffix("_relaxed") for p in presenter_clips.FACES.glob("*.png") if not p.stem.endswith("_navy")}
    return sorted(names, key=lambda n: (not n.endswith(("_office", "_braids")), n)) + list(cartoon.LOOKS)


def together():
    """Looks that can share the screen with a drawing."""
    return [f for f in faces() if cartoon.is_cartoon(f) or (presenter_clips.FACES / f"{f}_navy.png").exists()]


def drawings(project):
    """This video's drawings first, then those of the other videos."""
    found = {}
    folders = [project] + sorted(p for p in PROJECTS.iterdir() if p.is_dir() and p != project)
    for folder in folders:
        for path in sorted((folder / "assets" / "svg").glob("*.svg")):
            found.setdefault(path.name, path)
    return found


def bring(project, name):
    """Copy a drawing into this video if it comes from another one."""
    source = drawings(project).get(name)
    if not source:
        raise RenderError("That drawing was not found.")
    target = project / "assets" / "svg" / name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return f"svg/{name}"


def built(project, spec):
    """Save a drawing made of icons in this video and return its place."""
    target = project / "assets" / "svg" / icons.file_name(spec)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(icons.build(spec), encoding="utf-8")
    pictures.remember("icons", target)
    return f"svg/{target.name}"


def sketch(project, image):
    """What was typed for a scene's diagram, so it can be changed. None for other drawings."""
    path = project / "assets" / image
    if not image.startswith("svg/diagram_") or not path.exists():
        return None
    kind, text = diagrams.typed(path.read_text(encoding="utf-8"))
    return dict(kind=kind, text=text) if kind else None


def add_diagram(project, number, kind, text):
    """Make a diagram from typed lines and show it in one scene."""
    image = diagrams.save(project, kind, [r for r in text.splitlines() if r.strip()])
    path = project / "script.md"
    path.write_text(script.change(path.read_text(encoding="utf-8-sig"), number, dict(image=image, presenter="")), encoding="utf-8")


def saved(ideas, scene):
    found = ideas.get(writer.words_key(scene))
    return found if isinstance(found, list) else []


def options(project, scene):
    listed = project / "assets" / "options" / "options.json"
    found = json.loads(listed.read_text(encoding="utf-8")).get(writer.words_key(scene)) if listed.exists() else None
    if not found:
        return []
    paths = [listed.with_name(f"{f}.svg") for f in found["files"]]
    return [dict(name=p.stem, picture=link(project, p), original=link(project, raw) if raw.exists() else "")
            for p in paths if p.exists() for raw in [p.with_name(f"{p.stem}_raw.png")]]


def lines(project, scenes, state):
    try:
        voice = voices.profile(state["voice"]) if state["voice"] else None
    except (RenderError, OSError):  # a voice whose files are gone
        voice = None
    out = []
    for n, (s, _, text) in enumerate(voices.script_lines(scenes), 1):
        entry = state["clips"].get(voices.clip_key(voice, text)) if voice else None
        clip = voices.chosen_clip(project, state, voice, text) if voice else None
        out.append(dict(number=n, scene=s, text=text, sound=link(project, clip) if clip else "",
                        take=entry["chosen"] + 1 if clip else 0, takes=len(entry["files"]) if clip else 0))
    return out


def details(name):
    project = project_folder(name)
    text = (project / "script.md").read_text(encoding="utf-8-sig")
    state = voices.load_state(project)
    exports, own = project / "exports", recording(project)
    info = dict(name=name, script=text, error="", title="", scenes=[], lines=[], faces=faces(), cartoons=list(cartoon.LOOKS), together=together(), background=backgrounds.chosen(project), backgrounds=[*backgrounds.NAMES, *([backgrounds.OWN] if backgrounds.own_picture(project) else [])],
                sound=music.settings(project), moods=list(music.MOODS),
                drawings=[dict(name=k, picture=link(v.parents[2], v)) for k, v in drawings(project).items()],
                voice=dict(use=state["use"], name=state["voice"], names=voices.names(), recording=link(project, own) if own else ""),
                clips=[], videos=[], thumbnails=[], status={}, writer=writer.state(), icons=list(icons.ICONS), marks=list(icons.MARKS), exported=None, folder=str(exporter.target(name)))
    for key in ("thumbnail", "description"):
        path = project / f"{key}.txt"
        info[key] = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    try:
        title, scenes = script.parse(text)
    except script.ScriptError as error:
        info["error"] = str(error)
        info["status"] = dict(script="problem")
        return info
    info["title"] = title
    info["rights"], info["after"] = rights.items(project, scenes, title), library.load(project)
    ideas = writer.ideas(project)
    info["scenes"] = [dict(role=s.role, headline=s.headline, image=s.image, presenter=s.presenter, motion=s.motion, lines=s.lines, diagram=sketch(project, s.image), charts=ideas.get("diagrams", {}).get(writer.words_key(s)) or [d for d in [writer.plain_diagram(s)] if d],
                           ideas=writer.best_drawings(" ".join(s.lines), saved(ideas, s), s.role),
                           options=options(project, s)) for s in scenes]
    info["seconds"] = round(sum(len(x.split()) for s in scenes for x in s.lines) / 150 * 60)
    info["lines"] = lines(project, scenes, state)
    shows = sum(presenter_clips.needs_clip(s) for s in scenes)
    pairs = sorted((p for p in (project / "presenter").glob("*_motion.mp4")), key=lambda p: -p.stat().st_mtime)
    for motion in sorted(pairs[:shows], key=lambda p: p.stat().st_mtime):
        final = motion.with_name(motion.name.replace("_motion", ""))
        speech = final.with_suffix(".wav")
        info["clips"].append(dict(motion=link(project, motion), final=link(project, final) if final.exists() else "",
                                  speech=link(project, speech) if speech.exists() else ""))
    ending = "_cloned" if state["use"] == "clone" else ""
    videos = [exports / f"{name}_{shape}{ending}.mp4" for shape in ("9x16", "16x9")]
    info["videos"] = [dict(name=v.name, video=link(project, v)) for v in videos if v.exists()]
    try:
        versions, state_now = thumbnails.read(project, scenes, title), thumbnails.state(project, scenes, title)
    except RenderError:  # said clearly when they are made
        versions, state_now = [], "unreadable"
    shots, last = thumbnails.current(project, len(versions)), thumbnails.made(project)
    info["thumbnails"] = [dict(name=p.name, picture=link(project, p)) for p in shots]

    words = changed(project / "script.md", project / "voice" / "voice.json", *([own] if own and state["use"] != "clone" else []))
    voiced = all(x["sound"] for x in info["lines"]) if state["use"] == "clone" else bool(own)
    made = [c for c in info["clips"] if c["final"]]
    final_clips = [p.with_name(p.name.replace("_motion", "")) for p in pairs[:shows]]

    def compare(there, output, *inputs):
        return "todo" if not there else "old" if output < max(inputs) else "ready"

    note = project / "presenter" / "made.txt"
    her = "none" if not shows else compare(len(made) == shows, changed(*final_clips), words)
    if her in ("ready", "old") and note.exists():
        her = "ready" if note.read_text(encoding="utf-8") == presenter_clips.spoken_key(scenes, state) else "old"
    photos = []
    for s in scenes:
        try:
            photos += [presenter_clips.portrait(s.presenter, bool(s.image))] if presenter_clips.needs_clip(s) else []
        except RenderError:  # said clearly when the video is made
            pass
    if her == "ready" and (changed(*photos) > (note.stat().st_mtime if note.exists() else changed(*final_clips))
                           or state["use"] != "clone" and own and changed(own) > changed(*final_clips)):
        her = "old"
    record = exports / "exported.json"
    if record.exists():
        info["exported"] = json.loads(record.read_text(encoding="utf-8"))
    drawn = changed(ROOT / "brand" / "brand.json", *(project / "assets" / s.image for s in scenes if s.image))
    sources = [p for p in (thumbnails.picture(project, v) for v in versions) if p]
    if state_now == "unreadable":
        pictured = "old"
    elif last:
        pictured = "todo" if not shots else "ready" if last["state"] == state_now and {p.name for p in shots} == set(last["files"]) else "old"
    else:
        pictured = compare(shots, min((p.stat().st_mtime for p in shots), default=0), changed(project / "thumbnail.txt", project / "script.md", ROOT / "brand" / "brand.json", *sources), changed(*photos))
    filmed = compare(len(info["videos"]) == 2, min((v.stat().st_mtime for v in videos if v.exists()), default=0), words, drawn,
                     changed(*final_clips), changed(project / "sound.json", project / "look.json", *([backgrounds.own_picture(project)] if info["background"] == backgrounds.OWN else [])))
    seen = exports / "pictures.json"
    if filmed == "ready" and seen.exists() and json.loads(seen.read_text(encoding="utf-8")) != render.used(project, scenes):
        filmed = "old"
    info["status"] = dict(
        script="ready", voice="ready" if voiced else "todo",
        presenter=her,
        video=filmed, thumbnails=pictured,
        description=compare(info["description"], changed(project / "description.txt"), changed(project / "script.md")),
        export=compare(info["exported"], changed(record), changed(*videos, *shots, project / "description.txt")))
    return info


@functools.lru_cache(8)
def sample(mood):
    """Fifteen seconds of one mood, to listen to before choosing."""
    part = ROOT / "reports" / f"music_{mood}.wav"
    part.parent.mkdir(exist_ok=True)
    track = music.compose(mood, 15)
    music.write(part, track * (0.35 / float(abs(track).max())))
    return part.read_bytes()


def listing():
    out = []
    for path in sorted(PROJECTS.glob("*/script.md")):
        if NAME.fullmatch(path.parent.name):
            first = re.search(r"^# (.+)$", path.read_text(encoding="utf-8-sig"), re.MULTILINE)
            out.append(dict(name=path.parent.name, title=first.group(1).strip() if first else path.parent.name))
    return out


def behind(project, name):
    """A small picture of one background, to choose from."""
    if name not in [*backgrounds.NAMES, backgrounds.OWN]:
        raise RenderError("That background was not found.")
    folder, navy = ROOT / "reports", json.loads((ROOT / "brand" / "brand.json").read_text(encoding="utf-8"))["colours"]["background"]
    folder.mkdir(exist_ok=True)
    plain = folder / "back_plain.png"
    if name == "plain" and not plain.exists():
        render.ffmpeg("-f", "lavfi", "-i", f"color=0x{navy[1:]}:s=960x540:r=1", "-frames:v", "1", "-update", "1", plain)
    return backgrounds.picture(name, (960, 540), navy, folder, backgrounds.own_picture(project)) or plain


def shelf():
    """Every video for the library, with its first wide thumbnail."""
    out = []
    for item in listing():
        project = PROJECTS / item["name"]
        found = library.entry(project)
        picture = next(iter(sorted((project / "exports").glob("*_thumbnail_1_16x9.jpg"))), None)
        out.append({**found, "picture": link(project, picture) if picture else "", "made": changed(*(project / "exports").glob("*.mp4"))})
    return out


def create(name, text):
    if not NAME.fullmatch(name):
        raise RenderError("Use only letters, numbers, - and _ in the name, such as video-04.")
    folder = PROJECTS / name
    if folder.exists():
        raise RenderError(f"{name} already exists. Choose another name.")
    if not re.search(r"^## ", text, re.MULTILINE):
        looks = faces()
        text = script.draft(text, looks[0] if looks else "")
    script.parse(text)
    (folder / "assets").mkdir(parents=True)
    (folder / "script.md").write_text(text, encoding="utf-8")
    music.save(folder, music.NEW)


def show(project, number, value, keep=False):
    """Choose what one scene shows: presenter:NAME, drawing:NAME.svg or nothing. With keep, the other one stays beside it."""
    kind, _, name = value.partition(":")
    image = presenter = ""
    if kind == "presenter":
        presenter_clips.portrait(name if name in faces() else "")
        presenter = name
    elif kind == "drawing":
        image = bring(project, name)
    elif kind == "built":
        image = built(project, name)
    elif kind in ("option", "still"):  # a new drawing, moving or as a still picture
        scenes = script.parse((project / "script.md").read_text(encoding="utf-8-sig"))[1]
        if name not in [o["name"] for o in options(project, scenes[number])]:
            raise RenderError("That drawing was not found.")
        waiting = project / "assets" / "options"
        (project / "assets" / "svg").mkdir(exist_ok=True)
        shutil.copyfile(waiting / f"{name}.svg", project / "assets" / "svg" / f"{name}.svg")
        image = f"svg/{name}.svg"
        if kind == "still":
            shutil.copyfile(waiting / f"{name}.png", project / "assets" / f"{name}.png")
            image = f"{name}.png"
    settings = dict(image=image, presenter=presenter)
    if keep:
        settings.pop("image" if kind in ("presenter", "nobody") else "presenter")
        if kind == "still":
            raise RenderError("The presenter can only share the screen with a moving drawing.")
        if presenter:
            presenter_clips.portrait(presenter, together=True)
    path = project / "script.md"
    path.write_text(script.change(path.read_text(encoding="utf-8-sig"), number, settings), encoding="utf-8")


def swap(project, name):
    """Put another presenter in every scene that already shows one."""
    if name not in faces():
        raise RenderError("That presenter was not found.")
    path = project / "script.md"
    text = path.read_text(encoding="utf-8-sig")
    for number, scene in enumerate(script.parse(text)[1]):
        if scene.presenter:
            presenter_clips.portrait(name, together=bool(scene.image))
            text = script.change(text, number, dict(presenter=name))
    path.write_text(text, encoding="utf-8")
    words = project / "thumbnail.txt"
    if words.exists():
        words.write_text(re.sub(r"(?m)^(\s*presenter:\s*)\S+", lambda m: m[1] + name, words.read_text(encoding="utf-8-sig")), encoding="utf-8")


class Jobs:
    """Runs one list of commands at a time and keeps what they print."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state = dict(running=False, project="", step="", log=[], result="", began=0.0, took=0)
        self.process, self.stopping = None, False

    def start(self, project, step, commands):
        with self.lock:
            if self.state["running"]:
                raise RenderError("Something is already being made. Wait for it to finish, or stop it.")
            self.stopping = False
            self.state = dict(running=True, project=project, step=step, log=[], result="", began=time.time(), took=0)
        threading.Thread(target=self.work, args=(commands,), daemon=True).start()

    def say(self, text):
        self.state["log"] = (self.state["log"] + [text])[-400:]

    def work(self, commands):
        result = "done"
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", STUDIO_WINDOW="1")
        try:
            for title, command in commands:
                if self.stopping:
                    break
                self.say(f"> {title}")
                if callable(command):
                    self.say(str(command()))
                    continue
                with self.lock:  # so Stop can never fall between the check and the start
                    if self.stopping:
                        break
                    self.process = subprocess.Popen([str(c) for c in command], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                                    errors="replace")
                for row in self.process.stdout:
                    if row.strip() and not any(x in row for x in NOISE):
                        self.say(row.rstrip())
                if self.process.wait():
                    result = "stopped"
                    break
        except Exception as error:  # shown in the window instead of being lost
            self.say(f"Stopped: {error}")
            result = "stopped"
        self.process = None
        if self.stopping:
            self.say("You stopped it. Finished parts are kept.")
            result = "stopped"
        self.state.update(result=result, took=round(time.time() - self.state["began"]), running=False)

    def stop(self):
        with self.lock:
            self.stopping, process = True, self.process
        if process and process.poll() is None:
            if os.name == "nt":  # also stops the tools that this step started
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
            else:
                process.terminate()


def commands(project, step, body):
    python, info = sys.executable, details(project.name)
    if info["error"]:
        raise RenderError(info["error"])
    voice, number = body.get("voice", ""), body.get("line")
    current = info["voice"]
    if voice and voice != "recording" and voice not in current["names"]:
        raise RenderError("That voice was not found.")

    listen = ("Listening for the exact time of each word", [python, "tools/word_times.py", project])

    def voice_step():
        chosen = voice or (current["name"] if current["use"] == "clone" else "recording")
        if chosen == "recording":
            if not current["recording"]:
                raise RenderError("Choose a voice in step 2 and create it first, or save your own recording as assets/voice.m4a.")
            return [("Using your own recording", [python, "voice.py", "use", project, "recording"])]
        return [("Creating the voice, line by line", [python, "voice.py", "make", project, "--voice", chosen]), listen]

    def text_step():
        title, scenes = render.load(project)
        return f"Saved {describe.save(project, title, scenes).name}"

    face = [("Making the presenter's clips", [python, "tools/her_video.py", project, "face"])]
    video = [("Making the tall and wide videos", [python, "make.py", "render", project])]
    pictures = [("Making the thumbnails", [python, "tools/thumbnails.py", project])]
    smart = writer.state() == "ready"
    write = [python, "tools/write.py"]
    words = [("Writing titles, description and hashtags", [*write, "description", project] if smart else text_step)]
    if step == "setup":
        return [("Setting up the writing helper", [*write, "setup"])]
    if step in ("scenes", "thumbwords"):
        kind, title = ("scenes", "Writing headlines and finding drawings") if step == "scenes" else ("thumbnails", "Writing thumbnail ideas")
        return [(title, [*write, kind, project])] + (pictures if step == "thumbwords" else [])
    if step == "draw":
        idea = " ".join(str(body.get("idea", "")).split())
        if not isinstance(body.get("scene"), int) or not 0 <= body["scene"] < len(info["scenes"]) or not 3 <= len(idea) <= 300:
            raise RenderError("Describe the drawing in a few words first.")
        return [("Drawing it three ways", [python, "tools/doodle.py", project, body["scene"], idea])]
    if step == "diagram":
        wish = " ".join(str(body.get("idea", "")).split())
        if not isinstance(body.get("scene"), int) or not 0 <= body["scene"] < len(info["scenes"]) or len(wish) > 300:
            raise RenderError("Describe the diagram in a few words, up to 300 letters.")
        if not smart:
            raise RenderError("Set up the writing helper first. You can still write the lines yourself.")
        return [("Thinking of a diagram", [*write, "diagram", project, body["scene"], wish])]
    if step == "export":
        number = body.get("thumbnail", 1)
        if info["thumbnails"] and not any(f"_thumbnail_{number}_" in x["name"] for x in info["thumbnails"]):
            raise RenderError("That thumbnail is from an older version. Open step 7 again and choose one of the current ones.")
        ending = "_cloned" if current["use"] == "clone" else ""

        def collect():
            title, scenes = render.load(project)
            left = rights.open_items(rights.write(project, title, scenes))
            if left:
                print("  Not cleared for commercial use yet: " + ", ".join(f["name"] for f in left))
            return f"Saved in {exporter.export(project, ending, int(number))}"
        return [("Collecting the finished files", collect)]
    if step in ("redo", "back", "next"):
        if not isinstance(number, int) or not 1 <= number <= len(info["lines"]):
            raise RenderError("Choose a line first.")
        title = {"redo": "Making another version of", "back": "Going back on", "next": "Going forward on"}[step]
        return [(f"{title} line {number}", [python, "voice.py", step, project, number]), listen]
    if step == "everything":
        shows = any(s["presenter"] and not cartoon.is_cartoon(s["presenter"]) for s in info["scenes"])
        first = [("Writing headlines and finding drawings", [*write, "scenes", project])] \
            if smart and any(not s["headline"] for s in info["scenes"]) else []
        catchy = [("Writing thumbnail ideas", [*write, "thumbnails", project])] if smart and not info["thumbnail"] else []
        if not first and any(not s["image"] and not s["presenter"] for s in info["scenes"]):
            first = [("Choosing drawings", [*write, "scenes", project] if smart else lambda: writer.fill_scenes(project, None, lambda s: built(project, s)) or "Done")]
        return first + voice_step() + (face if shows else []) + video + catchy + pictures + words
    steps = dict(voice=voice_step, presenter=lambda: face, video=lambda: video, thumbnails=lambda: pictures, description=lambda: words)
    if step not in steps:
        raise RenderError("That step does not exist.")
    return steps[step]()


def make_handler(jobs, token):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def reply(self, code, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def local(self):
            """Refuse other websites that try to reach this window through the browser."""
            port = self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self.local():
                return self.reply(403, dict(error="Not allowed."))
            path = unquote(urlsplit(self.path).path)
            try:
                if path == "/":
                    page = PAGE.read_text(encoding="utf-8").replace("__TOKEN__", token)
                    return self.reply(200, page.encode(), "text/html; charset=utf-8")
                if path == "/api/projects":
                    return self.reply(200, listing())
                if path == "/api/library":
                    return self.reply(200, shelf())
                if path == "/api/job":
                    now = dict(jobs.state)
                    if now["running"]:
                        now["took"] = round(time.time() - now["began"])
                    return self.reply(200, now)
                if path == "/api/enginesize":
                    return self.reply(200, dict(size=writer.size()))
                if path.startswith("/api/project/"):
                    return self.reply(200, details(path.rsplit("/", 1)[1]))
                if path.startswith("/diagram/"):
                    _, _, kind, text = path.split("/", 3)
                    return self.reply(200, diagrams.build(kind, text.splitlines()).encode(), "image/svg+xml")
                if path.startswith("/background/"):
                    _, _, name, wanted = path.split("/", 3)
                    return self.send_file(behind(project_folder(name), wanted))
                if path.startswith("/drawing/"):
                    return self.reply(200, icons.build(path[9:]).encode(), "image/svg+xml")
                if path.startswith("/music/") and path[7:] in music.MOODS:
                    return self.reply(200, sample(path[7:]), "audio/wav")
                if path.startswith("/face/"):
                    return self.send_file(presenter_clips.portrait(path[6:] if path[6:] in faces() else ""))
                if path.startswith("/files/"):
                    _, _, name, inside = path.split("/", 3)
                    project = project_folder(name).resolve()
                    wanted = (project / inside).resolve()
                    allowed = any(wanted.is_relative_to(project / f) for f in FOLDERS)
                    if allowed and wanted.suffix.lower() in SHOWN and wanted.is_file():
                        return self.send_file(wanted)
                self.reply(404, dict(error="Not found."))
            except (*Problem, ValueError, urllib.error.URLError) as error:
                self.reply(404, dict(error=str(error)))
            except (ConnectionError, TimeoutError):
                pass

        def send_file(self, path):
            size, start, code = path.stat().st_size, 0, 200
            end = size - 1
            asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if asked and any(asked.groups()):  # lets the player jump to any moment
                first, last = asked.groups()
                start = int(first) if first else max(0, size - int(last))
                end = min(int(last), size - 1) if first and last else size - 1
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                code = 206
            self.send_response(code)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("X-Content-Type-Options", "nosniff")
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with path.open("rb") as file:
                file.seek(start)
                left = end - start + 1
                while left > 0:
                    part = file.read(min(left, 1 << 18))
                    if not part:
                        break
                    self.wfile.write(part)
                    left -= len(part)

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if not self.local() or not secrets.compare_digest(self.headers.get("X-Studio", ""), token) or size > BIGGEST:
                self.close_connection = True
                return self.reply(403, dict(error="Not allowed. Refresh this page and try again."))
            try:
                body = json.loads(self.rfile.read(size) or b"{}")
                action = self.path.rsplit("/", 1)[1]
                if action == "stop":
                    jobs.stop()
                    return self.reply(200, {})
                if action == "create":
                    create(str(body.get("name", "")).strip(), str(body.get("text", "")))
                    return self.reply(200, {})
                project = project_folder(str(body.get("project", "")))
                if action != "run" and jobs.state["running"] and jobs.state["project"] == project.name:
                    raise RenderError("Wait until this video's step has finished before changing it.")
                if action == "save":
                    kind, text = body.get("kind"), str(body.get("text", "")).replace("\r\n", "\n")
                    names = dict(script="script.md", thumbnail="thumbnail.txt", description="description.txt")
                    if kind not in names:
                        raise RenderError("That cannot be saved here.")
                    if kind == "script":
                        script.parse(text)
                    (project / names[kind]).write_text(text, encoding="utf-8")
                elif action == "look":
                    backgrounds.save(project, str(body.get("background", "")))
                elif action == "diagram":
                    add_diagram(project, int(body["scene"]), str(body.get("kind", "")), str(body.get("text", "")))
                elif action == "after":
                    library.save(project, body)
                elif action == "rights":
                    allowed = {f["key"] for f in details(project.name).get("rights", [])}
                    if body.get("key") not in allowed:
                        raise RenderError("That item is not in this video.")
                    rights.decide(body["key"], str(body.get("state", "")), body.get("note", ""))
                elif action == "sound":
                    music.save(project, body)
                elif action == "show":
                    show(project, int(body["scene"]), str(body["value"]), bool(body.get("keep")))
                elif action == "swap":
                    swap(project, str(body["presenter"]))
                elif action == "run":
                    jobs.start(project.name, str(body.get("step")), commands(project, body.get("step"), body))
                elif action == "folder":
                    (project / "exports").mkdir(exist_ok=True)
                    done = project / "exports" / "exported.json"
                    where = json.loads(done.read_text(encoding="utf-8"))["folder"] if body.get("which") == "export" and done.exists() \
                        else project / "exports"
                    if os.name == "nt":
                        os.startfile(where)
                else:
                    return self.reply(404, dict(error="Not found."))
                self.reply(200, {})
            except (*Problem, ValueError, KeyError, TypeError) as error:
                self.reply(400, dict(error=str(error)))
    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def handle_error(self, request, address):
        """Browsers often drop a video halfway. That is normal, so only real errors are shown."""
        if not isinstance(sys.exception() if hasattr(sys, "exception") else sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, address)


def serve(port=8765):
    """Start on the first free port and return (server, address)."""
    jobs, token = Jobs(), secrets.token_urlsafe(24)
    for number in [*range(port, port + 20), 0]:
        try:
            server = Server(("127.0.0.1", number), make_handler(jobs, token))
            break
        except OSError:
            continue
    server.jobs, server.token = jobs, token
    return server, f"http://127.0.0.1:{server.server_address[1]}/"
