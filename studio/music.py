"""Background music and soft sound effects, composed by this program.

Every note is calculated here. No recording, sample or music file is used, so
there is nothing to download and no licence to keep. The music is made to fit
the length of the video, and becomes quieter whenever somebody speaks.
"""
import json
import wave
from pathlib import Path

RATE = 48000
OFF = dict(music="none", effects=False, level="soft")
NEW = dict(music="calm", effects=True, level="soft")  # what a new video starts with
# Loudness of the music compared with the voice, in dB: while speaking, and in pauses.
LEVELS = {"soft": (-25, -19), "medium": (-20, -15)}
# Chords are note numbers: 60 is the C in the middle of a piano. The first chord is home, where the music ends.
MOODS = {
    "calm": dict(beat=0.86, chords=[(48, 55, 64, 71), (45, 52, 60, 67), (41, 48, 57, 64), (43, 50, 59, 62)],
                 pattern=[0, None, 2, None, 3, None, 2, None], pluck=0.32, pulse=False),
    "hopeful": dict(beat=0.64, chords=[(41, 53, 60, 69), (48, 55, 60, 67), (50, 57, 62, 69), (46, 53, 62, 65)],
                    pattern=[0, 2, 1, 3, 2, 3, 1, 2], pluck=0.42, pulse=True),
    "curious": dict(beat=0.74, chords=[(45, 52, 60, 64), (41, 53, 57, 64), (50, 53, 57, 65), (40, 52, 59, 62)],
                    pattern=[0, None, None, 2, None, 3, None, None], pluck=0.38, pulse=True),
}


def settings(project):
    path = Path(project) / "sound.json"
    try:
        found = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        found = {}
    return check({**OFF, **{k: v for k, v in found.items() if k in OFF}})


def check(chosen):
    """Only values that exist, whatever the file says."""
    return dict(music=chosen.get("music") if chosen.get("music") in MOODS else "none", effects=chosen.get("effects") is True,
                level=chosen.get("level") if chosen.get("level") in LEVELS else "soft")


def save(project, chosen):
    (Path(project) / "sound.json").write_text(json.dumps(check(chosen), indent=1), encoding="utf-8")


def hertz(note):
    return 440 * 2 ** ((note - 69) / 12)


def put(track, at, sound, left=1.0, right=1.0):
    """Add one sound at a moment in seconds."""
    start = max(0, round(at * RATE))
    part = sound[:max(0, track.shape[1] - start)]
    track[0, start:start + len(part)] += part * left
    track[1, start:start + len(part)] += part * right


def shaped(np, count, rise, fall):
    """Silence, a smooth rise, a hold and a smooth fall, so no sound ever clicks."""
    curve = np.ones(count, np.float32)
    a, b = min(count // 2, int(rise * RATE)), min(count // 2, int(fall * RATE))
    curve[:a] = np.sin(np.linspace(0, np.pi / 2, a, endpoint=False)) ** 2
    curve[count - b:] = np.cos(np.linspace(0, np.pi / 2, b)) ** 2
    return curve


def bell(np, note, seconds, bright=0.35):
    """A soft plucked note, a little like an electric piano."""
    t = np.arange(int(seconds * RATE), dtype=np.float32) / RATE
    f = hertz(note)
    tone = np.sin(2 * np.pi * f * t) + bright * np.exp(-t * 6) * np.sin(4 * np.pi * f * t) \
        + 0.12 * np.exp(-t * 11) * np.sin(8 * np.pi * f * t)
    return tone * np.exp(-t * 2.6 / seconds * 1.4) * shaped(np, len(t), 0.008, 0.12)


def room(np, track, wet):
    """A soft echo, as in a large room."""
    rng = np.random.default_rng(7)
    count = int(1.9 * RATE)
    fade = np.exp(-np.arange(count) / RATE * 3.4)
    size = 1 << (track.shape[1] + count).bit_length()
    waves = np.fft.rfftfreq(size, 1 / RATE)
    dark = 1 / (1 + (waves / 2200) ** 2)
    out = track.copy()
    for side in (0, 1):
        echo = rng.standard_normal(count) * fade
        echo /= np.sqrt((echo ** 2).sum())
        out[side] += wet * np.fft.irfft(np.fft.rfft(track[side], size) * np.fft.rfft(echo, size) * dark, size)[:track.shape[1]]
    return out


def compose(mood, seconds):
    """Stereo music of exactly this length that ends on its home chord."""
    import numpy as np
    m = MOODS[mood]
    bars = max(2, round(seconds / (4 * m["beat"])))
    bar = seconds / bars
    track = np.zeros((2, round(seconds * RATE)), np.float32)
    for n in range(bars):
        chord = m["chords"][0 if n == bars - 1 else n % len(m["chords"])]
        long = bar + 0.9
        t = np.arange(int(long * RATE), dtype=np.float32) / RATE
        curve = shaped(np, len(t), 0.8, 0.9)
        for k, note in enumerate(chord):  # a warm held chord, slightly different on each side
            f, power = hertz(note), 0.12 if k == 0 else 0.3
            for side, drift in ((0, 0.9985), (1, 1.0015)):
                tone = sum(np.sin(2 * np.pi * f * h * (drift if h > 1 else 1) * t + k + h + side * 0.6) * a
                           for h, a in ((1, 1), (2, 0.4), (3, 0.14)))
                put(track, n * bar, tone * curve * power, 1 - side, side)
        if n == bars - 1:
            put(track, n * bar, bell(np, chord[-1] + 12, 2.2) * m["pluck"], 0.8, 0.8)
            continue
        for k, which in enumerate(m["pattern"]):
            if which is not None and n:  # the first bar is only the chord, so the music opens gently
                turn = 0.6 + 0.35 * (k % 3 - 1)
                put(track, n * bar + k * bar / 8, bell(np, chord[which] + 12, 1.5) * m["pluck"] * (1 if k % 4 == 0 else 0.75),
                    1.2 - turn, turn)
        if m["pulse"] and n:
            for beat in (0, 2):
                put(track, n * bar + beat * bar / 4, bell(np, chord[0] + 12, 0.7, 0.1) * 0.35)
    track = room(np, track, 0.35)
    return track * shaped(np, track.shape[1], 1.0, min(2.2, seconds / 4))


def swish(np):
    """Air moving past: one drawing leaves and the next arrives."""
    count = int(0.55 * RATE)
    noise = np.random.default_rng(3).standard_normal(count)
    waves = np.fft.rfftfreq(count, 1 / RATE)
    out = np.zeros(count)
    for centre, moment in ((450, 0.32), (800, 0.45), (1300, 0.58)):
        band = np.fft.irfft(np.fft.rfft(noise) * np.exp(-(np.log2(np.maximum(waves, 1) / centre) / 0.6) ** 2), count)
        out += band / band.std() * np.exp(-((np.arange(count) / count - moment) / 0.17) ** 2)
    return (out / np.abs(out).max() * shaped(np, count, 0.05, 0.05)).astype(np.float32)


def signal(np, mark):
    """A small sound for the sign on a drawing."""
    notes = dict(check=((76, 0), (81, 0.13)), warning=((57, 0), (53, 0.2)), cross=((50, 0), (45, 0.14)))[mark]
    out = np.zeros((2, int(1.3 * RATE)), np.float32)
    for note, at in notes:
        put(out, at, bell(np, note, 0.9, 0.2))
    return out[0]


def loud(np, sound):
    """Usual level of the parts that are not silent."""
    step = RATE // 20
    level = np.sqrt((sound[:len(sound) // step * step].reshape(-1, step) ** 2).mean(1))
    heard = level[level > max(level.max() * 0.1, 1e-6)]
    return float(np.sqrt((heard ** 2).mean())) if len(heard) else 0.0


def heard_on_a_phone(np, track):
    """Usual level of the part above 250 Hz, because a phone's speaker plays almost nothing below that."""
    size = 1 << (track.shape[1] - 1).bit_length()
    waves = np.fft.rfft(track, size)
    waves[:, np.fft.rfftfreq(size, 1 / RATE) < 250] = 0
    return float(np.sqrt((np.fft.irfft(waves, size)[:, :track.shape[1]] ** 2).mean()))


def mix(voice, chosen, moments):
    """voice: one channel at 48000 a second. moments: (seconds, "swish" or a mark). Returns stereo sound."""
    import numpy as np
    out = np.stack([voice, voice]).astype(np.float32)
    speech = loud(np, voice) or 0.1
    if chosen["music"] in MOODS:
        track = compose(chosen["music"], len(voice) / RATE)
        track = track[:, :len(voice)] / max(1e-9, heard_on_a_phone(np, track))
        step = RATE // 50
        level = np.sqrt((np.pad(voice, (0, -len(voice) % step)).reshape(-1, step) ** 2).mean(1))
        speaking = (level > speech * 0.12).astype(float)
        # Get quieter a moment before the voice returns, and come back slowly.
        wide = np.convolve(np.pad(speaking, 25, mode="edge"), np.ones(31), "same")[25:-25] > 0
        smooth = np.convolve(np.pad(wide.astype(float), 25, mode="edge"), np.hanning(27) / np.hanning(27).sum(), "same")[25:-25]
        low, high = LEVELS[chosen["level"]]
        gain = 10 ** ((high + (low - high) * smooth) / 20) * speech
        out += track * np.interp(np.arange(len(voice)), (np.arange(len(gain)) + 0.5) * step, gain).astype(np.float32)
    if chosen["effects"]:
        for at, kind in moments:
            sound = swish(np) if kind == "swish" else signal(np, kind)
            quiet = -23 if kind == "swish" else -15
            sound = sound / max(1e-9, loud(np, sound)) * speech * 10 ** (quiet / 20)
            put(out, at - (0.25 if kind == "swish" else 0), sound)
    return out


def write(path, sound):
    import numpy as np
    top = float(np.abs(sound).max())
    if top > 0.98:  # leaves the balance as it is
        sound = sound * (0.98 / top)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((sound.T * 32767).round().astype("<i2").tobytes())


def add(voice, target, chosen, moments):
    """Read the narration, add music and effects, and save the result as target."""
    import numpy as np
    from .media import ffmpeg
    plain = Path(target).with_name("voice_48.wav")
    ffmpeg("-i", voice, "-vn", "-ac", "1", "-ar", RATE, "-c:a", "pcm_s16le", plain, limit=60)
    try:
        with wave.open(str(plain), "rb") as w:
            sound = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    finally:
        plain.unlink(missing_ok=True)
    write(target, mix(sound, chosen, moments))
    return target
