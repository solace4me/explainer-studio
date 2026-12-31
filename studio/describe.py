"""Write title ideas, a description and hashtags from a project's own script.

Nothing is sent anywhere and nothing is invented: every fact comes from the
script. The result is a plain text file that can be edited before posting.
"""
import json
import re

from . import presenter_clips, voices

TOPICS = {"phishing": "Phishing", "ransomware": "Ransomware", "malware": "Malware", "credential stuffing": "CredentialStuffing",
          "data breach": "DataBreach", "breached": "DataBreach", "password": "PasswordSecurity", "two factor": "TwoFactorAuthentication",
          "deepfake": "Deepfake", "artificial intelligence": "AI", "ai": "AI", "scam": "ScamAlert", "bank": "BankingSafety",
          "privacy": "Privacy", "hacker": "Hacking", "career": "TechCareers"}
ALWAYS = ("CyberSecurity", "OnlineSafety")


def has(text, term):
    return re.search(rf"\b{re.escape(term)}s?\b", text, re.IGNORECASE)


def title_ideas(title, scenes):
    ideas = [title] if title else []
    first = {role: next((s for s in scenes if s.role == role), None) for role in ("hook", "solution", "takeaway")}
    hook, solution, takeaway = first["hook"], first["solution"], first["takeaway"]
    if hook and hook.headline:
        ideas.append(f"{hook.headline} {solution.headline}" if hook.headline.endswith("?") and solution and solution.headline
                     else hook.headline)
    spoken = " ".join(line for s in scenes for line in s.lines)
    term = re.search(r"\b(?:That|This|It) is called ([a-z][a-z ]{2,40})[.,]", spoken)
    if term:
        ideas.append(f"What is {term.group(1).strip()}? A simple explanation")
    if takeaway and takeaway.headline:
        ideas.append(takeaway.headline)
    return [i for n, i in enumerate(ideas) if i.lower() not in [x.lower() for x in ideas[:n]]]


def hashtags(text, most=5):
    found = sorted((has(text, term).start(), tag) for term, tag in TOPICS.items() if has(text, term))
    tags = []
    for _, tag in found:
        if tag not in tags:
            tags.append(tag)
    return ["#" + t for t in (tags[:most - len(ALWAYS)] + list(ALWAYS))]


def disclosure(project, scenes):
    shown = any(presenter_clips.needs_clip(s) for s in scenes)  # a cartoon is plainly a drawing
    state = voices.load_state(project)
    if state["use"] != "clone":
        return "The presenter in this video was made with AI." if shown else ""
    record = voices.PROFILES / state["voice"] / "profile.json"
    designed = record.exists() and json.loads(record.read_text(encoding="utf-8")).get("consent", "").startswith("Designed")
    if designed:
        return f"The {'presenter and voice' if shown else 'voice'} in this video {'were' if shown else 'was'} made with AI."
    return ("The presenter in this video was made with AI. " if shown else "") + \
        "The narration is an AI copy of a real voice, used with permission."


def write(project, title, scenes):
    lines = {role: [line for s in scenes if s.role == role for line in s.lines] for role in ("hook", "story", "solution", "takeaway")}
    points = [s.headline for s in scenes if s.role in ("story", "solution") and s.headline]
    tags = hashtags(" ".join([title] + [x for s in scenes for x in s.lines]))
    note = disclosure(project, scenes)
    opening = " ".join(lines["hook"][:2]) or title
    action = " ".join(lines["takeaway"])
    parts = [opening]
    if points:
        parts.append("In this video:\n" + "\n".join(f"• {p}" for p in points))
    elif lines["story"]:
        parts.append(" ".join(lines["story"]))
    if lines["solution"]:
        parts.append("What to do:\n" + "\n".join(f"• {x}" for x in lines["solution"]))
    parts += [action, note, " ".join(tags)]
    short = [lines["hook"][0] if lines["hook"] else title, action, note, " ".join(tags[:3])]
    return layout(title_ideas(title, scenes), parts, short)


def layout(titles, parts, short):
    titles = [t for n, t in enumerate(titles) if t and t.lower() not in [x.lower() for x in titles[:n]]]
    return ("## Title ideas\n" + "\n".join(titles)
            + "\n\n## Description\n" + "\n\n".join(p for p in parts if p)
            + "\n\n## Short caption for Shorts, Reels and TikTok\n" + "\n\n".join(p for p in short if p) + "\n")


def save(project, title, scenes):
    path = project / "description.txt"
    text = write(project, title, scenes)
    if path.exists() and path.read_text(encoding="utf-8") != text:
        path.replace(project / "description_previous.txt")  # keeps your own edits
    path.write_text(text, encoding="utf-8")
    return path
