"""Phase 0 test: make one photo speak, and measure speed, memory and quality.

Uses the public domain photo and speech clip that come with the tool.
Writes  private/avatar_test/*.mp4 and reports/avatar_test.txt
"""
import os
import time
import traceback
from datetime import date
from importlib.resources import files
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "huggingface"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("AMPIXA_TH_CACHE", str(ROOT / "models" / "talkinghead"))


def main():
    import torch
    from ampixa_talkinghead import Avatar

    gpu = torch.cuda.is_available()
    out = ROOT / "private" / "avatar_test"
    out.mkdir(parents=True, exist_ok=True)
    assets = files("ampixa_talkinghead.web").joinpath("examples")
    rows = [f"Avatar test, {date.today()}", f"Device: {torch.cuda.get_device_name(0) if gpu else 'processor'}"]
    for label, renderer in (("fast", "realtime"), ("best", "full")):
        print(f"\nMaking the '{label}' version. The first run downloads the model files.")
        if gpu:
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
        try:
            began = time.perf_counter()
            avatar = Avatar(str(assets / "face15.jpg"), renderer=renderer)
            ready = time.perf_counter() - began
            video = out / f"example_{label}.mp4"
            began = time.perf_counter()
            avatar.speak(str(assets / "english_female_2.wav"), str(video))
            took = time.perf_counter() - began
            seconds = avatar.last_stats["frames"] / 25
            peak = f"{torch.cuda.max_memory_reserved() / 2**30:.2f} GB" if gpu else "not used"
            rows.append(f"{label}: {seconds:.1f} s video in {took:.0f} s ({took / seconds:.1f} s per second), "
                        f"setup {ready:.0f} s, {avatar.last_stats['ms_per_frame']} ms per frame, "
                        f"graphics memory {peak}, {avatar.last_stats['backend']}")
            del avatar
        except Exception as error:
            rows.append(f"{label}: FAILED, {type(error).__name__}: {error}")
            rows.append(traceback.format_exc())
        print(rows[-1])
    report = ROOT / "reports" / "avatar_test.txt"
    report.parent.mkdir(exist_ok=True)
    report.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"\nWatch the videos in {out}")


if __name__ == "__main__":
    log = ROOT / "reports" / "avatar_test_log.txt"
    log.parent.mkdir(exist_ok=True)
    log.write_text("Started. If nothing follows, it is still running or the window was closed.\n", encoding="utf-8")
    try:
        main()
    except BaseException:
        log.write_text(traceback.format_exc(), encoding="utf-8")
        raise
    log.write_text("Finished.\n", encoding="utf-8")
