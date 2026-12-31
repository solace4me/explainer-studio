"""Create a fictional presenter with FLUX.2 klein 4B, then change her outfits.

  person.py            menu
  person.py setup      download the picture tool and model
  person.py faces      make four faces to choose from
  person.py outfits 2  dress face 2 in every outfit
  person.py hair face_1_office   try the hairstyles on one picture
  person.py relax 2    make a version of face 2 that is not smiling, for speaking

Pictures go to private/person/. The look is described in brand/person.json.
"""
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import pictures

MODELS = ROOT / "models" / "person"
OUT = ROOT / "private" / "person"
LOG = ROOT / "reports" / "person_log.txt"
TOOL_URL = ("https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1307-0a45f1e/"
            "sd-master-0a45f1e-bin-win-cuda12-x64.zip")
TOOL_SHA = "b5af0f0f6ef5e758646ff217bada1ac2a922890c9ffab1871120efcd1a9f51c7"
FILES = {"model": ("leejet/FLUX.2-klein-4B-GGUF", "flux-2-klein-4b-Q4_0.gguf"),
         "text": ("unsloth/Qwen3-4B-GGUF", "Qwen3-4B-Q4_K_S.gguf"),
         "vae": ("Comfy-Org/flux2-klein-4B", "split_files/vae/flux2-vae.safetensors")}
SIZE = (720, 1280)


class Stop(Exception):
    pass


def note(text):
    print(text)
    with LOG.open("a", encoding="utf-8") as log:
        log.write(text + "\n")


def tool():
    return next((MODELS / "tool").rglob("sd-cli.exe"), None)


def ready():
    return tool() and all((MODELS / name).exists() for _, name in FILES.values())


def setup():
    MODELS.mkdir(parents=True, exist_ok=True)
    if not tool():
        note("Downloading the picture tool (about 430 MB)...")
        archive = MODELS / "tool.zip"
        with urllib.request.urlopen(TOOL_URL, timeout=60) as source, archive.open("wb") as target:
            shutil.copyfileobj(source, target, 1 << 20)
        with archive.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        if digest != TOOL_SHA:
            archive.unlink()
            raise Stop("The picture tool did not download correctly, so it was deleted. Please try again.")
        with zipfile.ZipFile(archive) as z:
            z.extractall(MODELS / "tool")
        archive.unlink()
    os.environ.setdefault("HF_HOME", str(ROOT / "models" / "huggingface"))
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    from huggingface_hub import hf_hub_download
    for repo, name in FILES.values():
        if not (MODELS / name).exists():
            note(f"Downloading {Path(name).name}...")
            hf_hub_download(repo, name, local_dir=str(MODELS))
    note("The picture tool is ready.")


def draw(prompt, target, seed, reference=None, kind="face"):
    if not ready():
        raise Stop("The picture tool is not installed yet.")
    target.parent.mkdir(parents=True, exist_ok=True)
    command = [tool(), "--diffusion-model", MODELS / FILES["model"][1], "--llm", MODELS / FILES["text"][1],
               "--vae", MODELS / FILES["vae"][1], "-p", prompt, "-W", SIZE[0], "-H", SIZE[1], "--steps", 4,
               "--cfg-scale", "1.0", "--sampling-method", "euler", "--offload-to-cpu", "--vae-tiling",
               "--seed", seed, "-o", target]
    if reference:
        command += ["-r", reference]
    # The voice setup already holds the NVIDIA files this tool needs.
    env = dict(os.environ, PATH=str(ROOT / ".venv" / "Lib" / "site-packages" / "torch" / "lib")
               + os.pathsep + os.environ["PATH"])
    began = time.perf_counter()
    result = subprocess.run([str(c) for c in command], cwd=tool().parent, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if result.returncode or not target.exists():
        with LOG.open("a", encoding="utf-8") as log:
            log.write(result.stdout[-6000:] + "\n")
        raise Stop("The picture could not be made. The details are saved for Claude to read.")
    if not reference or pictures.origin(reference) == "face":  # a changed photo of a real person is not an invented one
        pictures.remember(kind, target)
    note(f"  {target.name}, seed {seed}, {time.perf_counter() - began:.0f} s")


def look():
    return json.loads((ROOT / "brand" / "person.json").read_text(encoding="utf-8"))


def faces():
    person = look()
    folder = OUT / "faces"
    if folder.exists():  # keep earlier faces
        folder.rename(OUT / f"faces_{datetime.now():%Y%m%d_%H%M%S}")
    for n, hair in enumerate(person["hair_options"], 1):
        note(f"Face {n} of {len(person['hair_options'])}: {hair}")
        draw(f"{person['person']} {hair}. She wears {person['outfits']['blazer']}. {person['photo']}",
             folder / f"face_{n}.png", random.randrange(1, 2**31))
    print(f"\nLook at the faces in {folder}\nThen choose your favourite number.")


def outfits(number):
    person = look()
    face = OUT / "faces" / f"face_{number}.png"
    if not face.exists():
        raise Stop(f"There is no face number {number}.")
    folder = OUT / f"looks_face_{number}"
    for name, clothes in person["outfits"].items():
        if name == "blazer":
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(face, folder / "blazer.png")
            continue
        note(f"Outfit: {name}")
        draw(f"Change only the woman's clothes. She now wears {clothes}. Keep exactly the same face, hair, "
             "expression, pose, lighting, framing and background.", folder / f"{name}.png",
             random.randrange(1, 2**31), face)
    print(f"\nLook at the outfits in {folder}")


def hair(name, tries=3):
    """Try every hairstyle a few times, because some results change her face a little."""
    face = OUT / "faces" / f"{name}.png"
    if not face.exists():
        raise Stop(f"There is no picture called {name}.")
    folder = OUT / f"hair_{name}"
    styles = look()["hairstyles"]
    for style, words in styles.items():
        note(f"Hairstyle: {style}")
        for _ in range(tries):
            n = 1
            while (folder / f"{style}_{n}.png").exists():
                n += 1
            draw(f"Change only the woman's hair. {words} Her whole face, forehead, ears and cheeks stay clear of hair. "
                 "Keep exactly the same woman, face, skin, closed lips, calm expression, earrings, clothes, pose, "
                 "lighting, framing and blurred office background.", folder / f"{style}_{n}.png",
                 random.randrange(1, 2**31), face)
    print(f"\nLook at the hairstyles in {folder}\nTell Claude which one still looks most like her.")
    if os.name == "nt":
        os.startfile(folder)


def relax(number):
    """The speaking tool adds lip movement to the photo, so a smile would stay in every word."""
    face = OUT / "faces" / f"face_{number}.png"
    if not face.exists():
        raise Stop(f"There is no face number {number}.")
    note(f"Relaxing the mouth of face {number}")
    draw("Change only the woman's mouth and expression. She is not smiling. Her face is calm and neutral, her lips are "
         "relaxed and gently closed in a straight line, the corners of her mouth are level, and her cheeks are relaxed. "
         "Keep exactly the same woman, eyes, hair, clothes, pose, lighting, framing and background.",
         OUT / "faces" / f"face_{number}_relaxed.png", random.randrange(1, 2**31), face)


def menu():
    if not ready():
        print("This needs a one time download of roughly 5.6 GB. Everything stays inside this folder.\n"
              "To undo it later, delete the models\\person folder.")
        if input("Download now? (y/n): ").strip().lower() not in ("y", "yes"):
            print("Nothing was downloaded.")
            return
        setup()
    while True:
        print("\nEXPLAINER STUDIO: PRESENTER\n  1. Make four faces to choose from\n"
              "  2. Dress one face in every outfit\n"
              "  3. Try braids on the presenter\n  0. Close")
        choice = input("Choose: ").strip()
        try:
            if choice == "0":
                return
            if choice == "1":
                faces()
            elif choice == "2":
                outfits(input("Which face? Number: ").strip())
            elif choice == "3":
                hair("face_1_office")
        except Stop as error:
            note(f"\nStopped: {error}")


if __name__ == "__main__":
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as log:
        log.write(f"\n== {datetime.now():%Y-%m-%d %H:%M}\n")
    try:
        if len(sys.argv) == 1:
            menu()
        elif sys.argv[1] == "setup":
            setup()
        elif sys.argv[1] == "faces":
            faces()
        elif sys.argv[1] == "outfits" and len(sys.argv) == 3:
            outfits(sys.argv[2])
        elif sys.argv[1] == "hair" and len(sys.argv) == 3:
            hair(sys.argv[2])
        elif sys.argv[1] == "relax" and len(sys.argv) == 3:
            relax(sys.argv[2])
        else:
            print(__doc__)
    except Stop as error:
        note(f"Stopped: {error}")
        sys.exit(1)
    except Exception:
        with LOG.open("a", encoding="utf-8") as log:
            log.write(traceback.format_exc())
        raise
