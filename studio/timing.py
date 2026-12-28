"""Decide when each script word is spoken.

Wording always comes from the script. Times come from Whisper when words.json
exists, otherwise they are estimated from the pauses in the recording.
"""
import difflib
import re
from dataclasses import dataclass


@dataclass
class Word:
    text: str
    scene: int
    line: int
    start: float = 0.0
    end: float = 0.0


def flatten(scenes):
    return [Word(t, s, l) for s, scene in enumerate(scenes)
            for l, line in enumerate(scene.lines) for t in line.split()]


def normal(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def spread(words, start, end):
    """Share a time span between words, with a short pause after punctuation."""
    speech = [len(normal(w.text)) + 2 for w in words]
    pause = [6 if w.text[-1] in ".?!" else 3 if w.text[-1] in ",;:" else 0 for w in words]
    pause[-1] = 0
    unit = (end - start) / (sum(speech) + sum(pause))
    at = start
    for w, s, p in zip(words, speech, pause):
        w.start, w.end = at, at + s * unit
        at = w.end + p * unit


def fit_pauses(words, first, last, pauses):
    """Split the words between the pauses heard in the recording.

    pauses is a list of (start, end) inside the speech. The best split keeps a
    steady speaking rate and prefers to pause at punctuation. Words inside each
    stretch of speech are then spread by length.
    """
    edges = [first] + [t for p in pauses for t in p] + [last]
    stretches = [(a, b) for a, b in zip(edges[::2], edges[1::2])]
    n, k = len(words), len(stretches)
    if k < 2 or k > n:
        return spread(words, first, last)
    units = [0]
    for w in words:
        units.append(units[-1] + len(normal(w.text)) + 2)
    rate = sum(b - a for a, b in stretches) / units[-1]

    def stop_cost(j):  # a pause after word j - 1
        mark = words[j - 1].text[-1]
        return 0 if j == n or mark in ".?!" else 0.1 if mark in ",;:" else 0.6

    skipped = [0]  # sentence ends passed without a pause
    for w in words:
        skipped.append(skipped[-1] + (w.text[-1] in ".?!"))
    best = {0: (0.0, None)}
    history = []
    for a, b in stretches:
        length, row = b - a, {}
        for j in range(1, n + 1):
            for i, (cost, _) in best.items():
                if i < j:
                    expected = (units[j] - units[i]) * rate
                    total = (cost + (expected - length) ** 2 / (0.15 * (expected + length)) + stop_cost(j)
                             + 0.5 * (skipped[j - 1] - skipped[i]))
                    if j not in row or total < row[j][0]:
                        row[j] = (total, i)
        history.append(row)
        best = row
    j = n
    for (a, b), row in zip(reversed(stretches), reversed(history)):
        i = row[j][1]
        spread(words[i:j], a, b)
        j = i


def align(words, heard):
    """Copy heard times onto matching script words and estimate the gaps.

    heard is a list of {"word", "start", "end"}. Returns the share matched.
    """
    a = [normal(w.text) for w in words]
    b = [normal(h["word"]) for h in heard]
    matched = [False] * len(words)
    for block in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(block.size):
            w, h = words[block.a + k], heard[block.b + k]
            w.start, w.end = float(h["start"]), float(h["end"])
            matched[block.a + k] = True
    i = 0
    while i < len(words):
        if matched[i]:
            i += 1
            continue
        j = i
        while j < len(words) and not matched[j]:
            j += 1
        before = words[i - 1].end if i else float(heard[0]["start"])
        after = words[j].start if j < len(words) else float(heard[-1]["end"])
        spread(words[i:j], before, max(after, before + 0.08 * (j - i)))
        i = j
    for prev, w in zip(words, words[1:]):  # keep times in order
        w.start = max(w.start, prev.start)
        w.end = max(w.end, w.start + 0.04)
    return sum(matched) / len(words)
