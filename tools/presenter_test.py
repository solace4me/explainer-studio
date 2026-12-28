"""Make the chosen presenter faces speak the opening of video 2.

  presenter_test.py 1 3

Reads   private/person/faces/face_N.png and private/person/hook.wav
Writes  private/person/speaking/face_N_*.mp4 and reports/presenter_test.txt

If face_N_relaxed.png exists, it is used in two versions: normal lips, and
stronger lips with less smoothing between frames.
"""
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "huggingface"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("AMPIXA_TH_CACHE", str(ROOT / "models" / "talkinghead"))
sys.path.insert(0, str(ROOT))
PERSON = ROOT / "private" / "person"


def main(numbers):
    from ampixa_talkinghead import Avatar

    from studio.media import ffmpeg, need_ffmpeg

    need_ffmpeg()

    voice, out = PERSON / "hook.wav", PERSON / "speaking"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for n in numbers:
        print(f"Making face {n} speak. This takes a few minutes.")
        try:
            relaxed = PERSON / "faces" / f"face_{n}_relaxed.png"
            photo = relaxed if relaxed.exists() else PERSON / "faces" / f"face_{n}.png"
            # (name, lip strength, frames smoothed together)
            versions = [("relaxed", 1.0, 3), ("strong", 1.35, 1)] if relaxed.exists() else [("usual", 1.0, 3)]
            avatar = Avatar(str(photo), renderer="full")
            for label, strength, smooth in versions:
                began = time.perf_counter()
                raw, final = out / f"face_{n}_{label}_raw.mp4", out / f"face_{n}_{label}.mp4"
                avatar.kw["use_d_keys"] = {"exp": strength, "pitch": 1, "yaw": 1, "roll": 1, "t": 1}
                avatar.kw["smo_k_d"] = smooth
                avatar.speak(str(voice), str(raw))
                # Use the clean voice recording for the sound, not the tool's copy.
                ffmpeg("-i", raw, "-i", voice, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af",
                       "loudnorm=I=-14:TP=-1.5", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", final)
                raw.unlink()
                rows.append(f"face {n} {label}: finished in {time.perf_counter() - began:.0f} s")
        except Exception:
            rows.append(f"face {n}: FAILED\n{traceback.format_exc()}")
        print(rows[-1])
        (ROOT / "reports" / "presenter_test.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"\nWatch the videos in {out}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["1", "3"])
