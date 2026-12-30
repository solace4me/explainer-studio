"""Voice tool for Explainer Studio. Run it without options for a menu.

  voice list                              saved voices
  voice add NAME RECORDING                save a new voice
  voice make projects/video-02            create the voice for new or changed lines
  voice redo projects/video-02 4          make another version of line 4
  voice back projects/video-02 4          return to the version before
  voice next projects/video-02 4          go to the version after
  voice use projects/video-02 recording   use your own recording (or: clone)
  voice compare NAME NAME                 the same sentence in two voices
"""
import argparse
import sys
import time
from pathlib import Path

from studio import render, script, voices
from studio.cloner import BadTake, Cloner
from studio.media import RenderError, need_ffmpeg

ROOT = Path(__file__).resolve().parent
PARAGRAPH = ROOT / "brand" / "sample_paragraph.txt"
COMPARE = "Today I will show you one simple way to keep your account safe. Are you ready?"
cloner = Cloner()


def yes(question):
    return input(question + " (y/n): ").strip().lower() in ("y", "yes")


def open_project(folder):
    folder = Path(folder).resolve()
    title, scenes = render.load(folder)
    return folder, scenes, voices.load_state(folder)


def show_voices():
    print("Saved voices: " + (", ".join(voices.names()) or "none yet"))


def add(name, recording):
    print(f"\nThe standard paragraph:\n\n{PARAGRAPH.read_text(encoding='utf-8')}")
    if yes("Did you read exactly this paragraph?"):
        words = PARAGRAPH.read_text(encoding="utf-8")
    else:
        words = input("Type exactly what you said: ")
    if not words.strip():
        raise RenderError("The words are needed to copy the voice well. Nothing was saved.")
    allowed = yes("Is this your voice, or do you have the speaker's permission?")
    for warning in voices.add(name, recording.strip().strip('"'), words, allowed):
        print("Note: " + warning)
    print(f"Saved the voice '{name}'.")


def speak_lines(folder, scenes, state, voice, numbers):
    lines, failed = voices.script_lines(scenes), []
    for n in numbers:
        text = lines[n - 1][2]
        print(f"Line {n} of {len(lines)}: {text}")
        began = time.perf_counter()
        try:
            voices.add_take(folder, state, voice, text, lambda path: cloner.speak(voice, text, path))
        except BadTake:
            failed.append(str(n))
            continue
        print(f"  done in {time.perf_counter() - began:.0f} s")
    if failed:
        raise RenderError(f"Line {', '.join(failed)} did not come out well after several tries. Click the button again, or change the "
                          "words a little. The other lines are saved.")


def make(project, name=None):
    folder, scenes, state = open_project(project)
    name = name or state["voice"] or (voices.names() or [""])[-1]
    voice = voices.profile(name)
    todo = voices.missing(folder, scenes, state, voice)
    print(f"Voice: {name}. {len(todo)} of {len(voices.script_lines(scenes))} lines to create.")
    state["voice"] = name  # remembered even if this stops halfway
    speak_lines(folder, scenes, state, voice, todo)
    state["use"] = "clone"
    voices.save_state(folder, state)
    print("The voice is ready. Now make the video.")


def line_action(action, project, number):
    folder, scenes, state = open_project(project)
    voice = voices.profile(state["voice"])
    lines = voices.script_lines(scenes)
    if not 1 <= number <= len(lines):
        raise RenderError(f"Choose a line from 1 to {len(lines)}.")
    text = lines[number - 1][2]
    if action == "redo":
        speak_lines(folder, scenes, state, voice, [number])
    else:
        now, count = voices.pick_take(folder, state, voice, text, -1 if action == "back" else 1)
        print(f"Line {number} now uses version {now} of {count}.")
    print(f"Listen: {voices.chosen_clip(folder, state, voice, text)}")


def use(project, source):
    folder, _, state = open_project(project)
    if source == "clone" and not state["voice"]:
        raise RenderError("Create the cloned voice first.")
    state["use"] = source
    voices.save_state(folder, state)
    print(f"This video now uses the {'cloned voice' if source == 'clone' else 'recording'}.")


def compare(first, second):
    out = ROOT / "private" / "compare"
    out.mkdir(parents=True, exist_ok=True)
    for name in (first, second):
        cloner.speak(voices.profile(name), COMPARE, out / f"{name}.wav")
        print(f"Listen: {out / (name + '.wav')}")


def show_lines(project):
    folder, scenes, state = open_project(project)
    voice = voices.profile(state["voice"]) if state["voice"] else None
    for n, (_, _, text) in enumerate(voices.script_lines(scenes), 1):
        ready = voice and voices.chosen_clip(folder, state, voice, text)
        print(f"{n:>3} {'ready' if ready else 'to do'}  {text}")


def choose_project():
    found = sorted(p.parent for p in (ROOT / "projects").glob("*/script.md"))
    for n, folder in enumerate(found, 1):
        print(f"  {n}. {folder.name}")
    answer = input("Which video? Number: ").strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(found):
        raise RenderError("Choose a number from the list.")
    return found[int(answer) - 1]


def ask_line(project):
    show_lines(project)
    answer = input("Which line? Number: ").strip()
    if not answer.isdigit():
        raise RenderError("Type a line number.")
    return int(answer)


def menu():
    while True:
        print("\nEXPLAINER STUDIO: VOICE\n"
              "  1. Create the voice for a video (new or changed lines only)\n"
              "  2. Make another version of one line\n"
              "  3. Go back to the version before\n"
              "  4. Make the finished videos\n"
              "  5. Save a new voice\n"
              "  6. Compare two voices\n"
              "  7. Switch a video between cloned voice and recording\n"
              "  0. Close")
        choice = input("Choose: ").strip()
        try:
            if choice == "0":
                return
            if choice == "1":
                project = choose_project()
                show_voices()
                make(project, input("Voice name (press Enter to keep the current one): ").strip() or None)
            elif choice in ("2", "3"):
                project = choose_project()
                line_action("redo" if choice == "2" else "back", project, ask_line(project))
            elif choice == "4":
                render.render(choose_project(), ["9x16", "16x9"])
            elif choice == "5":
                add(input("Name, such as temitope-2027-03: ").strip(),
                    input("Drag the recording here and press Enter: "))
            elif choice == "6":
                show_voices()
                compare(input("First voice: ").strip(), input("Second voice: ").strip())
            elif choice == "7":
                project = choose_project()
                use(project, "clone" if yes("Use the cloned voice?") else "recording")
        except (RenderError, script.ScriptError) as error:
            print(f"\nStopped: {error}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action")
    sub.add_parser("list")
    c = sub.add_parser("add"); c.add_argument("name"); c.add_argument("recording")
    c = sub.add_parser("make"); c.add_argument("project"); c.add_argument("--voice")
    for name in ("redo", "back", "next"):
        c = sub.add_parser(name); c.add_argument("project"); c.add_argument("line", type=int)
    c = sub.add_parser("use"); c.add_argument("project"); c.add_argument("source", choices=["clone", "recording"])
    c = sub.add_parser("compare"); c.add_argument("first"); c.add_argument("second")
    a = p.parse_args()
    try:
        need_ffmpeg()
        if not a.action:
            menu()
        elif a.action == "list":
            show_voices()
        elif a.action == "add":
            add(a.name, a.recording)
        elif a.action == "make":
            make(a.project, a.voice)
        elif a.action == "use":
            use(a.project, a.source)
        elif a.action == "compare":
            compare(a.first, a.second)
        else:
            line_action(a.action, a.project, a.line)
    except (RenderError, script.ScriptError) as error:
        sys.exit(f"Stopped: {error}")


if __name__ == "__main__":
    main()
