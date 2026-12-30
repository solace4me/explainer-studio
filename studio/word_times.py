"""Hear when each word of a line is spoken.

The words are already known from the script, so nothing is guessed: Whisper only
says which part of the sound belongs to which word. Everything runs on this laptop
with the small Whisper model that the lip tool already uses. The word list in
studio/words comes from OpenAI's Whisper project (MIT licence).
"""
import base64
import json
import re
from functools import lru_cache
from pathlib import Path

from . import timing, voices
from .media import RenderError, fingerprint, listen

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "models" / "musetalk" / "whisper"
WORDS = Path(__file__).with_name("words") / "multilingual.tiktoken"
START = [50258, 50259, 50359, 50363]  # start, English, write down, without times
STOP = 50257
HEADS = ((2, 2), (3, 0), (3, 2), (3, 3), (3, 4), (3, 5))  # the parts of this model that follow the sound
STEP = 0.02     # seconds in one step of the model's listening
LONGEST = 29.5  # seconds the model can hear at once


def ready():
    return (MODEL / "model.safetensors").exists() and WORDS.exists()


@lru_cache(1)
def ranks():
    rows = (row.split() for row in WORDS.read_text(encoding="ascii").splitlines() if row)
    return {base64.b64decode(token): int(number) for token, number in rows}


def pieces(text):
    """The numbers Whisper uses for one word, written with its leading space."""
    out = []
    for part in re.findall(r"'(?:s|t|re|ve|m|ll|d)| ?[^\W\d_]+| ?\d+| ?[^\s\w]+|\s+|_+", text):
        bits = [bytes([b]) for b in part.encode("utf-8")]
        while len(bits) > 1:
            best = min(range(len(bits) - 1), key=lambda i: ranks().get(bits[i] + bits[i + 1], 1 << 30))
            if bits[best] + bits[best + 1] not in ranks():
                break
            bits[best:best + 2] = [bits[best] + bits[best + 1]]
        out += [ranks()[b] for b in bits]
    return out


def follow(cost):
    """The cheapest way through a table of pieces by time, always moving forward. Returns each piece's first step."""
    import numpy as np
    rows, steps = cost.shape
    total = np.full((rows, steps), np.inf)
    came = np.zeros((rows, steps), bool)  # True when the piece before it was left at the step before
    total[0] = np.cumsum(cost[0])
    for i in range(1, rows):
        for j in range(i, steps):
            stay, move = total[i, j - 1], total[i - 1, j - 1]
            came[i, j] = move <= stay
            total[i, j] = cost[i, j] + min(stay, move)
    first, i, j = [0] * rows, rows - 1, steps - 1
    while i > 0:
        if came[i, j]:
            first[i] = j
            i -= 1
        j -= 1
    return first


class Listener:
    def __init__(self):
        if not ready():
            raise RenderError("The listening model is not in this folder.")
        import torch
        from transformers import WhisperFeatureExtractor, WhisperForConditionalGeneration
        self.torch = torch
        self.features = WhisperFeatureExtractor.from_pretrained(MODEL, local_files_only=True)
        self.model = WhisperForConditionalGeneration.from_pretrained(MODEL, local_files_only=True, attn_implementation="eager").eval()

    def hear(self, sound, words):
        """sound: 16000 samples a second. Returns (start, end) in seconds for each word."""
        import numpy as np
        from scipy.ndimage import median_filter
        seconds = len(sound) / 16000
        if seconds > LONGEST:
            raise RenderError("That line is too long to listen to in one go.")
        parts = [pieces(" " + w) for w in words]
        numbers = START + [n for p in parts for n in p] + [STOP]
        with self.torch.inference_mode():
            heard = self.features(sound, sampling_rate=16000, return_tensors="pt").input_features
            answer = self.model(heard.to(self.model.dtype), decoder_input_ids=self.torch.tensor([numbers]), output_attentions=True)
        steps = max(len(numbers), min(1500, round(seconds / STEP)))
        table = np.stack([answer.cross_attentions[layer][0, head, :, :steps].float().numpy() for layer, head in HEADS])
        table = median_filter(table, (1, 1, 7))
        table = (table - table.mean(1, keepdims=True)) / (table.std(1, keepdims=True) + 1e-9)
        table = table.mean(0)[len(START) - 1:-1]  # the row before a piece is the one that looks for it
        first = follow(-table) + [steps]
        out, at = [], 0
        for p in parts:
            out.append((first[at] * STEP, first[at + len(p)] * STEP))
            at += len(p)
        return out


def share_out(times, words):
    """A long word cannot be spoken in almost no time. Such a word shares the time of the one before it."""
    for i in range(1, len(times)):
        letters = [len(timing.normal(w)) + 2 for w in words[i - 1:i + 1]]
        begin, end = times[i - 1][0], times[i][1]
        if times[i][1] - times[i][0] < 0.035 * (letters[1] - 2) and times[i][0] - times[i - 1][1] < 0.1:
            middle = begin + (end - begin) * letters[0] / sum(letters)
            times[i - 1][1] = times[i][0] = middle


def settle(times, first, last, pauses, words=()):
    """Move word edges onto the silences that are really there, and keep the words in order."""
    times = [list(t) for t in times]
    for a, b in pauses:
        # The gap between two words that lies nearest to this silence.
        if len(times) < 2:
            break
        i = min(range(1, len(times)), key=lambda k: abs(times[k][0] - (a + b) / 2))
        if abs(times[i][0] - (a + b) / 2) <= (b - a) / 2 + 0.3:
            times[i - 1][1], times[i][0] = a, b
    times[0][0], times[-1][1] = first, last
    if words:
        share_out(times, words)
    before = first
    for t in times:
        t[0] = min(max(t[0], before), last)
        t[1] = min(max(t[1], t[0] + 0.04), max(last, t[0] + 0.04))
        before = t[0] + 0.04
    for t, after in zip(times, times[1:]):
        t[1] = min(t[1], max(after[0], t[0] + 0.02))
    return [(round(a, 3), round(b, 3)) for a, b in times]


def load(project):
    path = project / "voice" / "times.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        return {}


def saved(project, clip, count):
    """Heard times for one clip, or None when it has not been listened to."""
    entry = load(project).get(clip.name)
    if entry and entry["mark"] == fingerprint(clip) and len(entry["words"]) == count:
        return entry["words"]
    return None


def hear_project(project, scenes, listener=None):
    """Listen to every chosen clip that has no times yet. Returns how many lines have exact times, and how many lines there are."""
    import numpy as np
    import subprocess
    state = voices.load_state(project)
    voice, times, done = voices.profile(state["voice"]), load(project), 0
    lines = voices.script_lines(scenes)
    for n, (_, _, text) in enumerate(lines, 1):
        clip = voices.chosen_clip(project, state, voice, text)
        words = text.split()
        if not clip:
            continue
        if saved(project, clip, len(words)):
            done += 1
            continue
        said = voices.spoken(text).split()
        if len(said) != len(words):  # a saved pronunciation changed the number of words
            continue
        listener = listener or Listener()
        raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(clip), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                             capture_output=True, check=True, stdin=subprocess.DEVNULL, timeout=60).stdout
        sound = np.frombuffer(raw, "<f4")
        try:
            heard = listener.hear(sound, said)
        except RenderError as problem:
            print(f"  Line {n}: {problem}", flush=True)
            continue
        first, last, pauses = listen(clip, len(sound) / 16000)
        times[clip.name] = dict(mark=fingerprint(clip), words=settle(heard, first, last, pauses, words))
        done += 1
    part = project / "voice" / "times.tmp"
    part.write_text(json.dumps(times), encoding="utf-8")
    part.replace(project / "voice" / "times.json")
    return done, len(lines)
