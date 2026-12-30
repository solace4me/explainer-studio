"""One stage of the presenter's clip, run in its own process to free the graphics card.

  her_clip.py motion FACE.png SPEECH.wav OUT.mp4    head, eyes and jaw (.venv-avatar)
  her_clip.py lips MOTION.mp4 SPEECH.wav OUT.mp4    MuseTalk lips      (.venv-musetalk)
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "huggingface"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("AMPIXA_TH_CACHE", str(ROOT / "models" / "talkinghead"))


def main(stage, picture, speech, output):
    from studio.media import need_ffmpeg
    need_ffmpeg()
    if stage == "lips":
        from studio import moving_lips
        moving_lips.render(picture, speech, output)
        return
    from ampixa_talkinghead import Avatar
    part = Path(output).with_name("part_" + Path(output).name)
    avatar = Avatar(str(picture), renderer="full")
    # The settings behind the approved clip A.
    avatar.kw["use_d_keys"] = {"exp": 1.0, "pitch": 1, "yaw": 1, "roll": 1, "t": 1}
    avatar.kw["smo_k_d"] = 3
    from studio import blinks
    levels = blinks.loudness(speech)
    found = blinks.starts(levels)
    avatar.kw["delta_eye_arr"] = blinks.track(found, len(levels), avatar.kw["delta_eye_arr"])
    avatar.kw["delta_eye_open_n"] = [0]  # play that list once, from the first frame
    print("  Blinks at", ", ".join(f"{(s + blinks.CLOSED) / blinks.FPS:.1f} s" for s in found) or "none", flush=True)
    avatar.speak(str(speech), str(part))
    part.replace(output)


if __name__ == "__main__":
    main(*sys.argv[1:5])
