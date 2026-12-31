"""Draw MuseTalk's lips directly into each frame of a moving presenter video.

A mouth made from a still photo slides when it is pasted on a moving head. Here
MuseTalk sees every moving frame, so the new mouth is already in the right place.
"""
import gc
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .media import RenderError, ffmpeg, join, need_ffmpeg
from .musetalk import MODEL_DIR, ROOT, frame_count, missing_models

SIZE = 256
JAW = [234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288, 361, 323, 454]
LIPS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
MOUTH_HOLE = [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191]


def smooth(values, width=5):
    """Moving average over time. Removes tracker jitter, keeps head movement."""
    import numpy as np
    values = np.asarray(values, float)
    side = width // 2
    padded = np.pad(values, ((side, side),) + ((0, 0),) * (values.ndim - 1), mode="edge")
    return np.stack([padded[i:i + width].mean(0) for i in range(len(values))])


def face_boxes(points, margin=10):
    """One smoothed crop (left, top, right, bottom) per frame, in fractions of a pixel.

    MuseTalk centres its crop on the nose bridge. MediaPipe points 197 and 195
    are the bridge; point 5 sits lower, near the tip.
    """
    import numpy as np
    bridge = (points[:, 197, 1] + points[:, 195, 1]) / 2
    chin = points[:, 152, 1]
    return smooth(np.stack([points[:, 234, 0], 2 * bridge - chin, points[:, 454, 0], chin + margin], 1))


def to_frame(box):
    """Matrix from 256 px crop coordinates to frame coordinates."""
    import numpy as np
    x1, y1, x2, y2 = box
    sx, sy = (x2 - x1) / SIZE, (y2 - y1) / SIZE
    return np.array([[sx, 0, x1 + sx / 2 - 0.5], [0, sy, y1 + sy / 2 - 0.5]], np.float32)


def cut(frame, box):
    import cv2
    return cv2.warpAffine(frame, to_frame(box), (SIZE, SIZE), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)


def lower_face(points, shape, spread=6, feather=31):
    """Soft mask from under the nose to just past the jaw, in this frame's position."""
    import cv2
    import numpy as np
    top = points[2, 1] + 6
    middle = points[[61, 291]].mean(0)
    jaw = points[JAW]
    jaw = jaw[jaw[:, 1] > top].copy()
    jaw[:, 0] = middle[0] + (jaw[:, 0] - middle[0]) * 0.92
    jaw[:, 1] += np.where(jaw[:, 1] > middle[1] + 30, spread, 0)
    outline = np.vstack([[jaw[0, 0], top], jaw, [jaw[-1, 0], top]])
    mask = np.zeros(shape[:2], np.uint8)
    cv2.fillConvexPoly(mask, cv2.convexHull(outline.astype(np.int32)), 255)
    return cv2.GaussianBlur(mask, (feather, feather), 0).astype(np.float32) / 255


def lip_mask(points, shape):
    import cv2
    import numpy as np
    mask = np.zeros(shape[:2], np.uint8)
    cv2.fillPoly(mask, [points[LIPS].astype(np.int32)], 255)
    cv2.fillPoly(mask, [points[MOUTH_HOLE].astype(np.int32)], 0)
    return mask


def paste(frame, face, box, mask, sharpen=0.5):
    import cv2
    import numpy as np
    h, w = frame.shape[:2]
    if sharpen:
        face = cv2.addWeighted(face, 1 + sharpen, cv2.GaussianBlur(face, (0, 0), 1.0), -sharpen, 0)
    layer = cv2.warpAffine(face, to_frame(box), (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    inside = cv2.warpAffine(np.full((SIZE, SIZE), 255, np.uint8), to_frame(box), (w, h))
    alpha = (mask * (inside > 250))[:, :, None]
    return np.round(layer * alpha + frame * (1 - alpha)).clip(0, 255).astype(np.uint8)


def lab(image):
    import cv2
    import numpy as np
    return cv2.cvtColor(image.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


def tint(image, points, shift):
    """Move the lip colour by a fixed amount, softly and only on the lips."""
    import cv2
    import numpy as np
    soft = cv2.GaussianBlur(lip_mask(points, image.shape), (7, 7), 0).astype(np.float32)[:, :, None] / 255
    moved = cv2.cvtColor((lab(image) + np.asarray(shift, np.float32) * soft).astype(np.float32), cv2.COLOR_LAB2BGR)
    return np.where(soft > 0, np.round(moved * 255).clip(0, 255), image).astype(np.uint8)


def rest_gains(rms, fps=25, minimum=0.24, fade=0.20):
    """1 while speaking, 0 in real pauses, with a slow change between them.

    The level is set from this recording's own background noise, so it does not
    depend on a perfectly silent room.
    """
    import numpy as np
    rms = np.asarray(rms, float)
    floor, loud = np.percentile(rms, 5), np.percentile(rms, 95)
    limit = min(max(0.001, 2.5 * floor, 0.03 * loud), 0.08 * loud)  # faint breaths count as silence
    if loud < 0.001:  # nothing is spoken at all
        return np.zeros(len(rms))
    quiet, need, steps = rms < limit, math.ceil(minimum * fps), math.ceil(fade * fps)
    gains, start = np.ones(len(rms)), 0
    while start < len(rms):
        if not quiet[start]:
            start += 1
            continue
        end = start
        while end < len(rms) and quiet[end]:
            end += 1
        if end - start >= need:
            ramp = max(1, min(steps, (end - start - 1) // 2))  # a short pause still reaches the resting mouth
            for i in range(start, end):
                into = ramp if start == 0 else i - start
                out = ramp if end == len(rms) else end - 1 - i
                x = min(1.0, max(0.0, min(into, out) / ramp))
                gains[i] = 1 - x * x * (3 - 2 * x)
        start = end
    return gains


def closed_share(points, shut=1.0, apart=2.2):
    """1 where the first video keeps her lips closed, 0 where they are clearly open, for each frame."""
    import numpy as np
    points = np.asarray(points, float)
    face = np.linalg.norm(points[:, 10] - points[:, 152], axis=1).mean()
    gap = np.linalg.norm(points[:, 13] - points[:, 14], axis=1) / face * 100
    x = np.clip((apart - gap) / (apart - shut), 0, 1)
    return x * x * (3 - 2 * x)


def read_frames(path):
    import cv2
    reader = cv2.VideoCapture(str(path))
    try:
        while True:
            ok, frame = reader.read()
            if not ok:
                return
            yield frame
    finally:
        reader.release()


def half_weights(source, target):
    """Save the lip model once in half precision, piece by piece, so later runs need very little memory.

    The model is used in half precision anyway, so the lips stay exactly the same. The file is in the
    simple safetensors format: a small list of names and places, then the numbers.
    """
    import torch
    if target.exists():
        return target
    print("  Preparing a lighter copy of the lip model. This happens only once...", flush=True)
    weights = torch.load(source, map_location="cpu", weights_only=True, mmap=True)
    names, listed, at = {torch.float16: "F16", torch.int64: "I64", torch.int32: "I32"}, {}, 0
    for key, value in weights.items():
        kind = torch.float16 if value.is_floating_point() else value.dtype
        size = value.numel() * torch.empty(0, dtype=kind).element_size()
        listed[key] = dict(dtype=names[kind], shape=list(value.shape), data_offsets=[at, at + size])
        at += size
    if shutil.disk_usage(target.parent).free < at + 2 * 2 ** 30:
        raise RenderError(f"The lip model needs {at / 2 ** 30:.1f} GB of free disk space once. Free some space, then try again.")
    head = json.dumps(listed).encode()
    head += b" " * (-len(head) % 8)
    part = target.with_suffix(".part")
    with part.open("wb") as out:
        out.write(len(head).to_bytes(8, "little") + head)
        for value in weights.values():
            value = value.half() if value.is_floating_point() else value
            out.write(value.contiguous().numpy().tobytes())
    del weights, value
    gc.collect()
    part.replace(target)
    return target


def load_half(path, device):
    """The model's numbers, moved one at a time straight to the graphics card."""
    from safetensors import safe_open
    with safe_open(str(path), framework="pt", device=device) as file:
        return {key: file.get_tensor(key) for key in file.keys()}


def generate(crops, audio, n, delay, seed):
    """MuseTalk 1.5 on the GPU, one frame at a time, one model at a time (4 GB)."""
    import cv2
    import numpy as np
    import torch
    from diffusers import AutoencoderKL, UNet2DConditionModel
    from transformers import WhisperModel
    sys.path.insert(0, str(MODEL_DIR / "source"))
    from musetalk.models.unet import PositionalEncoding
    from musetalk.utils.audio_processor import AudioProcessor

    if not torch.cuda.is_available():
        raise RenderError("MuseTalk needs the NVIDIA graphics card.")
    torch.manual_seed(seed)
    torch.cuda.reset_peak_memory_stats()
    with torch.inference_mode():
        print("  Listening to the speech...", flush=True)
        processor = AudioProcessor(str(MODEL_DIR / "whisper"))
        whisper = WhisperModel.from_pretrained(MODEL_DIR / "whisper", local_files_only=True).eval()
        mel, length = processor.get_audio_feature(str(audio))
        chunks = processor.get_whisper_chunk(mel, "cpu", torch.float32, whisper, length, fps=25).cpu()
        if len(chunks) < n:
            raise RenderError(f"Speech gave {len(chunks)} frames; expected {n}.")
        del whisper, processor, mel
        gc.collect()

        print("  Reading the moving face...", flush=True)
        vae = AutoencoderKL.from_pretrained(MODEL_DIR / "vae", local_files_only=True, use_safetensors=True,
                                           torch_dtype=torch.float16).eval().cuda()
        scale = vae.config.scaling_factor
        latents = []
        for crop in crops:
            rgb = torch.from_numpy(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)).permute(2, 0, 1)[None].cuda().half() / 255
            hidden = rgb.clone()
            hidden[:, :, SIZE // 2:, :] = 0
            # .mode(), not .sample(): random noise per frame would make the face shimmer.
            pair = [vae.encode(x * 2 - 1).latent_dist.mode() * scale for x in (hidden, rgb)]
            latents.append(torch.cat(pair, 1).cpu())
        vae.cpu()
        torch.cuda.empty_cache()

        light = half_weights(MODEL_DIR / "weights/musetalkV15/unet.pth", MODEL_DIR / "weights/musetalkV15/unet_half.safetensors")
        weights = load_half(light, "cuda")
        with torch.device("meta"):
            unet = UNet2DConditionModel.from_config(json.loads((MODEL_DIR / "weights/musetalkV15/musetalk.json").read_text()))
        unet.load_state_dict(weights, assign=True)
        unet = unet.eval().requires_grad_(False).to(dtype=torch.float16)
        del weights
        gc.collect()
        unet.cuda()
        position = PositionalEncoding(d_model=384).eval().half().cuda()
        step = torch.tensor([0], device="cuda")
        results = []
        for i in range(n):
            speech = position(chunks[max(0, i - delay)][None].cuda().half())
            results.append(unet(latents[i].cuda(), step, encoder_hidden_states=speech).sample.cpu())
            if (i + 1) % 50 == 0 or i + 1 == n:
                print(f"  Lips: {i + 1}/{n} frames", flush=True)
        del unet, position, latents
        gc.collect()
        torch.cuda.empty_cache()

        vae.cuda()
        faces = []
        for result in results:
            image = (vae.decode(result.cuda() / scale).sample / 2 + 0.5).clamp(0, 1)[0].permute(1, 2, 0)
            faces.append(((image.float().cpu().numpy() * 255).round().astype(np.uint8)[:, :, ::-1]).copy())
        peak = round(torch.cuda.max_memory_allocated() / 2**30, 2)
        del vae, results
        gc.collect()
        torch.cuda.empty_cache()
    return faces, peak


def render(video, audio, output, rest=False, delay=2, seed=1, mesh=None, make_faces=None):
    """video: a moving presenter clip made from the same audio.

    In silence her lips come from the first video whenever they are closed there.
    rest=True does so in every pause. Use it only when that video keeps its mouth closed. mesh and make_faces can be replaced in tests.
    """
    need_ffmpeg()
    video, audio, output = map(Path, (video, audio, output))
    for path in (video, audio):
        if not path.is_file():
            raise RenderError(f"Missing file: {path}")
    if output.exists():
        raise RenderError(f"Output already exists: {output}")
    if delay < 0:
        raise RenderError("The delay cannot be negative.")
    if make_faces is None and missing_models():
        raise RenderError("MuseTalk models are missing. Run musetalk_setup.bat first.")
    os.environ.setdefault("USE_TF", "0")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ["AMPIXA_TH_WEIGHTS"] = str(ROOT / "models/talkinghead")
    import cv2
    import numpy as np

    began, detector = time.perf_counter(), None
    check = cv2.VideoCapture(str(video))
    fps = check.get(cv2.CAP_PROP_FPS)
    check.release()
    if abs(fps - 25) > 0.01:
        raise RenderError(f"The presenter video must be 25 frames per second, not {fps:g}.")
    if mesh is None:
        from ampixa_talkinghead.detector import FaceLandmarks
        detector = FaceLandmarks()
        mesh = detector.mesh

    def find(frame):
        found = mesh(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        return None if found is None else found[:, :2] * [frame.shape[1], frame.shape[0]]

    output.parent.mkdir(parents=True, exist_ok=True)
    for left in output.parent.glob("lips-*"):  # from a run that was stopped
        shutil.rmtree(left, ignore_errors=True)
    try:
        with tempfile.TemporaryDirectory(prefix="lips-", dir=output.parent) as folder:
            work = Path(folder)
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-vn", "-ac", "1", "-ar", "16000",
                                  "-f", "f32le", "-"], capture_output=True, check=True, stdin=subprocess.DEVNULL, timeout=60).stdout
            wav = np.frombuffer(raw, "<f4")
            n = frame_count(len(wav), 16000)

            print("1/3 Following her face in every frame...", flush=True)
            points = []
            for i, frame in enumerate(read_frames(video)):
                if i == n:
                    break
                found = find(frame)
                if found is None and not points:
                    raise RenderError("No face found in the first frame.")
                points.append(points[-1] if found is None else found)
            if len(points) < n - 2:
                raise RenderError(f"The video has {len(points)} frames but the speech needs {n}. Use the clip made from this audio.")
            n = min(n, len(points))
            points = np.array(points)
            boxes, steady = face_boxes(points), smooth(points, 3)
            crops = [cut(frame, boxes[i]) for i, frame in zip(range(n), read_frames(video))]

            print("2/3 Making the lip movements...", flush=True)
            padded = work / "speech.wav"
            ffmpeg("-i", audio, "-vn", "-ac", "1", "-ar", "16000", "-af", "apad=pad_dur=0.2", "-c:a", "pcm_s16le", padded)
            faces, peak = (make_faces or generate)(crops, padded, n, delay, seed)

            print("3/3 Building the video...", flush=True)
            level = [float(np.sqrt(np.mean(wav[i * 640:(i + 1) * 640] ** 2))) for i in range(n)]
            gains = rest_gains(level)
            # The lips follow the sound by `delay` frames, so the pause does too.
            later = np.concatenate([np.full(min(delay, n), gains[0]), gains])[:n]
            if not rest:  # MuseTalk may open the mouth in silence. Use the first video's lips there, but only while they are closed.
                gains = 1 - (1 - np.minimum(gains, later)) * closed_share(points[:n])
            else:
                gains = later
            wanted, got = [], []
            for i, frame in zip(range(n), read_frames(video)):
                if i % 6 or gains[i] < 1:
                    continue
                made = paste(frame, faces[i], boxes[i], lower_face(steady[i], frame.shape))
                there = find(made)
                if there is None:
                    continue
                a, b = lip_mask(points[i], frame.shape) > 0, lip_mask(there, frame.shape) > 0
                if a.sum() > 50 and b.sum() > 50:
                    wanted.append(lab(frame)[a].mean(0))
                    got.append(lab(made)[b].mean(0))
            shift = np.clip(np.mean(wanted, 0) - np.mean(got, 0), -12, 12) if wanted else np.zeros(3)

            h, w = next(read_frames(video)).shape[:2]
            silent = work / "silent.mp4"
            with (work / "encode.log").open("w+b") as log:
                writer = subprocess.Popen(
                    ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pixel_format", "bgr24",
                     "-video_size", f"{w}x{h}", "-framerate", "25", "-i", "pipe:0", "-an", "-c:v", "libx264",
                     "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p", str(silent)],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
                try:
                    for i, frame in zip(range(n), read_frames(video)):
                        if gains[i] > 0:
                            made = paste(frame, faces[i], boxes[i], lower_face(steady[i], frame.shape))
                            there = find(made)
                            if there is not None:
                                made = tint(made, there, shift)
                            frame = cv2.addWeighted(made, float(gains[i]), frame, 1 - float(gains[i]), 0)
                        writer.stdin.write(np.ascontiguousarray(frame).tobytes())
                    writer.stdin.close()
                    if writer.wait() != 0:
                        log.seek(0)
                        raise RenderError("FFmpeg failed: " + log.read().decode(errors="replace")[-1500:])
                except BaseException:
                    writer.kill()
                    writer.wait()
                    raise
            finished = work / "finished.mp4"
            join(silent, audio, finished, n / 25, "AI-generated presenter")
            finished.rename(output)
    finally:
        if detector is not None:
            detector.close()
    report = dict(engine="MuseTalk 1.5 on moving video", video=video.name, audio=audio.name, frames=n,
                  delay_frames=delay, rests_in_pauses=rest, rest_frames=int((gains == 0).sum()),
                  lip_colour_shift=[round(float(x), 1) for x in shift], peak_gpu_gb=peak,
                  elapsed_s=round(time.perf_counter() - began, 1))
    output.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved: {output.name} ({report['elapsed_s']} seconds)", flush=True)
    return report
