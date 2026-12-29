"""Choose when the presenter blinks.

The talking photo tool keeps the eyes open for up to 100 frames at both ends of
a clip, so a clip of about five seconds never blinks. This picks the moments
instead. The blink's shape and everything else about her movement stay the same.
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


def schedule(found, frames):
    """The tool's own format: open frames before, between and after the blinks."""
    if not found:
        return -1  # its value for "no blink"
    between = [b - a - LENGTH for a, b in zip(found, found[1:])]
    return [found[0], *between, max(LENGTH, frames - found[-1] - LENGTH - 1)]
