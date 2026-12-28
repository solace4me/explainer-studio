"""Design a female voice for the presenter, then watch her speak with it.

The voice is described in words, so it belongs to no real person. A short
sample is made once with the larger Qwen3-TTS VoiceDesign model on the
processor. After that, the voice tool copies the sample like any saved voice.
"""
import json
import os
import subprocess
import sys
import time
import traceback
import wave
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "huggingface"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
OUT = ROOT / "private" / "voice_design"
LOG = ROOT / "reports" / "her_voice_log.txt"
SAMPLE = ("Hello, and welcome. Every day, people lose their accounts because of one small mistake. "
          "Today, I will show you how it happens, and what you can do about it. Are you ready? Then let us begin.")
WOMAN = "A Nigerian woman in her mid thirties, speaking clear English with a natural Nigerian accent. "
VOICES = [
    WOMAN + "Warm and confident, like a professional presenter. Medium pitch, steady pace.",
    WOMAN + "Bright and friendly, like a teacher who enjoys explaining. Slightly higher pitch, lively pace.",
    WOMAN + "Calm and trustworthy, like a news reader. Slightly lower pitch, unhurried pace.",
]


def note(text):
    print(text, flush=True)
    with LOG.open("a", encoding="utf-8") as log:
        log.write(text + "\n")


def design():
    import soundfile
    import torch
    from qwen_tts import Qwen3TTSModel

    note("Loading the voice designer. The first run downloads about 4.5 GB.")
    # Too large for a 4 GB graphics card, so it runs on the processor. Slow, but only needed once.
    model = Qwen3TTSModel.from_pretrained(MODEL, device_map="cpu", dtype=torch.float32, attn_implementation="sdpa")
    if OUT.exists():  # keep earlier voices
        OUT.rename(OUT.with_name(f"voice_design_{datetime.now():%Y%m%d_%H%M%S}"))
    OUT.mkdir(parents=True)
    for n, description in enumerate(VOICES, 1):
        note(f"Making voice {n} of {len(VOICES)}. This can take several minutes.")
        began = time.perf_counter()
        wavs, rate = model.generate_voice_design(text=SAMPLE, language="English", instruct=description,
                                                 max_new_tokens=350)
        soundfile.write(str(OUT / f"voice_{n}.wav"), wavs[0], rate, subtype="PCM_16")
        note(f"  voice_{n}.wav: {len(wavs[0]) / rate:.1f} s of speech in {time.perf_counter() - began:.0f} s")
    print(f"\nListen to the voices in {OUT}\nThen choose 2 and type your favourite number.")


def speak(number):
    """Save the chosen voice, then say the opening of video 2 with it."""
    from studio import render, voices
    from studio.cloner import Cloner

    sample = OUT / f"voice_{number}.wav"
    if not sample.exists():
        raise SystemExit(f"There is no voice number {number}.")
    chosen = OUT / f"voice_{number}.name"
    if chosen.exists():
        name = chosen.read_text(encoding="utf-8")
    else:
        name = f"presenter-{datetime.now():%Y%m%d-%H%M}-{number}"
        for warning in voices.add(name, sample, SAMPLE, True):
            note("Note: " + warning)
        path = voices.PROFILES / name / "profile.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["consent"] = "Designed voice, not a real person"
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        chosen.write_text(name, encoding="utf-8")
    note(f"Saved as the voice '{name}'.")

    _, scenes = render.load(ROOT / "projects" / "video-02")
    voice, cloner, clips = voices.profile(name), Cloner(), []
    for n, text in enumerate(scenes[0].lines, 1):
        note(f"Speaking: {text}")
        clip = OUT / f"speaking_{number}_{n}.wav"
        cloner.speak(voice, text, clip)
        clips.append(clip)
    with wave.open(str(ROOT / "private" / "person" / "hook.wav"), "wb") as joined:
        for n, clip in enumerate(clips):
            with wave.open(str(clip), "rb") as part:
                if n == 0:
                    joined.setparams(part.getparams())
                joined.writeframes(part.readframes(part.getnframes()))
                joined.writeframes(b"\0\0" * int(part.getframerate() * 0.45))


def step(*command):
    """Run one stage in its own process, so each gives back its memory."""
    return subprocess.run([str(c) for c in command], cwd=ROOT).returncode == 0


def menu():
    here = Path(__file__).resolve()
    while True:
        print("\nEXPLAINER STUDIO: HER VOICE\n  1. Make three female voices to choose from\n"
              "  2. Choose a voice and watch her speak\n  0. Close")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        if choice == "1":
            if not (ROOT / "models" / "huggingface" / "hub" / ("models--" + MODEL.replace("/", "--"))).exists():
                print("This needs a one time download of about 4.5 GB, saved inside this folder.")
                if input("Download now? (y/n): ").strip().lower() not in ("y", "yes"):
                    print("Nothing was downloaded.")
                    continue
            step(sys.executable, here, "design")
        elif choice == "2":
            number = input("Which voice? Number: ").strip()
            if step(sys.executable, here, "speak", number):
                step(ROOT / ".venv-avatar" / "Scripts" / "python.exe", ROOT / "tools" / "presenter_test.py", "1", "3")


if __name__ == "__main__":
    LOG.parent.mkdir(exist_ok=True)
    try:
        if len(sys.argv) == 1:
            menu()
        else:
            note(f"\n== {datetime.now():%Y-%m-%d %H:%M} {' '.join(sys.argv[1:])}")
            design() if sys.argv[1] == "design" else speak(sys.argv[2])
    except Exception as error:
        with LOG.open("a", encoding="utf-8") as log:
            log.write(traceback.format_exc())
        print(f"\nIt stopped: {error}\nThe details are saved for Claude to read.")
        sys.exit(1)
