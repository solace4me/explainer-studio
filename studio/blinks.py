"""Choose when the presenter blinks.

The talking photo tool keeps the eyes open for up to 100 frames at both ends of
a clip, so a clip of about five seconds never blinks. This picks the moments
instead, and gives each blink a natural speed. Everything else about her movement stays the same.
"""
import wave
from array import array

FPS = 25
LENGTH = 15        # frames in one blink
CLOSED = 7         # the eyes are shut this many frames after it starts
FIRST = 1.3        # seconds before the first blink
WAITS = (2.5, 3.6, 2.9, 4.1)  # seconds from one blink to the next, uneven like a person
MOVE = 0.4         # a blink may move this far to land in a quiet moment
TAIL = 32          # frames kept clear at the end
SPARE = 4          # the tool needs the list of eyelid positions to be a little shorter than the clip
# One blink: seconds from its start, and how open the eyes are.
CURVE = ((0, 1), (0.03, 0.93), (0.075, 0.5), (0.115, 0.1), (0.14, 0.04), (0.155, 0.08), (0.18, 0.32), (0.22, 0.58), (0.27, 0.75), (0.33, 0.87),
         (0.40, 0.95), (0.48, 1))
SHUT = 0.14        # the eyes are shut this long after it starts
PACES = (1.0, 0.88, 1.12, 0.95)  # some blinks are a little quicker or slower, like a person
MEASURED = ((1.0, 0.0), (0.78, 0.19), (0.63, 0.33), (0.2, 0.627), (0.09, 0.8), (0.0, 1.0))  # openness, strength


def loudness(path):
    """Loudness of each video frame in a 16 bit mono wav."""
    with wave.open(str(path), "rb") as sound:
        rate, data = sound.getframerate(), array("h", sound.readframes(sound.getnframes()))
    count = -(-len(data) * FPS // rate)
    levels = []
    for i in range(count):
        part = data[i * rate // FPS:(i + 1) * rate // FPS]
        levels.append((sum(x * x for x in part) / max(1, len(part))) ** 0.5)
    return levels


def starts(levels):
    """First frame of each blink."""
    found, wanted, turn = [], FIRST * FPS, 0
    reach = round(MOVE * FPS)
    while True:
        low = max(10, round(wanted) - reach, found[-1] + LENGTH + 10 if found else 0)
        high = min(round(wanted) + reach, len(levels) - TAIL)
        if low > high:
            return found
        def cost(s):
            near = levels[s + CLOSED - 2:s + CLOSED + 3]
            return sum(near) / len(near), abs(s - wanted)
        found.append(min(range(low, high + 1), key=cost))
        wanted = found[-1] + WAITS[turn % len(WAITS)] * FPS
        turn += 1


def openness(t, pace=1.0):
    """How open the eyes are, from 1 to 0, t seconds after a blink starts.

    A real blink closes in about a tenth of a second, stays shut only for a moment and opens about twice as slowly.
    """
    t = t / pace
    for (a, x), (b, y) in zip(CURVE, CURVE[1:]):
        if a <= t < b:
            return x + (y - x) * (t - a) / (b - a)
    return 1.0


def strength(opened):
    """How much of the tool's closed eye shape gives that openness on her face (measured on her clips)."""
    for (x, a), (y, b) in zip(MEASURED, MEASURED[1:]):
        if opened >= y:
            return a + (b - a) * (x - opened) / (x - y)
    return 1.0


def track(found, frames, shape):
    """Eyelid positions for every frame, made from the tool's own 15 blink poses.

    The tool closes the eyes within one frame, which looks like a snap, and repeats exactly the same blink.
    """
    import numpy as np
    shape = np.asarray(shape, np.float32)
    shut = max(range(len(shape)), key=lambda i: float(np.linalg.norm(shape[i])))
    size = float((shape[shut] ** 2).sum())
    poses = [shape[shut], *shape[shut + 1:], shape[0] * 0]  # from closed to open
    share = [float((p * shape[shut]).sum()) / size for p in poses]
    out = np.zeros((max(1, frames - SPARE), shape.shape[1]), np.float32)
    for n, start in enumerate(found):
        # The tool's blink was shut at frame CLOSED. The new one is shut at the same moment.
        begin = (start + CLOSED) / FPS - SHUT * PACES[n % len(PACES)]
        for i in range(max(0, start), min(len(out), start + 2 * LENGTH)):
            want = strength(openness(i / FPS - begin, PACES[n % len(PACES)]))
            at = next(k for k in range(1, len(share)) if share[k] <= want + 1e-9)
            mix = (want - share[at]) / max(1e-9, share[at - 1] - share[at])
            out[i] = poses[at] + (poses[at - 1] - poses[at]) * min(1.0, mix)
    return out
