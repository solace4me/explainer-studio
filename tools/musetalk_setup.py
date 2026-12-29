"""Download the pinned official MuseTalk 1.5 inference models locally."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from studio.musetalk import MODEL_DIR, MODEL_FILES, SOURCE_REVISION, missing_models


def main():
    from huggingface_hub import snapshot_download

    source = MODEL_DIR / "source"
    if not source.exists():
        subprocess.run(["git", "clone", "--no-checkout", "https://github.com/TMElyralab/MuseTalk.git", str(source)], check=True)
    subprocess.run(["git", "-C", str(source), "checkout", "--detach", SOURCE_REVISION], check=True)
    for repo, revision, folder, names in MODEL_FILES:
        print(f"Downloading {repo} into models/musetalk/{folder} (cached files are reused)", flush=True)
        snapshot_download(repo, revision=revision, local_dir=MODEL_DIR / folder,
                          allow_patterns=list(names), max_workers=2)
    if missing_models():
        raise RuntimeError("Some model files are missing; run setup again to resume.")
    manifest = {"source_revision": SOURCE_REVISION,
                "models": [dict(repo=r, revision=v, folder=f, files=list(n)) for r, v, f, n in MODEL_FILES]}
    (MODEL_DIR / "installed.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("Pinned MuseTalk 1.5 models downloaded.", flush=True)


if __name__ == "__main__":
    main()
