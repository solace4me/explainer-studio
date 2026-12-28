"""Phase 0 test: clone a voice with Qwen3-TTS and measure speed and memory.

Reads   private/voice_sample.wav and private/voice_sample.txt
Writes  private/voice_test/*.wav and reports/voice_test.txt
"""
import os
import sys
import time
import traceback
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "huggingface"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

MODEL = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
PRIVATE = ROOT / "private"
LINES = [
    "Your phone buzzes. It says your bank account has been locked.",
    "That message may be phishing, a trick to make you act before you think.",
    "The link can open a fake website, or put malware on your phone.",
    "Some malware is ransomware. It uses encryption to lock your own files.",
    "Antivirus software and a firewall help, but they cannot stop every trick.",
    "If a data breach has leaked your password, criminals can try it on other sites.",
    "That is called credential stuffing.",
    "So do not tap the link. Open your bank's app yourself, or call the number on your card.",
    "Use a password manager, and turn on two factor authentication.",
    "Today, delete one suspicious message, and warn one person you care about.",
]


def confirm_consent():
    record = PRIVATE / "voice_consent.txt"
    if record.exists():
        return
    print("Only clone your own voice, or a voice whose owner has agreed.")
    if input("Is this your voice, or do you have the speaker's permission? Type yes or y: ").strip().lower() not in ("yes", "y"):
        sys.exit("Stopped. Nothing was generated.")
    record.write_text(f"Confirmed on {date.today()} for voice_sample.wav\n", encoding="utf-8")


def main():
    sample, words = PRIVATE / "voice_sample.wav", PRIVATE / "voice_sample.txt"
    for path in (sample, words):
        if not path.exists():
            sys.exit(f"Missing {path}")
    confirm_consent()

    import numpy as np
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    gpu = torch.cuda.is_available()
    if not gpu:
        print("The NVIDIA card is not available to PyTorch, so this will run slowly on the processor.")
    print("Loading the model. The first run downloads about 2.5 GB.")
    began = time.perf_counter()
    model = Qwen3TTSModel.from_pretrained(
        MODEL, device_map="cuda:0" if gpu else "cpu",
        dtype=torch.bfloat16 if gpu else torch.float32, attn_implementation="sdpa")
    loaded = time.perf_counter() - began

    out = PRIVATE / "voice_test"
    out.mkdir(exist_ok=True)
    rows, parts, spoken, working = [], [], 0.0, 0.0
    try:
        prompt = model.create_voice_clone_prompt(
            ref_audio=str(sample), ref_text=words.read_text(encoding="utf-8").strip())
        for n, text in enumerate(LINES, 1):
            began = time.perf_counter()
            # 360 tokens is about 29 s of audio, a guard against runaway generation.
            wavs, rate = model.generate_voice_clone(
                text=text, language="English", voice_clone_prompt=prompt, max_new_tokens=360)
            took = time.perf_counter() - began
            wav = np.asarray(wavs[0], dtype=np.float32)
            length = len(wav) / rate
            sf.write(out / f"line_{n:02}.wav", wav, rate)
            parts += [wav, np.zeros(int(rate * 0.45), dtype=np.float32)]
            spoken, working = spoken + length, working + took
            rows.append(f"{n:>2}  {length:5.1f} s audio  {took:6.1f} s to make  {text}")
            print(rows[-1])
    except torch.cuda.OutOfMemoryError:
        rows.append("STOPPED: the graphics card ran out of memory.")
        print(rows[-1], "Close other apps that use the graphics card and try again.")
    if parts:
        sf.write(out / "full_test.wav", np.concatenate(parts), rate)

    peak = f"{torch.cuda.max_memory_reserved() / 2**30:.2f} GB" if gpu else "not used"
    summary = [f"Voice test, {date.today()}", f"Model: {MODEL}",
               f"Device: {torch.cuda.get_device_name(0) if gpu else 'processor'}",
               f"Load time (includes any download): {loaded:.0f} s", f"Peak graphics memory: {peak}",
               f"Audio made: {spoken:.1f} s in {working:.1f} s", ""] + rows
    if spoken:
        summary.insert(6, f"Seconds of work per second of speech: {working / spoken:.2f}")
    report = ROOT / "reports" / "voice_test.txt"
    report.parent.mkdir(exist_ok=True)
    report.write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n" + "\n".join(summary[:7]))
    print(f"\nListen to: {out / 'full_test.wav'}")


if __name__ == "__main__":
    log = ROOT / "reports" / "voice_test_log.txt"
    log.parent.mkdir(exist_ok=True)
    log.write_text("Started. If nothing follows, it is still running or the window was closed.\n", encoding="utf-8")
    try:
        main()
    except SystemExit as stop:
        log.write_text(f"{stop.code}\n", encoding="utf-8")
        raise
    except BaseException:
        log.write_text(traceback.format_exc(), encoding="utf-8")
        raise
    log.write_text("Finished.\n", encoding="utf-8")
