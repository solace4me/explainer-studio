"""Where everything in a video came from, and whether it may be used commercially.

The licences of the tools were read on the date below. This is a record, not
legal advice. Things that are not clear stay "check" until the person decides,
and that decision is saved with its date in brand/rights.json.
"""
import json
from datetime import date
from pathlib import Path

from . import backgrounds, cartoon, music, pictures, presenter_clips, thumbnails, voices
from .media import RenderError

ROOT = Path(__file__).resolve().parent.parent
DECISIONS = ROOT / "brand" / "rights.json"
READ = "2026-12-30"  # when these licences were read
STATES = {"cleared": "Cleared", "check": "Check first", "no": "Not cleared"}
TOOLS = {
    "font": ("Font", "Arial, supplied with Windows", "Microsoft's font rules", "https://learn.microsoft.com/typography/fonts/font-faq",
             "cleared", "Microsoft does not restrict selling graphics made with its Windows fonts, unless the program used is licensed "
             "for home, student or non commercial use only. FFmpeg, which writes the captions, has no such limit. The font file itself must not be shared."),
    "voice_model": ("Voice model", "Qwen3-TTS 0.6B Base", "Apache 2.0", "https://github.com/QwenLM/Qwen3-TTS", "cleared",
                    "Apache 2.0 allows commercial use."),
    "head": ("Head movement and blinks", "Ampixa talkinghead", "Apache 2.0, with MIT parts", "https://github.com/Ampixa/talkinghead", "cleared",
             "Both licences allow commercial use. Its makers ask that it is never used to impersonate real people."),
    "lips": ("Lips", "MuseTalk 1.5", "MIT", "https://github.com/TMElyralab/MuseTalk", "check",
             "Its makers say it may be used for any purpose, even commercially. But the notice that comes with it says to contact the owner of the "
             "HDTF training videos about commercial use. HDTF's own page gives the licence CC BY 4.0, which allows commercial use with credit. "
             "Its second, private set of training videos is not described."),
    "listener": ("Word timing", "Whisper tiny", "MIT and Apache 2.0", "https://github.com/openai/whisper", "cleared", "Both licences allow commercial use."),
    "pictures": ("Picture model", "FLUX.2 klein 4B", "Apache 2.0", "https://huggingface.co/black-forest-labs/FLUX.2-klein-4B", "cleared",
                 "Its makers allow commercial use of the model and of what it draws. Only the 4B model has this licence, not the 9B one."),
    "writer": ("Writing helper", "Qwen3 4B", "Apache 2.0", "https://huggingface.co/Qwen/Qwen3-4B", "cleared", "Apache 2.0 allows commercial use."),
}


def decisions():
    try:
        return json.loads(DECISIONS.read_text(encoding="utf-8")) if DECISIONS.exists() else {}
    except ValueError:
        return {}


def decide(key, state, note):
    """Save the person's own decision. An empty state removes it."""
    known, note = decisions(), " ".join(str(note).split())[:400]
    if state and state not in STATES:
        raise RenderError("That is not a possible answer.")
    if state == "cleared" and len(note) < 5:
        raise RenderError("Write a few words about why it is cleared, such as who gave permission or where you read it.")
    known.pop(key, None)
    if state:
        known[key] = dict(state=state, note=note, date=str(date.today()))
    DECISIONS.write_text(json.dumps(known, indent=1), encoding="utf-8")


def unknown(kind, project, path):
    """The key of something brought in. A decision about it holds only for exactly this file."""
    return f"{kind}:{project.name}/{path.name}:{pictures.mark(path)[:10] if path.is_file() else 'missing'}"


def used(project, title, scenes):
    """Every picture and presenter in the video and in its thumbnails, and a problem when the thumbnail list cannot be read."""
    images = [(project / "assets" / s.image, False) for s in scenes if s.image]
    faces = [(s.presenter, bool(s.image)) for s in scenes if s.presenter]
    problem = ""
    try:
        versions = thumbnails.read(project, scenes, title) if scenes else []
    except RenderError as error:
        versions, problem = [], str(error)
    images += [(thumbnails.picture(project, v), True) for v in versions if v["image"]]
    faces += [(v["presenter"], False) for v in versions if v["presenter"]]
    shown = {path for path, only in images if not only}
    return [(path, path not in shown) for path in dict.fromkeys(path for path, _ in images)], list(dict.fromkeys(faces)), problem


def items(project, scenes, title=""):
    """Everything in this video, as a list of records."""
    found = []

    def tool(key):
        kind, name, licence, link, state, note = TOOLS[key]
        found.append(dict(key=key, kind=kind, name=name, licence=licence, link=link, state=state, note=note, date=READ))

    def own(key, kind, name, licence, state, note, when=""):
        found.append(dict(key=key, kind=kind, name=name, licence=licence, link="", state=state, note=note, date=when))

    state = voices.load_state(project)
    if state["use"] == "clone":
        record = voices.PROFILES / state["voice"] / "profile.json"
        saved = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
        consent = saved.get("consent", "")
        said = "It was designed by the voice model and copies nobody." if consent.startswith("Designed") else \
            f"The speaker's permission was {consent[0].lower()}{consent[1:]}." if consent else "No permission is saved for this voice."
        own(f"voice:{state['voice']}", "Voice", state["voice"], "Yours" if consent.startswith("Designed") else "Permission of the speaker",
            "cleared" if consent else "check", said, saved.get("created", ""))
        tool("voice_model")
        if (project / "voice" / "times.json").exists():
            tool("listener")
    else:
        own("voice:recording", "Voice", "Your own recording", "Yours", "cleared", "")
    images, faces, problem = used(project, title, scenes)
    for face in dict.fromkeys(name for name, _ in faces):
        if cartoon.is_cartoon(face):
            own(f"face:{face}", "Presenter", face, "Yours", "cleared", "A cartoon drawn by the studio's own code. No AI face model or photo is used.")
            continue
        photos = []
        for together in sorted({beside for name, beside in faces if name == face}):
            try:
                photos.append(presenter_clips.portrait(face, together))
            except RenderError:  # said clearly when the video is made
                photos.append(presenter_clips.FACES / f"{face}.png")
        strange = next((p for p in photos if pictures.origin(p) != "face"), None)
        if strange:
            own(unknown("face", project, strange), "Presenter", face, "Unknown", "check", "The studio has no record of making this photo. If it is a real person, you need their written permission.")
        else:
            own(f"face:{face}", "Presenter", face, "Made with FLUX.2 klein 4B", "cleared", "An AI made person who does not exist.")
    if any(presenter_clips.needs_clip(s) for s in scenes):
        tool("head")
        tool("lips")
    if backgrounds.chosen(project) == backgrounds.OWN:
        picture = backgrounds.own_picture(project)
        name = picture.name
        own(unknown("background", project, picture), "Background picture", name, "Unknown", "check",
            "You added this picture yourself. Say where it came from and whether you may use it.")
    traced = False
    for path, only in images:
        where = "It is used only in a thumbnail." if only else ""
        made = pictures.origin(path)
        if made and made != "face":
            kind, licence = pictures.KINDS[made]
            traced = traced or made == "traced"
            own(f"image:{path.name}", kind, path.name, licence, "cleared", where)
        else:
            why = "The studio has no record of making this picture. Say where it came from and whether you may use it." if path.is_file() else "This file is missing."
            own(unknown("image", project, path), "Picture you added yourself", path.name, "Unknown", "check", f"{why} {where}".strip())
    if problem:
        own(f"thumbnails:{project.name}", "Thumbnails", "thumbnail.txt", "Unknown", "check", f"The list of thumbnails cannot be read, so their pictures were not checked. {problem}")
    if traced or any(f["kind"] == "Presenter" and "FLUX" in f["licence"] for f in found):
        tool("pictures")
    sound = music.settings(project)
    if sound["music"] != "none" or sound["effects"]:
        own("music", "Music and sound effects", "Composed by the studio", "Yours", "cleared", "Every note is calculated on this laptop. No recording or sample is used.")
    tool("font")
    if (project / "ideas.json").exists():
        tool("writer")
    known = decisions()
    for item in found:
        mine = known.get(item["key"])
        item["decided"] = bool(mine)
        if mine:
            item.update(state=mine["state"], date=mine["date"], reason=mine["note"])
    return found


def open_items(found):
    return [f for f in found if f["state"] != "cleared"]


def write(project, title, scenes):
    """Save the record as a text file that can be kept beside the exported video."""
    found = items(project, scenes, title)
    left = open_items(found)
    rows = [f"Rights record: {title}", f"Written on {date.today()} by Explainer Studio.", "",
            "READY: every item is cleared for commercial use." if not left else
            f"TEST COPY: {len(left)} {'item is' if len(left) == 1 else 'items are'} not cleared for commercial use yet: " + ", ".join(f["name"] for f in left) + ".",
            "", "This is a record of what was used and what its licence says. It is not legal advice.", ""]
    for f in found:
        rows += [f"{f['kind']}: {f['name']}", f"  Status: {STATES[f['state']]}" + (" (your own decision)" if f["decided"] else ""),
                 f"  Licence: {f['licence']}"]
        rows += [f"  Your reason: {f['reason']}"] if f.get("reason") else []
        rows += [f"  Note: {f['note']}"] if f["note"] else []
        rows += [f"  Source: {f['link']}"] if f["link"] else []
        rows += [f"  Date: {f['date']}"] if f["date"] else []
        rows.append("")
    (project / "rights.txt").write_text("\n".join(rows), encoding="utf-8")
    return found
