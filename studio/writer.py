"""A writing helper that runs on this computer and only works from the script.

It uses the Qwen3 4B model that the picture tool already keeps in models/person,
through the small llama.cpp engine. The engine is started for one request and
then closed, so the graphics card is free for the other steps.
"""
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import describe, diagrams, icons, script
from .media import RenderError

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "models" / "person" / "Qwen3-4B-Q4_K_S.gguf"
ENGINE = ROOT / "models" / "writer"
URL = "https://github.com/ggml-org/llama.cpp/releases/download/b7285/llama-b7285-bin-win-vulkan-x64.zip"
SHA = "13d647012dfd10cc17359301bdb900af3076fa70f3236df0757a2985c11b4928"
RULES = ("You write for short videos that teach everyday people about technology and online safety. Use plain, warm English "
         "that a beginner understands. Use only facts that are in the script. Never add numbers, names, statistics, promises "
         "or advice that the script does not give. Keep each piece of advice exactly as the script says it, including what to do before what. Do not use dashes, emojis or quotation marks.")


def server():
    return next(ENGINE.rglob("llama-server.exe"), None) or next(ENGINE.rglob("llama-server"), None)


def state():
    return "ready" if server() and MODEL.exists() else "download" if MODEL.exists() else "no model"


def size():
    """Ask the website how large the engine is, without downloading it."""
    with urllib.request.urlopen(urllib.request.Request(URL, method="HEAD"), timeout=20) as reply:
        return round(int(reply.headers.get("Content-Length") or 0) / 1e6)


def setup():
    if server():
        return
    ENGINE.mkdir(parents=True, exist_ok=True)
    archive = ENGINE / "engine.zip"
    print("Downloading the writing engine (llama.cpp, MIT licence)...", flush=True)
    with urllib.request.urlopen(URL, timeout=60) as source, archive.open("wb") as target:
        shutil.copyfileobj(source, target, 1 << 20)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        archive.unlink()
        raise RenderError("The download did not match the expected file, so it was deleted. Nothing was installed.")
    with zipfile.ZipFile(archive) as z:
        z.extractall(ENGINE / "tool")
    archive.unlink()
    print("The writing helper is ready.", flush=True)


class Writer:
    """with Writer() as w: w.ask(...)"""

    def __enter__(self):
        if state() != "ready":
            raise RenderError("The writing helper is not set up yet. Use the button in the studio window.")
        print("Starting the writing helper...", flush=True)
        for layers in ("99", "0"):  # graphics card first, processor if that fails
            if self.start(layers):
                return self
        raise RenderError("The writing helper did not start. Details are in reports\\writer_log.txt.")

    def start(self, layers):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.address = f"http://127.0.0.1:{port}"
        command = [server(), "-m", MODEL, "-c", "4096", "-ngl", layers, "--host", "127.0.0.1", "--port", port, "--jinja"]
        if layers != "0":
            listed = subprocess.run([str(server()), "--list-devices"], capture_output=True, text=True, errors="replace").stdout
            card = re.search(r"^\s*(\w+): .*NVIDIA", listed, re.MULTILINE)
            if card:  # laptops also list the slower built in graphics
                command += ["-dev", card.group(1)]
        (ROOT / "reports").mkdir(exist_ok=True)
        self.log = (ROOT / "reports" / "writer_log.txt").open("w", encoding="utf-8")
        self.process = subprocess.Popen([str(c) for c in command], cwd=server().parent, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(240):
            if self.process.poll() is not None:
                break
            try:
                with urllib.request.urlopen(self.address + "/health", timeout=2) as reply:
                    if reply.status == 200:
                        return True
            except (urllib.error.URLError, OSError):
                pass
            time.sleep(0.5)
        self.__exit__()
        return False

    def __exit__(self, *_):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.log.close()

    def ask(self, request, schema, attempt=0):
        """One answer that fits the schema, or None if it was not complete."""
        body = dict(messages=[dict(role="system", content=RULES), dict(role="user", content=request)],
                    temperature=0.6 + 0.12 * attempt, top_p=0.9, seed=11 + attempt, max_tokens=900,
                    chat_template_kwargs=dict(enable_thinking=False),
                    response_format=dict(type="json_schema", json_schema=dict(name="answer", strict=True, schema=schema)))
        call = urllib.request.Request(self.address + "/v1/chat/completions", json.dumps(body).encode(),
                                      {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(call, timeout=300) as reply:
                text = json.load(reply)["choices"][0]["message"]["content"]
            with (ROOT / "reports" / "writer_answers.txt").open("a", encoding="utf-8") as log:  # to see why something was refused
                log.write(text + "\n\n")
            return json.loads(re.sub(r"(?s)^.*</think>", "", text))
        except (ValueError, KeyError, TypeError, IndexError):
            return None
        except (urllib.error.URLError, OSError) as error:
            raise RenderError(f"The writing helper stopped answering: {error}")


def collect(writer, request, schema, take, enough, tries=4):
    """Ask several times and keep every good part, so one weak line never spoils the rest."""
    kept = []
    for attempt in range(tries):
        for item in take(writer.ask(request, schema, attempt) or {}):
            if item.lower().strip(".?!") not in [k.lower().strip(".?!") for k in kept]:
                kept.append(item)
        if len(kept) >= enough:
            break
    return kept[:enough]


# Checks

def tidy(text):
    text = re.sub(r"\s*[\u2013\u2014]\s*", ", ", str(text)).replace("\u2019", "'").replace("\u201c", "").replace("\u201d", "")
    return " ".join(text.replace('"', "").split())


def invented(text, source):
    """Numbers in the answer that the script never mentions."""
    return [n for n in re.findall(r"\d[\d.,]*", text) if n.strip(".,") not in source]


def told(title, scenes):
    return f"Title: {title}\n" + "\n".join(f"Scene {n} ({s.role}): {' '.join(s.lines)}" for n, s in enumerate(scenes, 1))


DANGLING = set("a an the on of to and or with your for in is are at by from but if as its their our my".split())


def good(text, low, high, source):
    """A complete short phrase of the right length that adds no new numbers."""
    parts = tidy(text).split()
    if not low <= len(parts) <= high or invented(text, source):
        return False
    return parts[-1][-1] in ".?!" or parts[-1].strip(",").lower() not in DANGLING  # a finished sentence may end with any word


def listed(item, count, most=None):
    return dict(type="array", items=item, minItems=count, maxItems=most or count)


def block(**fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


TEXT = dict(type="string")


# Jobs

def best_drawings(text, wanted, role=""):
    """The helper's drawings and the ones found by plain word matching, best first."""
    known = icons.mentioned(text)
    choices = []
    for spec in wanted + icons.suggest(text, role):
        try:
            spec = icons.suit(spec, text, role)
        except icons.IconError:
            continue
        names, _ = icons.read(spec)
        if spec not in choices and len(set(names)) == len(names):
            choices.append(spec)
    # An object that the scene really mentions counts most, and one it never mentions counts against.
    return sorted(choices, key=lambda c: -sum(1 if n in known else -1.1 for n in icons.read(c)[0]))[:4]


def scene_ideas(writer, title, scenes):
    """A headline and drawings for each scene, asked one scene at a time."""
    source, out, used = told(title, scenes), [], [s.headline.lower() for s in scenes if s.headline]
    names = list(icons.ICONS)
    drawing = block(first=dict(type="string", enum=names), second=dict(type="string", enum=["none", *names]),
                    mark=dict(type="string", enum=["none", *icons.MARKS]))
    schema = block(headlines=listed(TEXT, 5), drawings=listed(drawing, 3))
    for n, scene in enumerate(scenes, 1):
        spoken, idea, wanted = " ".join(scene.lines), dict(headline="", drawings=[]), []
        for attempt in range(3):
            answer = writer.ask(
                f"The whole script, for context:\n{source}\n\nNow work only on scene {n}. Its words are: {spoken}\n\n"
                "headlines: 5 different short titles for this scene, each 3 to 5 words long. Each is a complete thought about the main "
                "point of this scene. Do not copy its first words. Good headlines from other videos: Your password is out. / One link, "
                "big trouble. / Hang up and call back.\n"
                "Never let a headline sound like advice to do the dangerous thing.\n"
                "drawings: 3 different ways to show this scene with ready made icons. first is the object the scene starts with. second "
                "is what it leads to, or none. mark is warning when the scene describes a danger, check when it gives advice, cross "
                f"for something to stop, or none. Choose only objects that this scene talks about. Icons: {', '.join(names)}",
                schema, attempt) or {}
            for text in map(tidy, answer.get("headlines", [])):
                text = text.rstrip(".")
                if not idea["headline"] and good(text, 2, 6, source) and text.lower() not in used \
                        and not spoken.lower().startswith(text.lower()):
                    idea["headline"] = text
            for row in answer.get("drawings", []):
                pair = [row["first"]] + ([row["second"]] if row["second"] not in ("none", row["first"]) else [])
                wanted.append(icons.write(pair, row["mark"]))
            if idea["headline"] and wanted:
                break
        idea["drawings"] = best_drawings(spoken, wanted, scene.role)
        used.append(idea["headline"].lower())
        out.append(idea)
    return out


# Diagrams

NOT = r"\b(no|not|never|cannot|stop|avoid|without|off|\w+n't)\b"
ACTIONS = "(?:check|turn|call|open|ask|use|delete|update|install|change|tell|report|choose|look|stop|hang|go|search|remember)"
KIND_HELP = {"steps": "steps for things that happen one after another, such as how a scam works",
             "do": "do for a list of advice", "avoid": "avoid for a list of things people must not do",
             "compare": "compare for exactly two sides, with lines such as Before: weak password and After: strong password"}


def faithful(kind, line, scene, extra=""):
    """True when a label says what the scene says. Losing a "never" would turn a warning into advice."""
    words = {w[:4] for w in main_words(line)}
    known = {w[:4] for w in main_words(" ".join(scene.lines) + " " + scene.headline + " " + extra)}
    if not words or len(words & known) * 2 < len(words):
        return False
    # A "not" also covers the rest of its list, so a comma or "and" only ends a part when a new action follows.
    parts = [p for p in re.split(rf"[.;?!]|\b(?:but|so|then|instead)\b|(?:,| and) (?={ACTIONS}\b)", " ".join(scene.lines).lower().replace("\u2019", "'")) if p.strip()]
    from_scene = max(parts, key=lambda p: len(words & {w[:4] for w in main_words(p)}))
    if not words & {w[:4] for w in main_words(from_scene)}:
        return bool(extra)  # it comes from what the person asked for
    said_not, says_not = bool(re.search(NOT, from_scene)), bool(re.search(NOT, line.lower()))
    if kind == "avoid":
        return said_not or scene.role in ("hook", "story")
    return said_not == says_not


def checked(answer, scene, source, extra=""):
    """A complete diagram as {kind, text}, or None when any line is wrong."""
    kind, rows = (answer or {}).get("kind"), []
    if kind not in diagrams.KINDS:
        return None
    for row in answer.get("lines", []):
        words = tidy(row.get("words", "")).rstrip(".")
        words = words[:1].upper() + words[1:]
        label = words.split(":", 1)[-1] if kind == "compare" else words
        if not good(label, 1, 8, source + " " + extra) or not faithful(kind, label, scene, extra) or words.lower() in [r.split("] ")[-1].lower() for r in rows]:
            return None
        icon = row.get("icon", "none")
        needed = kind in ("steps", "compare") and icon in icons.ICONS and not icons.mentioned(label)
        rows.append(f"[{icon}] {words}" if needed else words)
    try:
        diagrams.build(kind, rows)
    except RenderError:
        return None
    return dict(kind=kind, text="\n".join(rows))


def diagram_idea(writer, title, scenes, n, wish="", before=()):
    """The helper's diagram for one scene, or None when the scene does not suit one."""
    scene, source = scenes[n], told(title, scenes)
    shown = block(words=TEXT, icon=dict(type="string", enum=["none", *icons.ICONS]))
    kinds = list(diagrams.KINDS) if wish or before else ["steps", "do", "avoid", "none"]
    schema = block(kind=dict(type="string", enum=kinds), lines=listed(shown, 2, 4))
    old = "\n".join(d["text"].replace("\n", " / ") for d in before)
    for attempt in range(4):
        answer = writer.ask(
            f"The whole script, for context:\n{source}\n\nMake a simple diagram for scene {n + 1} only. Its words are: {' '.join(scene.lines)}\n\n"
            + (f"The person asked for this: {wish}\n\n" if wish else "")
            + (f"These were already suggested, so make something different: {old}\n\n" if old else "")
            + f"kind: {'; '.join(KIND_HELP[k] for k in kinds if k != 'none')}"
            + ("" if wish or before else "; none when the scene has only one idea") + ".\n"
            "lines: 2 to 4 boxes in the right order. words is a very short label of 2 to 5 words, at most 32 letters. Say only what this scene says. "
            "Keep words like not, never and off, because without them the meaning turns around. icon is an object that fits the label, or none.",
            schema, attempt + len(before)) or {}
        if answer.get("kind") == "none":
            return None
        found = checked(answer, scene, source, wish)
        if found and found["text"].lower() not in [d["text"].lower() for d in before]:
            return found
    return None


def plain_diagram(scene):
    """A list made only by cutting the scene's own sentences, for when the helper has no good idea."""
    if scene.role != "solution":
        return None
    rows = []
    for sentence in re.split(r"(?<=[.?!])\s+", " ".join(scene.lines)):
        for part in re.split(rf",? and (?={ACTIONS}\b)", sentence.strip(" .?!")):
            part = re.sub(r"^(?:so|then|and|today|first|next|now|instead),? ", "", part.strip(), flags=re.IGNORECASE)
            rows.append(part[:1].upper() + part[1:])
    if len(rows) != len(set(rows)) or any(re.search(NOT, r.lower()) and not re.match(r"(?i)turn off|hang up|stop|do not|don't|never", r) for r in rows if len(r) > 40):
        return None
    try:
        diagrams.build("do", rows)
    except RenderError:
        return None
    return dict(kind="do", text="\n".join(rows))


def keep_diagram(project, scene, idea):
    """Remember a suggestion for these words, newest first, at most three."""
    saved = ideas(project)
    rows = saved.setdefault("diagrams", {}).setdefault(words_key(scene), [])
    rows[:] = [idea, *[r for r in rows if r["text"] != idea["text"]]][:3]
    (project / "ideas.json").write_text(json.dumps(saved, indent=1), encoding="utf-8")


def suggest_diagram(project, writer, number, wish=""):
    """One new suggestion for one scene, asked for by the person."""
    title, scenes = script.parse((project / "script.md").read_text(encoding="utf-8-sig"))
    if not 0 <= number < len(scenes):
        raise RenderError("That scene no longer exists.")
    scene = scenes[number]
    before = ideas(project).get("diagrams", {}).get(words_key(scene), [])
    idea = diagram_idea(writer, title, scenes, number, wish, before) or (None if before else plain_diagram(scene))
    if not idea:
        raise RenderError("The writing helper found no good diagram this time. Describe what you want in other words, or write the lines yourself.")
    keep_diagram(project, scene, idea)
    print("  " + idea["text"].replace("\n", " / "), flush=True)


BAD = r"\b(trap|fake|scam|danger|dangerous|risky|lie|lies|bad|unsafe|broken|virus|stolen)\b"
SMALL = set("your you this that these those with from what when does really still never not can may be is are the and for who".split())


def main_words(text):
    return [w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in SMALL]


def misleading(text, scenes):
    """True when a text warns against the very thing the video advises, such as "Your update is a trap"."""
    said = re.match(r"(.+?)\b(?:is|are|can be|may be)\b(.+)", text.lower())
    if not said or not re.search(BAD, said.group(2)):
        return False
    advice = [line for s in scenes if s.role in ("solution", "takeaway") for line in s.lines
              if not re.search(r"\b(don't|do not|never|stop|avoid|off|hang up)\b", line.lower())]
    known = {w[:5] for line in advice for w in main_words(line)}
    about = main_words(said.group(1))
    return bool(about) and all(w[:5] in known for w in about)


COPIED = ("empty account", "your password is out", "who is really calling", "one text. empty account")


def borrowed(text, source):
    """True for one of the example texts when it has nothing to do with this script."""
    known = {w[:4] for w in main_words(source)}
    return text.lower().strip(".?!") in COPIED and not all(w[:4] in known for w in main_words(text))


def thumbnail_ideas(writer, title, scenes):
    source, marks = told(title, scenes), {}

    def take(answer):
        for row in answer.get("thumbnails", []):
            text = tidy(row["text"])
            if good(text, 2, 5, source) and text.lower().strip(".?!") != title.lower().strip(".?!") \
                    and not misleading(text, scenes) and not borrowed(text, source):
                marks[text] = tidy(row["highlight"]).strip(".,?!").lower()
                yield text

    texts = collect(writer,
        f"{source}\n\nWrite 8 different texts for the thumbnail picture. Each has 3 to 5 words, is a complete thought on its own, and "
        "makes people curious about the danger or the result, while staying true to the script. Do not repeat the title. "
        "Never warn against the thing that the script tells people to do. Good texts from videos about other subjects, for the style "
        "only, never copy them: One text. Empty account. / Your password is out / Who is really calling?\n"
        "highlight: the single strongest word in that text.",
        block(thumbnails=listed(block(text=TEXT, highlight=TEXT), 8)), take, 3)
    if not texts:
        raise RenderError("The writing helper found no good thumbnail words this time. Try again, or write your own.")
    out = []
    for text in texts:
        cores = [w.strip(".,?!") for w in text.split()]
        chosen = next((c for c in cores if c.lower() == marks[text]), max(cores, key=len))
        parts = text.split()
        spot = cores.index(chosen)
        parts[spot] = parts[spot].replace(chosen, f"*{chosen}*")
        out.append(" ".join(parts))
    return out


ADVICE = "Repeat advice in the script's own words, and never change who does something or whose number, account or code it is."


def clean(text):
    """Remove sentences that talk about the script. Viewers never see it, so such a sentence is our own instruction repeated."""
    return tidy(" ".join(s for s in re.split(r"(?<=[.!?])\s+", str(text)) if not re.search(r"\bscript('s)?\b", s, re.IGNORECASE)))


def post(writer, title, scenes):
    source = told(title, scenes)
    titles = collect(writer,
        f"{source}\n\ntitles: write 8 different titles for this video, each 5 to 10 words long. Say clearly what the viewer will learn "
        "or avoid. No clickbait.", block(titles=listed(TEXT, 8)),
        lambda a: [tidy(t) for t in a.get("titles", []) if good(t, 3, 14, source)], 4)
    about = collect(writer,
        f"{source}\n\ndescription: write one paragraph of about 80 words in complete sentences for posting this video. Start with the "
        "problem the viewer has, say what the video explains, then say what to do, using the script's own advice. " + ADVICE,
        block(description=TEXT), lambda a: [clean(a["description"])] if good(clean(a.get("description", "")), 35, 170, source) else [], 1)
    if not about:
        raise RenderError("The writing helper could not write a full description this time. Try again.")
    caption = collect(writer,
        f"{source}\n\ncaption: write a caption of about 20 words for the short version of this video, ending with a question or one "
        f"thing to do. {ADVICE}\nhashtags: 5 topics from the script, each 1 to 3 words, without the # sign.",
        block(caption=TEXT, hashtags=listed(TEXT, 5)),
        lambda a: [clean(a["caption"]) + "|" + "|".join(a["hashtags"])] if good(clean(a.get("caption", "")), 6, 50, source) else [], 1)
    line, *topics = (caption or [" ".join(scenes[0].lines)])[0].split("|")
    tags = []
    for tag in [*(topics or [t[1:] for t in describe.hashtags(source)]), *describe.ALWAYS]:
        tag = "#" + "".join(w[:1].upper() + w[1:] for w in re.findall(r"[A-Za-z0-9]+", str(tag)))
        if 3 < len(tag) < 32 and tag.lower() not in [t.lower() for t in tags]:
            tags.append(tag)
    return dict(titles=titles, description=about[0], caption=line, tags=tags[:6])


# Results in a project

def keep_old(path, text):
    if path.exists() and path.read_text(encoding="utf-8-sig").strip() not in ("", text.strip()):
        path.replace(path.with_name(f"{path.stem}_previous{path.suffix}"))
    path.write_text(text, encoding="utf-8")


def words_key(scene):
    return hashlib.sha256(" ".join(scene.lines).encode()).hexdigest()[:12]


def ideas(project):
    path = project / "ideas.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def fill_scenes(project, writer, use):
    """Fill empty headlines, and give every scene without a picture a drawing. Your own choices stay."""
    path = project / "script.md"
    text = path.read_text(encoding="utf-8-sig")
    title, scenes = script.parse(text)
    saved = {k: v for k, v in ideas(project).items() if isinstance(v, list) or k == "diagrams"}
    found = scene_ideas(writer, title, scenes) if writer else \
        [dict(headline="", drawings=icons.suggest(" ".join(s.lines), s.role)) for s in scenes]
    charts = {}
    for n, scene in enumerate(scenes):
        if scene.role in ("story", "solution"):
            chart = (diagram_idea(writer, title, scenes, n) if writer else None) or plain_diagram(scene)
            if chart:
                charts[n] = chart
                rows = saved.setdefault("diagrams", {}).setdefault(words_key(scene), [])
                rows[:] = [chart, *[r for r in rows if r["text"] != chart["text"]]][:3]
    # A diagram is used by itself for the advice and for one explanation. Too many in one video would feel like a lesson.
    free = [n for n in charts if not scenes[n].presenter and not scenes[n].image]
    drawn = [n for n in free if scenes[n].role == "solution"][:1] + [n for n in free if scenes[n].role == "story" and charts[n]["kind"] == "steps"][:1]
    for n, (scene, idea) in enumerate(zip(scenes, found)):
        if not scene.headline and not idea["headline"] and writer:
            print(f"  Scene {n + 1}: no good headline this time. Try again, or write your own.", flush=True)
        elif not scene.headline and idea["headline"]:
            text = script.change(text, n, {"headline": idea["headline"]})
            print(f"  Scene {n + 1} headline: {idea['headline']}", flush=True)
        saved[words_key(scene)] = idea["drawings"]
        if n in drawn:
            text = script.change(text, n, {"image": diagrams.save(project, charts[n]["kind"], charts[n]["text"].splitlines())})
            print(f"  Scene {n + 1} diagram: {charts[n]['text']}".replace("\n", " / "), flush=True)
        elif not scene.presenter and not scene.image:
            text = script.change(text, n, {"image": use(idea["drawings"][0])})
            print(f"  Scene {n + 1} drawing: {idea['drawings'][0].replace('_', ' ').replace('>', ' to ').replace('!', ', ')}", flush=True)
    path.write_text(text, encoding="utf-8")
    (project / "ideas.json").write_text(json.dumps(saved, indent=1), encoding="utf-8")


def fill_thumbnails(project, writer):
    """Three texts for the pictures. If none are good enough, the old ones or the scene headlines are used."""
    title, scenes = script.parse((project / "script.md").read_text(encoding="utf-8-sig"))
    try:
        texts = thumbnail_ideas(writer, title, scenes)
    except RenderError as problem:
        return print(f"  {problem}\n  Using the words that are already there, so the work can go on.", flush=True)
    face = next((s.presenter for s in scenes if s.presenter), "")
    pictures = [s.image for s in scenes if s.image.endswith(".svg")]
    parts = []
    for n, text in enumerate(texts):
        print(f"  {text}", flush=True)
        picture = pictures[n % len(pictures)] if pictures else ""
        parts.append("\n".join([f"text: {text}"] + ([f"presenter: {face}"] if face else []) + ([f"image: {picture}"] if picture else [])))
    keep_old(project / "thumbnail.txt", "\n\n".join(parts) + "\n")


def fill_description(project, writer):
    """Titles, description and caption. If the helper fails, a plain description from the script is saved instead."""
    title, scenes = script.parse((project / "script.md").read_text(encoding="utf-8-sig"))
    try:
        new, note = post(writer, title, scenes), describe.disclosure(project, scenes)
    except RenderError as problem:
        if (project / "description.txt").exists():
            return print(f"  {problem}\n  Your current description was kept.", flush=True)
        describe.save(project, title, scenes)
        return print(f"  {problem}\n  A plain description made from your script was saved instead.", flush=True)
    for t in new["titles"]:
        print(f"  {t}", flush=True)
    keep_old(project / "description.txt", describe.layout(
        [title, *new["titles"]], [new["description"], note, " ".join(new["tags"])], [new["caption"], note, " ".join(new["tags"][:3])]))
